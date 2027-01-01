// Works only when the shortcut asks: tells which tabs are in front or playing, and lifts out, puts back or closes the thrown tab.
if (self.importScripts) importScripts("chats.js", "whatsapp.js", "telegram.js", "instagram.js", "teams.js", "messages.js", "spot.js");   // Firefox loads them itself, by the manifest
let port;
const say = (m) => port?.postMessage(m);

const kind = (url) => chrome.runtime.getManifest().host_permissions.find((p) => (url || "").startsWith(p.slice(0, -1)));
// Which chat is open in this tab. A page that is too busy to say must not keep the hand waiting.
const WA = "https://web.whatsapp.com/", TG = "https://web.telegram.org/", IG = "https://www.instagram.com/direct/", OWN = { [WA]: whatsapp, [TG]: telegram, [IG]: instagram, "https://teams.": teams, "https://messages.google.com/web/": messages };   // these know a chat by its own number
const own = (url) => OWN[Object.keys(OWN).find((s) => (url || "").startsWith(s))];
const ask = (id, func, ...args) => Promise.race([chrome.scripting.executeScript({ target: { tabId: id }, func, args, world: func === whatsapp || func === telegram ? "MAIN" : "ISOLATED" }).then((r) => r[0]?.result), new Promise((r) => setTimeout(r, args.length ? 2200 : 400))]).catch(() => undefined);
async function inChat(tab) {
  const its = own(tab.url); if (!its) return ask(tab.id, chat);
  if (its === messages) { const on = await ask(tab.id, chat), id = phoneNumber(on?.name); return id ? { ...on, id } : on; }
  const [is, on] = await Promise.all([ask(tab.id, its), ask(tab.id, chat)]); return is ? { seen: [], ...on, ...is } : on;
}
const led = new Map();   // Instagram: which chat a tab was sent to
async function find(site, name, seen, user, number) {
  const all = kind(site) ? (await chrome.tabs.query({ url: kind(site) })).filter((t) => !t.incognito).sort((a, b) => b.id - a.id) : [];
  if (!all.length && own(site) === instagram) {   // installed as an app of its own it starts at its first page
    const t = (await chrome.tabs.query({ url: "https://www.instagram.com/*", active: true })).filter((t) => !t.incognito).sort((a, b) => b.id - a.id)[0];
    if (t && new URL(t.url).pathname === "/") await chrome.tabs.update(t.id, { url: IG + "inbox/" });
  }
  if (!all.length) return "wait";
  const id = all[0].id, its = own(site);
  if (its === instagram) {
    if (!user) return await ask(id, chat, name, seen) ?? "wait";
    const to = led.get(id); if (to?.user !== user || Date.now() - to.at > 45000) { led.set(id, { user, at: Date.now() }); await chrome.tabs.update(id, { url: "https://ig.me/m/" + user }); return "wait"; }   // Instagram's own link into the chat with this person
    if (!/\/direct\/t\/\d/.test(all[0].url)) return "wait";
    const on = await ask(id, chat), same = (s) => (s || "").normalize("NFC").toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
    if (!on) return "wait";
    led.delete(id); return same(on.name) === same(name) || on.seen.some((m) => seen.includes(m)) ? "open" : "none";
  }
  if (its === messages) return number ? await ask(id, messages, number) ?? "wait" : "none";
  if (!its || its === teams) return "none";   // only by its own number, never by looking for a name
  return await ask(id, its, name, seen) ?? (await ask(id, chat, null, []), "wait");   // null: only "Use here"
}
async function tabs() {
  const focused = (await chrome.windows.getLastFocused()).id;
  const all = (await chrome.tabs.query({})).filter((t) => !t.incognito), size = {};
  for (const w of await chrome.windows.getAll()) size[w.id] = w;
  const count = (id) => all.filter((t) => t.windowId === id).length;
  const front = all.find((t) => t.active && t.windowId === focused && kind(t.url)), open = front && await inChat(front);
  const picked = (w) => { const l = all.filter((t) => t.highlighted && t.windowId === w); return l.length > 1 && { picked: l.map((t) => ({ id: t.id, url: t.url, title: t.title })) }; };
  return all.filter((t) => t.active || t.audible).map((t) => ({ ...(open && t.id === front.id && { chat: open }), ...(t.active && t.windowId === focused && picked(focused)), id: t.id, url: t.url, title: t.title, active: t.active, audible: !!t.audible,
    focused: t.windowId === focused, alone: count(t.windowId) === 1, app: size[t.windowId]?.type === "app", width: t.width, height: t.height, windowWidth: size[t.windowId]?.width, windowHeight: size[t.windowId]?.height }));
}
// The tab stays where it is; the window just shows its neighbour while the page is being carried.
async function lift(id) {
  const t = await chrome.tabs.get(id), rest = (await chrome.tabs.query({ windowId: t.windowId })).filter((o) => o.id !== id);
  if (!rest.length) return false;
  const near = rest.find((o) => o.id === t.openerTabId) ?? rest.find((o) => o.index === t.index + 1) ?? rest.find((o) => o.index === t.index - 1) ?? rest[0];
  await chrome.tabs.update(near.id, { active: true }); return true;
}
async function putBack(id) { await chrome.tabs.update(id, { active: true }); return true; }
async function close(id, url) {   // only the very page that was thrown, never one opened since
  const t = await chrome.tabs.get(id); if (t.url !== url) return false;
  await chrome.tabs.remove(id); return true;
}
// Where on the page somebody is, and what is half written there. Asked only when the hand takes the page.
async function where(id, url) {
  const t = await chrome.tabs.get(id); if (t.incognito || new URL(t.url).host !== new URL(url).host) return null;
  return await ask(id, spot, !!kind(t.url)) ?? null;
}
// What was half written on the phone goes on here: only into the very chat, or into the new mail that was opened for it.
async function write(m) {
  const all = (await chrome.tabs.query({ url: m.mail ? "https://mail.google.com/*" : kind(m.site) })).filter((t) => !t.incognito && (!m.mail || /[?&]view=cm/.test(t.url))).sort((a, b) => b.id - a.id);
  if (!all.length) return "wait";
  if (m.mail) return await ask(all[0].id, letter, m.mail) ?? "wait";
  const same = (s) => (s || "").normalize("NFC").toLowerCase().replace(/[^\p{L}\p{N}]/gu, ""), on = await inChat(all[0]);
  return on && (same(on.name) || on.name) === (same(m.name) || m.name) ? await ask(all[0].id, type, m.text) ?? "wait" : "wait";
}
// A group's call goes on in WhatsApp itself. Without an open WhatsApp, or for a call between two people, there is nothing to press.
async function join(name, press) {
  const all = (await chrome.tabs.query({ url: kind(WA) })).filter((t) => !t.incognito).sort((a, b) => b.id - a.id); if (!all.length || !name) return "none";
  const id = all[0].id, run = (world, func, ...args) => chrome.scripting.executeScript({ target: { tabId: id }, func, args, world }).then((r) => r[0]?.result);
  if (await run("MAIN", whatsapp, name, [], true) !== "open") return "none";
  if (press) { await chrome.tabs.update(id, { active: true }); await chrome.windows.update(all[0].windowId, { focused: true }); }
  return await run("ISOLATED", joinHere, press) ?? "none";
}
async function open(url) {
  const t = await chrome.tabs.create({ url, active: true }); await chrome.windows.update(t.windowId, { focused: true }); return true;
}

// The button of the add-on: all tabs of this window are picked, the one in front stays there, and the throw begins.
async function every(tab) {
  if (tab.incognito) return;
  const all = await chrome.tabs.query({ windowId: tab.windowId }), front = all.find((t) => t.active) ?? tab;
  await chrome.tabs.highlight({ windowId: tab.windowId, tabs: [front.index, ...all.map((t) => t.index).filter((i) => i !== front.index)] });
  connect(); say({ press: true });
}
chrome.action.onClicked.addListener(every);

function connect() {
  if (port) return;
  port = chrome.runtime.connectNative("in.grabthrow.host");
  port.onMessage.addListener(async (m) => {
    try {
      if (m === "tabs") say(await tabs());
      else if (m.do === "lift") say({ ok: await lift(m.id) });
      else if (m.do === "back") say({ ok: await putBack(m.id) });
      else if (m.do === "close") say({ ok: await close(m.id, m.url) });
      else if (m.do === "chat") say({ ok: true, state: await find(m.site, m.name, m.seen, m.user, m.id) });
      else if (m.do === "join") say({ ok: true, state: await join(m.name, !!m.press) });
      else if (m.do === "spot") say({ ok: true, spot: await where(m.id, m.url) });
      else if (m.do === "write") say({ ok: true, state: await write(m) });
      else if (m.do === "open" && /^https?:\/\//.test(m.url)) say({ ok: await open(m.url) });
      else say({ ok: false });
    } catch (e) { say(m === "tabs" ? [] : { ok: false, why: String(e) }); }
  });
  port.onDisconnect.addListener(() => { void chrome.runtime.lastError; port = undefined; setTimeout(connect, 1000); });
}
chrome.runtime.onStartup.addListener(connect);
chrome.runtime.onInstalled.addListener(connect);
// Whatever happens in Chrome brings a lost link back, and so does the clock.
chrome.tabs.onActivated.addListener(connect); chrome.tabs.onUpdated.addListener(connect); chrome.windows.onFocusChanged.addListener(connect);
chrome.alarms.create("link", { periodInMinutes: 0.5 });
chrome.alarms.onAlarm.addListener(async () => {
  connect();   // and a newer version on the disk replaces this one; Chrome alone keeps running the old one
  const disk = await (await fetch(chrome.runtime.getURL("manifest.json"), { cache: "no-store" })).json();
  if (disk.version !== chrome.runtime.getManifest().version) chrome.runtime.reload();
});
self.addEventListener("install", () => self.skipWaiting());
connect();
