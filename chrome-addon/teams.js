// Runs inside Teams. Tells the open chat's own number: from the address when it stands there, else from the one line of the list that is chosen.
// It looks for what a chat's number looks like, not for Teams' own names of things. A channel can't be opened by its number alone, so it counts as unknown.
function teams() {
  const all = (s) => { try { s = decodeURIComponent(s); } catch { /* an ordinary text with a % in it */ } return s.match(/19:[\w.-]+@[\w.]+\w/g) ?? []; };
  const there = (e) => { const r = e.getBoundingClientRect(); return r.width > 1 && r.height > 1; };
  let ids = new Set(all(location.href));
  if (!ids.size) for (const row of document.querySelectorAll("[aria-selected=true],[aria-current]:not([aria-current=false])")) if (there(row)) for (const e of [row, ...row.querySelectorAll("*")]) for (const a of e.attributes) for (const id of all(a.value)) ids.add(id);
  const [id] = ids; return ids.size === 1 && /@(thread\.v2|unq\.gbl\.spaces)$/.test(id) ? { id } : null;
}
