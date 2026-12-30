// Google Messages names a chat by its number only while the person isn't saved in the contacts. A saved name says nothing exact, so then the chat stays unknown.
function phoneNumber(s) { const n = (s || "").replace(/[\s().\-\u2010-\u2015\u200e\u200f\u202a-\u202e\u2066-\u2069]/g, ""); return /^\+?\d{5,15}$/.test(n) ? n : null; }

// Runs inside Google Messages. Opens the chat with exactly this number, by the address its line in the list leads to.
function messages(number) {
  const at = (e) => e.getBoundingClientRect(), there = (e) => at(e).width > 1 && at(e).height > 1;
  const digits = (s) => { const n = (s || "").replace(/[\s().\-\u2010-\u2015\u200e\u200f\u202a-\u202e\u2066-\u2069]/g, ""); return /^\+?\d{5,15}$/.test(n) ? n : null; };
  const place = (a) => /\/conversations\/([\w-]+)/.exec(a.getAttribute("href"))?.[1], my = window.athena ??= { tries: 0 }; my.tries++;
  // The name is the first thing written in a line. Below it stands the last message, which can be a number too.
  const name = (a) => [...a.querySelectorAll("*")].filter((e) => there(e) && !e.closest("svg") && [...e.childNodes].some((n) => n.nodeType === 3 && n.data.trim())).sort((x, y) => at(x).top - at(y).top || at(x).left - at(y).left)[0]?.textContent;
  const rows = [...document.querySelectorAll('a[href*="/conversations/"]')].filter((a) => there(a) && place(a) !== "new");
  if (!rows.length) return my.tries > 60 ? (delete window.athena, "none") : "wait";   // still starting, or not paired with the phone
  const same = rows.filter((a) => digits(name(a)) === number), ids = new Set(same.map(place));
  if (ids.size > 1) { delete window.athena; return "many"; }
  if (ids.size === 1) {
    if (/\/conversations\/([\w-]+)/.exec(location.pathname)?.[1] === place(same[0])) { delete window.athena; return "open"; }
    if (!my.pressed || my.tries - my.pressed > 6) { my.pressed = my.tries; same[0].click(); }
    return "wait";
  }
  if (my.tries > 24) { delete window.athena; return "none"; }
  if (my.tries > 3) rows.at(-1).scrollIntoView();   // the older chats load further down
  return "wait";
}
