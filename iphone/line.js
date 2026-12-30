/* The line to the laptop: who this page is, and one numbered, sealed message after the other. Nothing here touches the screen. */
(function (all) {
  'use strict';
  const S = all.Seal, JSON_ = 0, DATA = 2, PIECE = 1 << 19;
  const text = b => new TextDecoder().decode(b), to64 = b => btoa(Array.from(b, x => String.fromCharCode(x)).join('')), from64 = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));

  class Away extends Error {}      // the laptop doesn't answer
  class Forgotten extends Error {} // it doesn't know this page any more

  class Line {
    /** store: like localStorage. fetch: the browser's own. */
    constructor(store, fetch) { this.store = store; this.fetch = fetch; this.now = null; this.opening = null; }

    get me() { try { return JSON.parse(this.store.getItem('athena')) || null; } catch (e) { return null; } }

    async post(path, body, patience) {
      const stop = new AbortController(), late = setTimeout(() => stop.abort(), patience || 12000);
      try { return await this.fetch(path, {method: 'POST', body, signal: stop.signal, cache: 'no-store', credentials: 'omit'}); }
      catch (e) { throw new Away(); }
      finally { clearTimeout(late); }
    }

    /** Shows the laptop the code without saying it, and gets a key of its own. False when the code is wrong or used up. */
    async pair(code, name) {
      const secret = S.words(code.toUpperCase().replace(/[^A-Z2-9]/g, '')), n = S.fresh(16), key = S.hmac(secret, S.words('athena page pair'), n);
      const r = await this.post('/pair', JSON.stringify({n: S.hex(n), box: to64(S.seal(key, 1, 0, S.words(JSON.stringify({name}))))}));
      if (!r.ok) return false;
      const me = JSON.parse(text(S.open(key, 0, 0, from64((await r.json()).box))));
      if (!/^[0-9a-f]{64}$/.test(me.key)) return false;
      this.store.setItem('athena', JSON.stringify(me)); this.now = null;
      return true;
    }

    forget() { this.store.removeItem('athena'); this.now = null; }

    /** A new key for this visit. */
    async open() {
      const me = this.me, mine = S.fresh(16);
      if (!me) throw new Forgotten();
      const r = await this.post('/hello', JSON.stringify({id: me.id, n: S.hex(mine)}));
      if (r.status === 403) throw new Forgotten();
      if (!r.ok) throw new Away();
      const a = await r.json();
      return {id: S.bytes(a.s), key: S.hmac(S.bytes(me.key), S.words('athena page'), mine, S.bytes(a.n)), n: 0};
    }

    /** m: an object, or bytes. The laptop may have slept or started again, so a second try begins with a new key. */
    async ask(m, patience) {
      for (let again = 0; ; again++) {
        if (!this.now) { this.opening = this.opening || this.open().finally(() => { this.opening = null; }); this.now = await this.opening; }
        const s = this.now, n = s.n++, count = new Uint8Array(8), bytes = m instanceof Uint8Array;
        new DataView(count.buffer).setUint32(4, n);
        const r = await this.post('/talk', S.join(s.id, count, S.seal(s.key, 1, n, S.join(new Uint8Array([bytes ? DATA : JSON_]), bytes ? m : S.words(JSON.stringify(m))))), patience);
        if (r.status === 401 && again < 1) { if (this.now === s) this.now = null; continue; }
        if (!r.ok) throw new Away();
        const a = S.open(s.key, 0, n, new Uint8Array(await r.arrayBuffer()));
        return a[0] === DATA ? a.subarray(1) : JSON.parse(text(a.subarray(1)));
      }
    }

    next(have) { return this.ask({t: 'next', have}, 40000); }

    /** A whole file from the laptop, as a list of pieces. */
    async bring(item, tell) {
      const parts = [];
      for (let n = 0, size = 0; size < item.size; n++) {
        const b = await this.ask({t: 'piece', id: item.id, n}, 30000);
        if (!(b instanceof Uint8Array)) throw new Error(b.why);
        if (!b.length) throw new Error('The file changed on the way. Throw it again.');
        parts.push(b); size += b.length; tell(Math.min(1, size / item.size));
      }
      return parts;
    }

    /** file: like a browser's File. Returns the laptop's answer. */
    async send(file, more, many, tell) {
      const a = await this.ask({t: 'begin', name: file.name, size: file.size});
      if (!a.ok) return a;
      for (let n = 0, at = 0; at < file.size; n++, at += PIECE) {
        const place = new Uint8Array(4), b = new Uint8Array(await file.slice(at, at + PIECE).arrayBuffer());
        new DataView(place.buffer).setUint32(0, n);
        const said = await this.ask(S.join(S.words(a.up), place, b), 30000);
        if (!said.ok) return said;
        tell(Math.min(1, (at + b.length) / file.size));
      }
      return this.ask({t: 'end', up: a.up, more, many}, 30000);
    }
  }
  all.Athena = {Line, Away, Forgotten};
})(globalThis);
