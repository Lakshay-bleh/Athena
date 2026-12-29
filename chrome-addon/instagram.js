// Runs inside Instagram's messages. Tells whose chat is open: by the person's own user name, which leads into the same chat on the phone, or for a group by the number in the address.
function instagram() {
  const thread = /^\/direct\/t\/(\d+)/.exec(location.pathname)?.[1];
  if (!thread) return null;
  const at = (e) => e.getBoundingClientRect(), box = [...document.querySelectorAll("[contenteditable=true],textarea,[role=textbox]")].filter((e) => at(e).width > 1).sort((a, b) => at(b).bottom - at(a).bottom)[0];
  let pane = box; while (pane && at(pane).height < innerHeight * .7) pane = pane.parentElement;
  const names = new Set(); if (pane) for (const a of pane.querySelectorAll("a[href]")) { const m = /^\/([a-z0-9._]{1,30})\/?$/i.exec(a.getAttribute("href")), r = at(a); if (m && r.width > 1 && r.bottom < at(pane).top + 90 && !["direct", "explore", "reels", "accounts"].includes(m[1])) names.add(m[1]); }
  return { id: names.size === 1 ? "@" + [...names][0] : "t/" + thread };
}
