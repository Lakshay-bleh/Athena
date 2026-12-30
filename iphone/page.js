/* What is seen and tapped. The line to the laptop is in line.js. */
(function () {
  'use strict';
  const {Line, Away, Forgotten} = globalThis.Athena, $ = id => document.getElementById(id), line = new Line(localStorage, (...a) => fetch(...a));
  const have = new Map();   // what lies on the page: id -> its card
  // Only what a browser shows without running anything in it. Everything else can be saved, not opened: it would run as a part of this page
  const SHOWS = /^(image\/(jpeg|png|gif|webp|heic|heif|avif)|video\/(mp4|quicktime|webm)|audio\/[\w.+-]+|application\/pdf)$/;
  let going = false, sending = false;

  function make(tag, words, more) { const e = document.createElement(tag); if (words) e.textContent = words; return Object.assign(e, more); }
  function say(words) { $('say').textContent = words; }
  function only(id) { for (const s of ['meet', 'home']) $(s).hidden = s !== id; }

  // what comes

  function link(url) { try { const u = new URL(url); return u.protocol === 'https:' || u.protocol === 'http:' ? u : null; } catch (e) { return null; } }

  function done(item) {
    const card = have.get(item.id);
    if (card && card.address) setTimeout(() => URL.revokeObjectURL(card.address), 60000);   // it may still be opening
    if (card) card.remove();
    line.ask({t: 'gone', id: item.id}).catch(() => {});
    $('none').hidden = $('came').children.length > 0;
  }

  function card(item) {
    const c = make('article');
    have.set(item.id, c);
    c.append(make('h3', item.name || (item.kind === 'link' ? 'A link' : item.kind === 'text' ? 'A text' : 'A file')));
    $('came').prepend(c); $('none').hidden = true;
    return c;
  }

  function row(c, item, ...buttons) {
    const r = make('p', '', {className: 'row'});
    r.append(...buttons, make('button', 'Done', {className: 'soft', onclick: () => done(item)}));
    c.append(r);
  }

  function copy(words) {
    const t = make('textarea', '', {value: words, readOnly: true});
    document.body.append(t); t.select(); t.setSelectionRange(0, words.length);
    let ok = false;
    try { ok = document.execCommand('copy'); } catch (e) { /* not allowed */ }
    t.remove();
    return ok;
  }

  async function show(item) {
    const c = card(item);
    if (item.kind === 'link') {
      const u = link(item.url);
      if (!u) c.append(make('p', 'This link can’t be opened here.'));
      else c.append(make('p', u.hostname, {className: 'small'}));
      row(c, item, ...(u ? [make('a', 'Open', {className: 'button', href: u.href, target: '_blank', rel: 'noopener noreferrer'})] : []));
    } else if (item.kind === 'text') {
      c.append(make('p', item.text, {className: 'text'}));
      const b = make('button', 'Copy');
      b.onclick = () => { b.textContent = copy(item.text) ? 'Copied' : 'Hold the text to copy it'; };
      row(c, item, b);
    } else {
      const bar = make('progress', '', {max: 1, value: 0});
      c.append(bar);
      try {
        const parts = await line.bring(item, v => { bar.value = v; }), shows = SHOWS.test(item.type);
        c.address = URL.createObjectURL(new Blob(parts, {type: shows ? item.type : 'application/octet-stream'}));
        bar.remove();
        if (item.type.startsWith('image/') && shows) c.append(make('img', '', {src: c.address, alt: item.name}), make('p', 'Hold the picture to put it in Photos.', {className: 'small'}));
        row(c, item, ...(shows ? [make('a', 'Open', {className: 'button', href: c.address, target: '_blank'})] : []), make('a', 'Save', {className: 'button', href: c.address, download: item.name}));
      } catch (e) {
        bar.remove(); have.delete(item.id); c.remove();   // it is asked for again
        $('none').hidden = $('came').children.length > 0;
        throw e;
      }
    }
    await line.ask({t: 'got', id: item.id});   // only now does it leave the laptop's screen
  }

  async function listen() {
    if (going) return;
    going = true;
    let wait = 1000;
    while (!document.hidden && line.me) {
      try {
        const a = await line.next([...have.keys()]);
        say('Your laptop is here');
        wait = 1000;
        for (const item of a.items || []) if (!have.has(item.id)) await show(item);
      } catch (e) {
        if (e instanceof Forgotten) { line.forget(); start('This page isn’t connected any more. If Athena is on your Home Screen, open it there. Else scan the laptop’s code again.'); break; }
        say(e instanceof Away ? 'Looking for your laptop. It must be on and on the same Wi-Fi' : e.message || 'That didn’t work. It is tried again');
        await new Promise(r => setTimeout(r, wait));
        wait = Math.min(wait * 2, 15000);
      }
    }
    going = false;
  }

  // what goes

  function chosen() { return Array.from($('files').files || []); }
  function names() { const f = chosen(); $('chosen').textContent = !f.length ? 'Choose photos or files' : f.length === 1 ? f[0].name : f.length + ' files'; }

  async function send() {
    if (sending) return;
    const files = chosen(), words = $('words').value.trim(), said = $('said');
    if (!files.length && !words) { said.textContent = 'Choose something or paste a link first.'; return; }
    sending = true; $('throw').disabled = true;
    try {
      let a = {ok: true, how: ''};
      if (words) { said.textContent = 'On its way…'; a = await line.ask({t: 'text', text: words}, 20000); if (a.ok) $('words').value = ''; }
      for (let i = 0; a.ok && i < files.length; i++)
        a = await line.send(files[i], i < files.length - 1, files.length > 1, v => { said.textContent = 'On its way… ' + Math.round(100 * (i + v) / files.length) + ' %'; });
      if (a.ok && files.length) { $('files').value = ''; names(); }
      said.textContent = a.ok ? a.how : a.why;
    } catch (e) { said.textContent = e instanceof Away ? 'The laptop didn’t answer, so it is still here. Try again.' : 'That didn’t work. Try again.'; }
    sending = false; $('throw').disabled = false;
  }

  // the Home Screen has a memory of its own, so its page gets a code of its own: it stands in the address that is saved

  async function move() {
    try {
      const a = await line.ask({t: 'move'});
      history.replaceState(null, '', '/#' + a.code);
      $('moving').textContent = 'Now tap Share, then “Add to Home Screen”, and open Athena there within ten minutes. If it asks for a code, type ' + a.code.match(/.{4}/g).join(' ');
    } catch (e) { $('moving').textContent = 'The laptop didn’t answer. Try again.'; }
  }

  async function shortcut() {
    try {
      const a = await line.ask({t: 'shortcut'});
      $('address').textContent = location.origin; $('id').textContent = a.id; $('key').textContent = a.key; $('recipe').hidden = false;
    } catch (e) { $('key').textContent = 'The laptop didn’t answer. Try again.'; $('recipe').hidden = false; }
  }

  // the beginning

  const kind = () => /iPad/.test(navigator.userAgent) || /Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1 ? 'iPad' : /iPhone/.test(navigator.userAgent) ? 'iPhone' : 'Browser';

  async function meet(code) {
    $('why').textContent = 'One moment…';
    try {
      if (await line.pair(code, kind())) { start(); return; }
      $('why').textContent = 'This code doesn’t work any more. Take the one that is on the laptop now.';
    } catch (e) { $('why').textContent = e instanceof Away ? 'The laptop didn’t answer. It must be on the same Wi-Fi.' : 'That didn’t work. Take the code that is on the laptop now.'; }
  }

  function start(why) {
    if (!line.me) { only('meet'); if (why) $('why').textContent = why; return; }
    only('home'); $('none').hidden = have.size > 0;
    listen();
  }

  $('files').onchange = names;
  $('throw').onclick = send;
  $('move').onclick = move;
  $('shortcut').onclick = shortcut;
  $('go').onclick = () => meet($('code').value);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) start(); });
  const code = location.hash.slice(1);
  if (code) history.replaceState(null, '', '/');   // a code never stays in the address or the history
  if (code && !line.me) { only('meet'); meet(code); } else if (code) meetAgain(code); else start();

  /** This page has a key already. A fresh code gives it a new one; an old one, such as in the Home Screen's address, changes nothing. */
  async function meetAgain(code) {
    try { await line.pair(code, kind()); } catch (e) { /* the old key still counts */ }
    start();
  }
})();
