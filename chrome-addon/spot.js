// Runs in the page that is thrown, once, in the moment the hand takes it. Tells where on it somebody is: the second of what plays, the words in the middle of the screen,
// the variant a shop has chosen, and what is half written. talks: this is a chat, so its writing box counts.
function spot(talks) {
  const at = (e) => e.getBoundingClientRect(), one = (s) => (s || "").replace(/\s+/g, " ").trim(), out = {}, there = (e) => { const r = at(e); return r.width > 1 && r.height > 1 && getComputedStyle(e).visibility !== "hidden"; };
  const text = (e) => ("value" in e ? e.value : e.innerText).replace(/\u200b|\ufeff/g, "").replace(/\n+$/, "");

  // Half written. Only a mail and a chat; what stands in any other form stays where it is.
  if (talks) {
    const box = [...document.querySelectorAll("textarea,[contenteditable=true],[role=textbox]")].filter((e) => there(e) && at(e).bottom > innerHeight * .7 && at(e).top < innerHeight).sort((a, b) => at(b).bottom - at(a).bottom)[0];
    if (box && one(text(box))) out.typed = text(box);
    return out;
  }
  if (location.hostname === "mail.google.com") {
    const all = [...document.querySelectorAll("input[name=subjectbox]")].filter(there), subject = all.find((e) => e.closest("[role=dialog],form,table")?.contains(document.activeElement)) ?? all.at(-1);
    let mail = subject; while (mail && !mail.querySelector("[contenteditable=true][role=textbox],textarea[aria-label]")) mail = mail.parentElement;
    if (!mail) return out;
    const body = mail.querySelector("[contenteditable=true][role=textbox]"), copy = body?.cloneNode(true), lines = [];
    copy?.querySelectorAll(".gmail_signature,.gmail_signature_prefix,.gmail_quote,.gmail_quote_container").forEach((e) => e.replaceWith());   // the other side puts its own under it
    const read = (n) => { for (const c of n.childNodes) if (c.nodeType === 3) lines.push(c.data); else if (c.nodeName === "BR") lines.push("\n"); else { if (/^(DIV|P|LI)$/.test(c.nodeName) && lines.length && !lines.at(-1).endsWith("\n")) lines.push("\n"); read(c); } };
    if (copy) read(copy);
    const names = (k) => [...new Set([...mail.querySelectorAll(`[name=${k}]`)].flatMap((e) => [e.value || "", ...[...e.querySelectorAll("[email],[data-hovercard-id]")].map((x) => x.getAttribute("email") || x.getAttribute("data-hovercard-id"))]).join(",").match(/[^\s@,;<>"]+@[^\s@,;<>"]+/g) ?? [])];
    const to = names("to"), cc = names("cc"), bcc = names("bcc");
    out.mail = { to: to.length ? to : [...new Set([...mail.querySelectorAll("[email],[data-hovercard-id*='@']")].filter((e) => !body?.contains(e)).map((e) => e.getAttribute("email") || e.getAttribute("data-hovercard-id")))].filter((a) => !cc.includes(a) && !bcc.includes(a)), cc, bcc, subject: subject.value, text: lines.join("").replace(/\u00a0/g, " ").trim() };
    return out;
  }

  // Proton Mail: the names of its parts are in its own source, github.com/ProtonMail/WebClients, packages/mail-composer. The text is in a frame of its own.
  if (location.hostname === "mail.proton.me") {
    const subject = [...document.querySelectorAll("[data-testid='composer:subject']")].filter(there).at(-1), frame = "[data-testid=rooster-iframe]";
    let mail = subject; while (mail && !mail.querySelector(frame)) mail = mail.parentElement;
    if (!mail) return out;
    const field = (k) => [...mail.querySelectorAll(`[data-testid='composer:${k}-field'] [data-testid^='remove-address-button-']`)].map((e) => e.dataset.testid.slice("remove-address-button-".length)).filter((a) => a.includes("@"));
    let body; try { body = mail.querySelector(frame).contentDocument?.querySelector("[contenteditable=true]"); } catch { /* it lets nobody in */ }
    const copy = body?.cloneNode(true); copy?.querySelectorAll(".protonmail_signature_block,.protonmail_quote").forEach((e) => e.remove());
    const lines = []; const read = (n) => { for (const c of n.childNodes) if (c.nodeType === 3) lines.push(c.data); else if (c.nodeName === "BR") lines.push("\n"); else { if (/^(DIV|P|LI)$/.test(c.nodeName) && lines.length && !lines.at(-1).endsWith("\n")) lines.push("\n"); read(c); } };
    if (copy) read(copy);
    out.mail = { to: field("to"), cc: field("cc"), bcc: field("bcc"), subject: subject.value, text: lines.join("").replace(/[\u200b\ufeff]/g, "").replace(/\u00a0/g, " ").trim() };
    return out;
  }

  // What plays: the largest one that has begun. A silent loop is decoration.
  const size = (e) => at(e).width * at(e).height, film = [...document.querySelectorAll("video,audio")].filter((e) => e.currentTime > 0 && !e.ended && !(e.muted && e.loop)).sort((a, b) => !b.paused - !a.paused || size(b) - size(a))[0];
  const now = navigator.mediaSession?.metadata, song = one(now?.title);
  if (film && (!film.paused || film.currentTime > 5)) Object.assign(out, { at: film.currentTime, long: isFinite(film.duration) ? film.duration : 0, runs: !film.paused, song: song || one(document.title) });
  else if (song) out.song = song;
  if (song) {   // a list may be open while one song of it plays: its own link carries its name
    const own = [...document.querySelectorAll("a[href]")].filter((a) => a.host === location.host && /\/(track|episode|song)\/|\/watch\?(.*&)?v=/.test(a.pathname + a.search) && one(a.textContent) === song);
    const which = (a) => new URLSearchParams(a.search).get("v") ?? a.pathname, low = own.filter((a) => there(a) && at(a).top > innerHeight * .8), hit = new Set((low.length ? low : own).map(which));
    if (hit.size === 1 && !(location.pathname + location.search).includes([...hit][0])) out.link = (low[0] ?? own[0]).href.split("&list=")[0];
  }
  const code = document.querySelector("input#ASIN")?.value; if (code) out.code = code;
  if (out.at || out.song) return out;

  const whole = one(document.body.innerText).toLowerCase(), once = (s) => { const l = s.toLowerCase(), first = whole.indexOf(l); return first >= 0 && whole.indexOf(l, first + 1) < 0 && l.split(" ").length > 3; };

  // Words somebody has marked are the place that is meant, wherever the page is scrolled to.
  const marked = one(String(getSelection())).split(" ");
  for (let n = Math.min(18, marked.length); n > 3; n--) { const s = marked.slice(0, n).join(" "); if (once(s)) { out.words = s; return out; } }

  // The words in the middle, where a browser puts words it is sent to. Only when somebody has scrolled at all.
  let far = scrollY; for (let e = document.elementFromPoint(innerWidth / 2, innerHeight / 2); e; e = e.parentElement) far = Math.max(far, e.scrollTop);
  if (far < innerHeight * .5) return out;
  const mid = innerHeight / 2, off = (e) => { const r = at(e); return r.top <= mid && r.bottom >= mid ? 0 : Math.min(Math.abs(r.top - mid), Math.abs(r.bottom - mid)); };
  const blocks = [...document.querySelectorAll("p,h1,h2,h3,h4,h5,h6,li,dd,dt,td,blockquote,pre,figcaption")].filter((e) => there(e) && off(e) < mid && !e.querySelector("p,li,td,pre,blockquote") && !e.closest("nav,header,footer,aside,[contenteditable=true]") && one(e.innerText).split(" ").length > 3).sort((a, b) => off(a) - off(b));
  for (const e of blocks.slice(0, 12)) {
    const r = at(e), all = one(e.innerText).split(" "), skip = r.height > innerHeight * .4 && r.top < mid ? Math.min(all.length - 6, Math.floor(all.length * (mid - r.top) / r.height)) : 0;   // a long paragraph: from the line in the middle
    for (let n = 6; n <= 18; n += 4) {   // as many words as it takes for them to stand on the page only once
      const s = all.slice(Math.max(0, skip), Math.max(0, skip) + n).join(" ");
      if (once(s)) { out.words = s; return out; }
    }
  }
  return out;
}

// Puts what was half written on the phone into the box of the open chat. It never presses a key, so nothing is sent. What already stands there is left alone.
function type(text) {
  const at = (e) => e.getBoundingClientRect(), box = [...document.querySelectorAll("textarea,[contenteditable=true],[role=textbox]")].filter((e) => at(e).width > 1 && at(e).bottom > innerHeight * .7).sort((a, b) => at(b).bottom - at(a).bottom)[0];
  if (!box) return "wait";
  const has = () => ("value" in box ? box.value : box.innerText).replace(/[\s\u200b\ufeff]/g, ""), want = text.replace(/[\s\u200b\ufeff]/g, "");
  if (has()) return has() === want ? "open" : "full";
  fill(box, text); return has() === want ? "open" : "wait";
  function fill(e, s) {
    e.focus();
    if ("value" in e) { Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e), "value").set.call(e, s); e.dispatchEvent(new InputEvent("input", { bubbles: true, data: s })); return; }
    getSelection().selectAllChildren(e); getSelection().collapseToEnd();
    s.split("\n").forEach((l, n) => { if (n) document.execCommand("insertLineBreak"); if (l) document.execCommand("insertText", false, l); });
  }
}

// The same for a mail, in the empty one that was opened for it.
function letter(d) {
  const there = (e) => e.getBoundingClientRect().width > 1, subject = [...document.querySelectorAll("input[name=subjectbox]")].filter(there)[0], body = [...document.querySelectorAll("[contenteditable=true][role=textbox]")].filter(there)[0];
  if (!subject || !body) return "wait";
  const set = (e, s) => { e.focus(); Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e), "value").set.call(e, s); for (const t of ["input", "change"]) e.dispatchEvent(new Event(t, { bubbles: true })); };
  const my = window.athenaMail ??= {}, flat = (s) => (s || "").replace(/\s/g, "");
  if (!my.begun) { if (subject.value || document.activeElement === body && flat(body.innerText)) return "full"; my.begun = true; }
  for (const k of ["to", "cc", "bcc"]) {
    if (!d[k]?.length || my[k]) continue;
    const e = [...document.querySelectorAll(`textarea[name=${k}],input[name=${k}],[name=${k}] input,[name=${k}] textarea`)].filter(there)[0];
    if (!e) { if (k === "to") return "wait"; continue; }   // the lines for copies are folded away
    set(e, d[k].join(", ") + ", "); e.blur(); my[k] = true;
  }
  if (d.subject && subject.value !== d.subject) set(subject, d.subject);
  if (d.text && !my.text) {   // above the signature
    my.text = true; body.focus(); getSelection().selectAllChildren(body); getSelection().collapseToStart();
    d.text.split("\n").forEach((l, n) => { if (n) document.execCommand("insertLineBreak"); if (l) document.execCommand("insertText", false, l); });
  }
  const good = subject.value === (d.subject ?? "") && flat(body.innerText).includes(flat(d.text)); if (good) delete window.athenaMail;
  return good ? ["cc", "bcc"].some((k) => d[k]?.length && !my[k]) ? "some" : "open" : "wait";
}
