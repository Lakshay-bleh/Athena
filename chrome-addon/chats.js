// Runs inside a chat website. Tells which chat is open, or takes one step towards opening one by its name.
// It goes by where things stand on the page, not by the site's own names for them, so a redesign rarely matters.
// search = false: only what is in the list, which is enough where the newest chats come first.
async function chat(name, seen, hunt = true) {
  const plain = (s) => { const l = (s || "").normalize("NFC").toLowerCase().replace(/[^\p{L}\p{N}]/gu, ""); return l || (s || "").replace(/\s/g, ""); };
  const mark = async (s) => [...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(plain(s))))].slice(0, 8).map((b) => b.toString(16).padStart(2, "0")).join("");
  const at = (e) => e.getBoundingClientRect(), there = (e) => { const r = at(e); return r.width > 1 && r.height > 1 && r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth && getComputedStyle(e).visibility !== "hidden"; };
  const own = (e) => [...e.childNodes].filter((n) => n.nodeType === 3).map((n) => n.data).join(" ").trim();
  const texts = (o) => [...o.querySelectorAll("*")].filter((e) => !e.closest("svg,script,style,noscript,[contenteditable=true],textarea") && /[\p{L}\p{N}\p{S}]/u.test(own(e)) && there(e));
  const fields = [...document.querySelectorAll("input:not([type]),input[type=text],input[type=search],textarea,[contenteditable=true],[role=textbox]")].filter(there);
  const box = fields.filter((e) => at(e).bottom > innerHeight * .7).sort((a, b) => at(b).bottom - at(a).bottom)[0];
  let pane = box; while (pane && at(pane).height < innerHeight * .7) pane = pane.parentElement;
  if (pane && (pane === document.body || at(pane).width > innerWidth * .95)) pane = null;
  const inPane = pane ? texts(pane) : [], list = texts(document.body).filter((e) => !pane || !pane.contains(e) && at(e).left < at(pane).left);
  const top = inPane.filter((e) => at(e).bottom < at(pane).top + 72).sort((a, b) => at(a).top - at(b).top || at(a).left - at(b).left), known = new Set(list.map((e) => plain(own(e))));
  const title = top.find((e) => plain(own(e)).length > 2 && known.has(plain(own(e)))) ?? top.find((e) => plain(own(e)).length > 2) ?? top[0];
  const said = async () => Promise.all(inPane.filter((e) => !top.includes(e) && at(e).bottom < at(box).top + 4 && /(\p{L}.*){4}/u.test(own(e))).slice(-14).map((e) => mark(own(e))));
  if (name === undefined) return title ? { name: title.title || own(title), seen: await said() } : null;

  const my = window.athena ??= { tries: 0 }; my.tries++; const want = plain(name ?? ""), same = (e) => plain(own(e)) === want || !!e.title && plain(e.title) === want;
  const clean = () => { if (my.typed) { my.typed = false; const f = fields.find((e) => e !== box && plain(e.value ?? e.textContent) === want); if (f) write(f, ""); } };
  const write = (f, s) => {
    f.focus();
    if ("value" in f) { Object.getOwnPropertyDescriptor(Object.getPrototypeOf(f), "value").set.call(f, s); f.dispatchEvent(new InputEvent("input", { bubbles: true, data: s })); }
    else { getSelection().selectAllChildren(f); document.execCommand(s ? "insertText" : "delete", false, s); }
  };
  const press = (e) => { const r = at(e), o = { bubbles: true, cancelable: true, view: window, button: 0, clientX: r.left + r.width / 2, clientY: r.top + r.height / 2 };
    for (const t of ["pointerdown", "mousedown", "pointerup", "mouseup", "click"]) e.dispatchEvent(new (t[0] === "p" ? PointerEvent : MouseEvent)(t, { ...o, buttons: t.endsWith("down") ? 1 : 0 })); };
  if (name !== null && title && same(title)) { if (my.pressed || !seen.length || (await said()).some((m) => seen.includes(m))) { clean(); delete window.athena; return "open"; } }
  if (my.pressed && my.tries - my.pressed < 6) return "wait";   // the chat is on its way

  const search = fields.filter((e) => e !== box && at(e).top < innerHeight * .4 && at(e).left < innerWidth * .45).sort((a, b) => at(a).top - at(b).top)[0];
  if (hunt && !search && list.length < 25) {   // still starting, or it asks whether to go on in this window
    const ask = [...document.querySelectorAll("[role=dialog],dialog,[aria-modal=true]")].filter(there)[0], b = ask && [...ask.querySelectorAll("button,[role=button]")].filter(there);
    if (b?.length === 2 && my.tries > 2 && !my.asked) { my.asked = true; press(b.sort((x, y) => at(x).left - at(y).left)[1]); }
    return "wait";
  }
  if (name === null) return "wait";
  const row = (e) => { let r = e; while (r.parentElement && at(r.parentElement).height < 130 && at(r.parentElement).width < innerWidth * .6) r = r.parentElement; return r; };
  const hits = []; for (const e of list.filter(same).sort((a, b) => at(a).top - at(b).top)) { const r = row(e); if (at(r).height > 34 && !r.contains(search) && !hits.some((h) => h === r || h.contains(e))) hits.push(r); }
  const last = async (r) => { for (const e of texts(r)) if (!same(e)) for (const t of [own(e), own(e).replace(/^[^:]{1,40}: /, "")]) if (/(\p{L}.*){4}/u.test(t) && seen.includes(await mark(t))) return true; return false; };
  const go = (r) => { press(texts(r).find(same) ?? r); my.pressed = my.tries; return "wait"; };
  for (const r of hits) if (await last(r)) return go(r);   // the very chat: its last message was on the other screen
  if (!hunt) {
    if (hits.length && my.tries > 4) return go(hits[0]);
    if (my.tries > 40) { delete window.athena; return "none"; }
    let roll = list.at(-1); while (roll && !(roll.scrollHeight > roll.clientHeight + 40 && /auto|scroll/.test(getComputedStyle(roll).overflowY))) roll = roll.parentElement;
    if (my.tries > 5 && !hits.length) roll?.scrollBy(0, roll.clientHeight * .7);   // further down the list, where the older chats are
    return "wait";
  }
  if (!search) return hits.length === 1 && my.tries > 4 ? go(hits[0]) : "wait";
  if (!my.typed) { write(search, name); my.typed = true; my.since = my.tries; return "wait"; }
  if (my.tries - my.since < 3) return "wait";   // the list is still being filled
  // After the chats come the messages that hold the name, under a line of their own.
  let first = hits;
  if (hits.length > 1) { const lines = list.filter((e) => !hits.some((h) => h.contains(e)) && texts(row(e)).length === 1 && at(e).top > at(hits[0]).bottom - 6).map((e) => at(e).top), end = Math.min(...lines); first = hits.filter((h) => at(h).top < end); }
  if (first.length === 1) return go(first[0]);
  return my.tries - my.since < 8 ? "wait" : (delete window.athena, first.length ? "many" : "none");
}
