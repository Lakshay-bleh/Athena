/* Seals what goes between this page and the laptop. A browser gives its own ciphers only to pages with https, which a home network doesn't have,
   so these are written out here: SHA-256 and HMAC (FIPS 180-4, RFC 2104), ChaCha20 and Poly1305 (RFC 8439). test_iphone.py holds them against another library. */
(function (all) {
  'use strict';

  const K = new Uint32Array(64), H = new Uint32Array(8);
  for (let n = 2, i = 0; i < 64; n++) {
    let prime = true;
    for (let d = 2; d * d <= n; d++) if (n % d === 0) { prime = false; break; }
    if (!prime) continue;
    if (i < 8) H[i] = (Math.sqrt(n) % 1) * 2 ** 32;
    K[i++] = (Math.cbrt(n) % 1) * 2 ** 32;
  }

  function sha256(m) {
    const h = H.slice(), w = new Uint32Array(64), whole = new Uint8Array((m.length + 9 + 63) >> 6 << 6), v = new DataView(whole.buffer);
    whole.set(m); whole[m.length] = 0x80;
    v.setUint32(whole.length - 8, Math.floor(m.length / 2 ** 29)); v.setUint32(whole.length - 4, m.length << 3);
    for (let at = 0; at < whole.length; at += 64) {
      for (let i = 0; i < 16; i++) w[i] = v.getUint32(at + 4 * i);
      for (let i = 16; i < 64; i++) {
        const a = w[i - 15], b = w[i - 2];
        w[i] = w[i - 16] + w[i - 7] + ((a >>> 7 | a << 25) ^ (a >>> 18 | a << 14) ^ a >>> 3) + ((b >>> 17 | b << 15) ^ (b >>> 19 | b << 13) ^ b >>> 10);
      }
      let [a, b, c, d, e, f, g, k] = h;
      for (let i = 0; i < 64; i++) {
        const x = (k + ((e >>> 6 | e << 26) ^ (e >>> 11 | e << 21) ^ (e >>> 25 | e << 7)) + (e & f ^ ~e & g) + K[i] + w[i]) | 0;
        const y = (((a >>> 2 | a << 30) ^ (a >>> 13 | a << 19) ^ (a >>> 22 | a << 10)) + (a & b ^ a & c ^ b & c)) | 0;
        k = g; g = f; f = e; e = (d + x) | 0; d = c; c = b; b = a; a = (x + y) | 0;
      }
      [a, b, c, d, e, f, g, k].forEach((x, i) => { h[i] += x; });
    }
    const out = new Uint8Array(32), o = new DataView(out.buffer);
    h.forEach((x, i) => o.setUint32(4 * i, x));
    return out;
  }

  function join(...parts) {
    const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
    let at = 0;
    for (const p of parts) { out.set(p, at); at += p.length; }
    return out;
  }

  function hmac(key, ...parts) {
    const k = new Uint8Array(64);
    k.set(key.length > 64 ? sha256(key) : key);
    return sha256(join(k.map(x => x ^ 0x5c), sha256(join(k.map(x => x ^ 0x36), ...parts))));
  }

  /** The numbers of one block, 64 bytes further with each. */
  function start(key, nonce, count) {
    const s = new Uint32Array(16), k = new DataView(key.buffer, key.byteOffset, 32), n = new DataView(nonce.buffer, nonce.byteOffset, 12);
    s.set([0x61707865, 0x3320646e, 0x79622d32, 0x6b206574]);
    for (let i = 0; i < 8; i++) s[4 + i] = k.getUint32(4 * i, true);
    s[12] = count;
    for (let i = 0; i < 3; i++) s[13 + i] = n.getUint32(4 * i, true);
    return s;
  }

  function block(s, x) {
    x.set(s);
    const turn = (a, b, c, d) => {
      let t;
      x[a] += x[b]; t = x[d] ^ x[a]; x[d] = t << 16 | t >>> 16;
      x[c] += x[d]; t = x[b] ^ x[c]; x[b] = t << 12 | t >>> 20;
      x[a] += x[b]; t = x[d] ^ x[a]; x[d] = t << 8 | t >>> 24;
      x[c] += x[d]; t = x[b] ^ x[c]; x[b] = t << 7 | t >>> 25;
    };
    for (let i = 0; i < 10; i++) {
      turn(0, 4, 8, 12); turn(1, 5, 9, 13); turn(2, 6, 10, 14); turn(3, 7, 11, 15);
      turn(0, 5, 10, 15); turn(1, 6, 11, 12); turn(2, 7, 8, 13); turn(3, 4, 9, 14);
    }
    for (let i = 0; i < 16; i++) x[i] += s[i];
  }

  function chacha(key, nonce, data, count) {
    const s = start(key, nonce, count), x = new Uint32Array(16), b = new Uint8Array(64), v = new DataView(b.buffer), out = new Uint8Array(data.length);
    for (let at = 0; at < data.length; at += 64) {
      block(s, x); s[12]++;
      for (let i = 0; i < 16; i++) v.setUint32(4 * i, x[i], true);
      const n = Math.min(64, data.length - at);
      for (let i = 0; i < n; i++) out[at + i] = data[at + i] ^ b[i];
    }
    return out;
  }

  /** parts: read one after the other, each filled up with zeros to 16 bytes. The numbers are kept in ten pieces of 13 bits, so nothing is ever rounded. */
  function poly(key, parts) {
    const word = (b, i) => (b[i] | b[i + 1] << 8), t = i => word(key, 2 * i), r = new Uint16Array(10), h = new Uint32Array(10), pad = new Uint16Array(8);
    const split = (t, r) => {
      r[0] = t(0) & 0x1fff; r[1] = (t(0) >>> 13 | t(1) << 3) & 0x1fff; r[2] = (t(1) >>> 10 | t(2) << 6) & 0x1fff; r[3] = (t(2) >>> 7 | t(3) << 9) & 0x1fff; r[4] = (t(3) >>> 4 | t(4) << 12) & 0x1fff;
      r[5] = t(4) >>> 1 & 0x1fff; r[6] = (t(4) >>> 14 | t(5) << 2) & 0x1fff; r[7] = (t(5) >>> 11 | t(6) << 5) & 0x1fff; r[8] = (t(6) >>> 8 | t(7) << 8) & 0x1fff; r[9] = t(7) >>> 5 & 0x1fff;
    };
    const clamp = [0xffff, 0x0fff, 0xfffc, 0x0fff, 0xfffc, 0x0fff, 0xfffc, 0x0fff];
    split(i => t(i) & clamp[i], r);
    for (let i = 0; i < 8; i++) pad[i] = t(8 + i);
    const m = new Uint16Array(10), d = new Array(10);
    const eat = (b, at) => {
      split(i => word(b, at + 2 * i), m);
      m[9] |= 1 << 11;
      for (let i = 0; i < 10; i++) h[i] += m[i];
      for (let i = 0; i < 10; i++) {
        let sum = 0;
        for (let j = 0; j < 10; j++) sum += h[j] * (j <= i ? r[i - j] : 5 * r[10 + i - j]);
        d[i] = sum;
      }
      let c = 0;
      for (let i = 0; i < 10; i++) { const x = d[i] + c; h[i] = x % 8192; c = Math.floor(x / 8192); }
      let x = h[0] + c * 5; h[0] = x & 0x1fff; h[1] += Math.floor(x / 8192);
    };
    for (const p of parts) {
      const whole = p.length & ~15;
      for (let at = 0; at < whole; at += 16) eat(p, at);
      if (whole < p.length) { const last = new Uint8Array(16); last.set(p.subarray(whole)); eat(last, 0); }
    }
    let c = 0;
    for (let turn = 0; turn < 2; turn++) { for (let i = 0; i < 10; i++) { h[i] += c; c = h[i] >>> 13; h[i] &= 0x1fff; } c *= 5; }
    h[0] += c;
    const g = new Uint32Array(10);
    c = 5;
    for (let i = 0; i < 10; i++) { const x = h[i] + c; g[i] = x & 0x1fff; c = x >>> 13; }
    if (c) h.set(g);   // it was at least 2^130 - 5
    const f = [h[0] | h[1] << 13, h[1] >>> 3 | h[2] << 10, h[2] >>> 6 | h[3] << 7, h[3] >>> 9 | h[4] << 4, h[4] >>> 12 | h[5] << 1 | h[6] << 14, h[6] >>> 2 | h[7] << 11, h[7] >>> 5 | h[8] << 8, h[8] >>> 8 | h[9] << 5];
    const out = new Uint8Array(16);
    c = 0;
    for (let i = 0; i < 8; i++) { const x = (f[i] & 0xffff) + pad[i] + c; out[2 * i] = x; out[2 * i + 1] = x >>> 8; c = x >>> 16; }
    return out;
  }

  function mark(key, nonce, sealed) {
    const lengths = new Uint8Array(16);
    new DataView(lengths.buffer).setUint32(8, sealed.length, true);
    return poly(chacha(key, nonce, new Uint8Array(32), 0), [sealed, lengths]);
  }

  /** side: 1 for this page, 0 for the laptop. n: the number of the message, never used twice with one key. */
  function nonce(side, n) {
    const b = new Uint8Array(12), v = new DataView(b.buffer);
    v.setUint32(0, side); v.setUint32(4, Math.floor(n / 2 ** 32)); v.setUint32(8, n >>> 0);
    return b;
  }
  function seal(key, side, n, data) { const x = nonce(side, n), c = chacha(key, x, data, 1); return join(c, mark(key, x, c)); }
  function open(key, side, n, data) {
    const x = nonce(side, n), c = data.subarray(0, data.length - 16), said = data.subarray(data.length - 16);
    let off = data.length < 16 ? 1 : 0;
    if (!off) mark(key, x, c).forEach((b, i) => { off |= b ^ said[i]; });
    if (off) throw new Error('not from the laptop');
    return chacha(key, x, c, 1);
  }

  const words = s => new TextEncoder().encode(s), hex = b => Array.from(b, x => x.toString(16).padStart(2, '0')).join('');
  const bytes = s => Uint8Array.from(s.match(/../g) || [], x => parseInt(x, 16));
  const fresh = n => all.crypto.getRandomValues(new Uint8Array(n));
  all.Seal = {sha256, hmac, seal, open, join, words, hex, bytes, fresh};
})(globalThis);
