// Runs inside WhatsApp Web and speaks its own language: every chat there has a number of its own, the same one as on the phone.
// Without a name it tells the number of the open chat. With one it opens that chat at once, without the search. null: WhatsApp is still starting.
async function whatsapp(name, seen) {
  const part = (n) => { try { return window.require(n) || null; } catch { return null; } };
  const Chats = part("WAWebCollections")?.Chat, Do = part("WAWebCmd")?.Cmd, all = Chats?.getModelsArray?.() ?? [];
  if (!all.length) return null;
  const plain = (s) => { const l = (s || "").normalize("NFC").toLowerCase().replace(/[^\p{L}\p{N}]/gu, ""); return l || (s || "").replace(/\s/g, ""); };
  const title = (c) => c.formattedTitle || c.name || c.contact?.name || "", open = Chats.getActive?.() ?? all.find((c) => c.active);
  if (name === undefined) {
    if (!open) return null;
    const own = open.id.server === "lid" ? open.contact?.phoneNumber : open.id;
    return own?.user ? { name: title(open), id: own.user + (own.server === "g.us" ? "@g.us" : "@s.whatsapp.net") } : { name: title(open) };
  }
  if (!Do?.openChatBottom) return null;
  const same = all.filter((c) => plain(title(c)) === plain(name) && !c.isParentGroup);
  if (!same.length) return "none";
  let best = same[0];
  if (same.length > 1) {   // the messages on the phone's screen tell which; else the one that was used last
    const mark = async (s) => [...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(plain(s))))].slice(0, 8).map((b) => b.toString(16).padStart(2, "0")).join("");
    const more = part("WAWebChatLoadMessages")?.loadEarlierMsgs, soon = (p) => Promise.race([p, new Promise((r) => setTimeout(r, 900))]).catch(() => 0);
    const marks = await Promise.all(same.map(async (c) => {
      if (seen.length && (c.msgs?.length ?? 0) < 10) await soon((async () => c.loadEarlierMsgs ? c.loadEarlierMsgs() : more?.({ chat: c }))());
      const said = await Promise.all((c.msgs?.getModelsArray?.() ?? []).slice(-60).map((m) => mark(m.caption || (m.type === "chat" ? m.body : "") || "")));
      return said.filter((m) => seen.includes(m)).length;
    }));
    best = same.map((c, i) => [c, marks[i]]).sort((a, b) => b[1] - a[1] || (b[0].t || 0) - (a[0].t || 0))[0][0];
  }
  if (open !== best) await Do.openChatBottom({ chat: best });
  return "open";
}
