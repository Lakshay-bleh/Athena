// Runs inside Telegram Web, both its versions (/k/ and /a/), the way whatsapp.js does in WhatsApp Web. A person's number stands as it is, that of a group or channel after a minus.
// Without a name it tells the open chat. With one it opens that chat by its number, without the search. null: Telegram is still starting.
async function telegram(name, seen) {
  const plain = (s) => { const l = (s || "").normalize("NFC").toLowerCase().replace(/[^\p{L}\p{N}]/gu, ""); return l || (s || "").replace(/\s/g, ""); };
  const mark = async (s) => [...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(plain(s))))].slice(0, 8).map((b) => b.toString(16).padStart(2, "0")).join("");
  const person = (u, first, last) => [first, last].filter(Boolean).join(" ") || u?.title || "", CHANNEL = 10n ** 12n;
  const raw = (id) => { const n = BigInt(id); return n < -CHANNEL ? `-${-n - CHANNEL}` : `${n}`; };   // /a/ writes channels as -100…, the phone's app and /k/ don't
  const texts = async (list) => { let n = 0; for (const t of list) if (t && seen.includes(await mark(t))) n++; return n; };
  // Of several with one name: the one whose messages were on the phone's screen, else the one used last.
  const pick = async (same, words) => {
    if (same.length < 2) return same[0];
    const n = seen.length ? await Promise.all(same.map(async (c) => { try { return await texts(await words(c)); } catch { return 0; } })) : same.map(() => 0);
    return same.map((c, i) => [c, n[i], i]).sort((a, b) => b[1] - a[1] || a[2] - b[2])[0][0];
  };

  const im = window.appImManager;
  if (im) {
    const M = im.managers, peer = im.chat?.peerId;
    if (!M?.dialogsStorage) return null;
    const load = async (id) => window.apiManagerProxy?.getPeer?.(id) ?? await M.appPeersManager.getPeer(id);
    const called = (p) => p ? person(p, p.first_name, p.last_name) : "", me = (p) => !!p?.pFlags?.self;
    if (name === undefined) return peer ? { name: called(await load(peer)), id: raw(peer) } : null;
    const all = await M.dialogsStorage.getCachedDialogs(true);
    if (!all?.length) return null;
    const peers = await Promise.all(all.map((d) => load(d.peerId).catch(() => null)));
    const same = all.filter((d, i) => plain(called(peers[i])) === plain(name) || me(peers[i]) && plain(name) === "savedmessages");
    if (!same.length) return "none";
    const Msg = M.appMessagesManager, best = await pick(same, async (d) => {
      const h = await Msg.getHistory({ peerId: d.peerId, limit: 40 });
      return (await Promise.all((h.history ?? []).map((m) => Msg.getMessageByPeer(d.peerId, m)))).map((m) => m?.message);
    });
    if (`${peer}` !== `${best.peerId}`) await im.setInnerPeer({ peerId: best.peerId });
    return "open";
  }

  if (!location.pathname.startsWith("/a")) return null;
  const slot = new URLSearchParams(location.search).get("account"), key = "tt-global-state" + (slot && slot !== "1" ? "_" + slot : "");
  const state = (await indexedDB.databases()).some((d) => d.name === "tt-data") && await new Promise((done) => {
    const o = indexedDB.open("tt-data"); o.onerror = () => done(null);
    o.onsuccess = () => { try { const g = o.result.transaction("store").objectStore("store").get(key); g.onsuccess = () => { done(g.result); o.result.close(); }; g.onerror = () => done(null); } catch { done(null); } };
  });
  const chats = state?.chats?.byId ?? {}, users = state?.users?.byId ?? {}, now = /^#(-?\d+)(_|$)/.exec(location.hash)?.[1];
  const called = (id) => person(chats[id], users[id]?.firstName, users[id]?.lastName);
  if (name === undefined) return now ? { ...(called(now) && { name: called(now) }), id: raw(now) } : null;
  const ids = Object.keys(chats);
  if (!ids.length) return null;
  const order = [...(state.chats.listIds?.active ?? []), ...(state.chats.listIds?.archived ?? [])], place = (id) => (order.indexOf(id) + 1) || 1e6;
  const same = ids.filter((id) => plain(called(id)) === plain(name) || id === state.currentUserId && plain(name) === "savedmessages").sort((a, b) => place(a) - place(b));
  if (!same.length) return "none";
  const best = await pick(same, async (id) => Object.values(state.messages?.byChatId?.[id]?.byId ?? {}).map((m) => m.content?.text?.text));
  if (now === best) return "open";
  const row = [...document.querySelectorAll(`a[href="#${best}"]`)].find((e) => e.offsetParent);
  if (row) { for (const t of ["mousedown", "mouseup", "click"]) row.dispatchEvent(new MouseEvent(t, { bubbles: true, cancelable: true, view: window, button: 0 })); await new Promise((r) => setTimeout(r, 500)); if (location.hash.startsWith("#" + best)) return "open"; }
  location.hash = best; location.reload();   // it reads the chat's number from the address only while it starts
  return new Promise(() => {});
}
