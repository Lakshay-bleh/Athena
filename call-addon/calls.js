// Takes over a call that was thrown from the phone. "ready" opens the site and finds the person; only then may the phone hang up. "call" presses the button.
let port, job = { step: "idle" };
const SITES = {
  whatsapp: { url: "https://web.whatsapp.com/", match: "https://web.whatsapp.com/*" },
  telegram: { url: "https://web.telegram.org/a/", match: "https://web.telegram.org/a/*" },
  instagram: { url: "https://www.instagram.com/direct/inbox/", match: "https://www.instagram.com/*" },
};
const rest = (ms) => new Promise((r) => setTimeout(r, ms));

/** Runs inside the page. It never writes or sends anything: it looks for one name and presses one call button. */
async function inPage(what, site, name, video) {
  const rest = (ms) => new Promise((r) => setTimeout(r, ms)), seen = (e) => e && e.getClientRects().length > 0;
  const same = (a, b) => a.normalize("NFKC").replace(/[\u200e\u200f\u202a-\u202e\u2066-\u2069]/g, "").replace(/\s+/g, " ").trim().toLowerCase() === b.normalize("NFKC").replace(/[\u200e\u200f\u202a-\u202e\u2066-\u2069]/g, "").replace(/\s+/g, " ").trim().toLowerCase();
  const until = async (f, ms) => { for (const end = Date.now() + ms; ;) { const v = f(); if (v || Date.now() > end) return v; await rest(120); } };
  const P = {
    whatsapp: { in: "#pane-side", out: "canvas[aria-label], [data-ref]", search: "#side [contenteditable=true], #side input[type=text], [data-tab='3']", rows: "#pane-side span[title]", text: (e) => e.title, head: "#main header", title: "#main header span[title], #main header [data-testid*=chat-title], #main header span[dir=auto]" },
    telegram: { in: "#telegram-search-input", out: "#auth-qr-form, #auth-phone-number-form", search: "#telegram-search-input", rows: "#LeftColumn .ListItem .fullName", head: ".MiddleHeader", title: ".MiddleHeader .fullName" },
    instagram: { in: "a[href^='/direct/']", out: "input[type=password]", search: null, rows: "[role=main] [role=button] span[dir=auto], [role=list] span[dir=auto], [role=navigation] span[dir=auto]", head: "[role=main]", title: "[role=main] a[href^='/'] span[dir=auto], [role=main] h2 span" },
  }[site];
  const words = (e) => [e, ...e.querySelectorAll("[data-icon], [aria-label], [title], [data-testid], i, svg title")].map((x) => [x.getAttribute("aria-label"), x.getAttribute("title"), x.dataset?.icon, x.dataset?.testid, typeof x.className === "string" ? (x.className.match(/icon-[\w-]+/g) || []).join(" ") : "", x.tagName === "title" ? x.textContent : ""].join(" ")).join(" ").toLowerCase();
  const VIDEO = /video[- _]?call|videocam|icon-video|start video|видеозвон/, VOICE = /(voice|audio|phone)[- _]?call|audio-call|icon-phone|wds-ic-call\b|\bcall\b/, NOT = /end call|join call|call log|calls? tab|schedule|link|new group|search|mute/;
  const press = (e) => { const b = e.closest("button, [role=button], [role=menuitem], [role=listitem], [role=row], .ListItem-button, a, li") || e; for (const t of ["pointerdown", "mousedown", "pointerup", "mouseup", "click"]) b.dispatchEvent(new (t[0] === "p" ? PointerEvent : MouseEvent)(t, { bubbles: true, cancelable: true, view: window, button: 0 })); };
  const controls = (root) => [...(root?.querySelectorAll("button, [role=button], [role=menuitem], li[role=button]") || [])].filter((b) => seen(b) && b.getAttribute("aria-disabled") !== "true" && !b.disabled && !NOT.test(words(b)));
  const button = () => { const all = controls(document.querySelector(P.head)); return all.find((b) => (video ? VIDEO : VOICE).test(words(b)) && !(video ? false : VIDEO.test(words(b)))) || all.find((b) => VIDEO.test(words(b)) || VOICE.test(words(b))); };
  const text = P.text || ((e) => e.textContent);
  const open = () => { const h = [...document.querySelectorAll(P.title)].filter(seen); return h.some((e) => same(e.textContent, name)); };

  if (what === "ready") {
    await until(() => document.querySelector(P.in) || document.querySelector(P.out) || [...document.querySelectorAll("button, [role=button]")].some((b) => /^use here$/i.test(b.textContent.trim())), 20000);
    const here = [...document.querySelectorAll("button, [role=button]")].find((b) => /^use here$/i.test(b.textContent.trim())); if (here) { press(here); await until(() => document.querySelector(P.in), 12000); }
    if (!document.querySelector(P.in)) return document.querySelector(P.out) ? "signin" : "slow";
    if (!open()) {
      let box = P.search && [...document.querySelectorAll(P.search)].find(seen);
      const rows = () => { const r = new Set(); for (const e of document.querySelectorAll(P.rows)) if (seen(e) && same(text(e), name)) r.add(e.closest("[role=listitem], [role=row], .ListItem, [role=button]") || e); return [...r]; };
      let found = rows();
      if (box) {   // the whole list is asked, so two people with the same name are noticed
        box.focus(); if (box.isContentEditable) { document.getSelection().selectAllChildren(box); document.execCommand("insertText", false, name); } else { Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(box, name); box.dispatchEvent(new Event("input", { bubbles: true })); }
        await rest(900); found = await until(() => { const r = rows(); return r.length ? r : null; }, 6000) || []; await rest(500); found = rows();
      }
      const chats = found.filter((r) => !found.some((o) => o !== r && o.contains(r)));
      if (chats.length !== 1) return chats.length ? "several" : "nobody";
      press(chats[0].querySelector("span[title], .fullName, span[dir=auto]") || chats[0]);
      if (!await until(open, 6000)) return "nobody";
    }
    return await until(button, 5000) ? "ready" : "nobutton";
  }
  if (!open()) return "nobody";   // never anybody else
  const b = button(); if (!b) return "nobutton"; press(b); await rest(350);
  const menu = await until(() => [...document.querySelectorAll("[role=menu], [role=dialog], [role=application], .Menu, [data-animate-dropdown-item]")].flatMap(controls).concat(controls(document.querySelector("[role=menu]")), [...document.querySelectorAll("[role=menuitem], .MenuItem, li[data-animate-dropdown-item]")].filter(seen)).find((e) => { const w = words(e) + " " + e.textContent.toLowerCase(); return !NOT.test(w) && (video ? VIDEO.test(w) : VOICE.test(w) && !VIDEO.test(w)); }), 900);
  if (menu) press(menu);
  return "called";
}

async function run(tab, ...a) { const [r] = await chrome.scripting.executeScript({ target: { tabId: tab }, func: inPage, args: a }); return r?.result ?? "slow"; }

async function ready(m) {
  const s = SITES[m.site]; if (!s || !m.name) return "nobody";
  for (const k of ["microphone", "camera", "popups"]) await chrome.contentSettings[k].set({ primaryPattern: s.match.replace(/\/[^/]*\/?\*$/, "/*").replace("/a/*", "/*"), setting: "allow" }).catch(() => {});   // only for this site
  let tab = (await chrome.tabs.query({ url: s.match })).find((t) => !t.incognito);
  if (tab) { await chrome.tabs.update(tab.id, { active: true }); await chrome.windows.update(tab.windowId, { focused: true, state: "normal" }); }
  else tab = (await chrome.windows.create({ url: s.url, type: "popup", width: 1180, height: 820, focused: true })).tabs[0];
  for (let i = 0; i < 150 && (await chrome.tabs.get(tab.id)).status !== "complete"; i++) await rest(100);
  job.tab = tab.id; return run(tab.id, "ready", m.site, m.name, !!m.video);
}

const same = (a, b) => ["site", "name", "video"].every((k) => a[k] === b[k]);
function connect() {
  if (port) return;
  port = chrome.runtime.connectNative("in.grabthrow.host");
  port.onMessage.addListener((m) => {
    if (m.do === "ready") { const mine = job = { step: "busy", ask: m }; ready(m).then((r) => { mine.step = r; }, (e) => { mine.step = "slow"; console.warn(e); }); port.postMessage({ ok: true }); }
    else if (m.do === "call" && job.step === "ready" && same(job.ask, m)) { const mine = job; mine.step = "busy"; run(mine.tab, "call", m.site, m.name, !!m.video).then((r) => { mine.step = r; }, () => { mine.step = "slow"; }); port.postMessage({ ok: true }); }
    else if (m.do === "how") port.postMessage({ ok: true, step: job.step });
    else port.postMessage({ ok: false });
  });
  port.onDisconnect.addListener(() => { void chrome.runtime.lastError; port = undefined; setTimeout(connect, 1000); });
}
chrome.runtime.onStartup.addListener(connect); chrome.runtime.onInstalled.addListener(connect);
chrome.tabs.onActivated.addListener(connect); chrome.windows.onFocusChanged.addListener(connect);
chrome.alarms.create("link", { periodInMinutes: 0.5 }); chrome.alarms.onAlarm.addListener(connect);
connect();
