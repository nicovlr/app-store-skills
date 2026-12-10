/* App Store Wrapped, in motion.
   One timeline, drawn frame by frame on a canvas: the page plays it, and the same frames become the PNGs
   and the MP4 (WebCodecs H.264, written into an MP4 file below). No library, no network, no web font.

   The look: flat colour fields taken from the app's own icon, giant type in Apple's own SF Pro (compressed for
   words, expanded for numbers), one idea per scene, die-cut stickers with an ink shadow, shapes that move first
   and type that lands on the beat. Every scene is a tease, a reveal on a downbeat, then a hold that reads paused.
   The story: the icon dealt onto a hand of cards, the year's takeoff (or its best month), its biggest day, the
   app that sends the users, the world, the rating, day one, the search rank, the app's personality, and the
   year as a home screen to share. Python (motion.py) decides which scenes play; each lasts whole bars of 2 s.

   Every frame is a pure function of (scene, time). Anything that looks random comes from a generator seeded by
   a hash of the film's data, so the same data always gives the same frames, live or exported. The page plays the
   film as a story to tap through, with music made here; the PNG and the MP4 (with the same music) come from the
   same timeline. */
(function () {
  'use strict';

  var D = JSON.parse(document.getElementById('wrapped-data').textContent);
  var W = D.width, H = D.height, FPS = 30, STORY = D.film === 'story';
  var WD = D.words || {};
  var ctx = null;                   // the context being drawn: the page's, the encoder's or a still's

  // ------------------------------------------------------------------ seeded randomness
  function fnv(s) { var h = 2166136261; for (var i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return h >>> 0; }
  var SEED = fnv(JSON.stringify(D, function (k, v) { return k === 'icon' || k === 'shots' ? undefined : v; }));
  function rngOf(salt) {
    var a = (SEED ^ fnv(String(salt))) >>> 0;
    return function () {
      a = (a + 0x6d2b79f5) | 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  // ------------------------------------------------------------------ easing and motion, all closed-form
  function clamp(x, a, b) { a = a == null ? 0 : a; b = b == null ? 1 : b; return x < a ? a : x > b ? b : x; }
  function lerp(a, b, k) { return a + (b - a) * k; }
  function seg(t, a, d) { return clamp((t - a) / d); }
  function eOut3(x) { return 1 - Math.pow(1 - x, 3); }
  function eOut4(x) { return 1 - Math.pow(1 - x, 4); }
  function eIn2(x) { return x * x; }
  function spring(t, f, z) {
    f = f || 2.2; z = z || 0.42;
    if (t <= 0) return 0;
    var w = 2 * Math.PI * f, wd = w * Math.sqrt(1 - z * z);
    return 1 - Math.exp(-z * w * t) * (Math.cos(wd * t) + (z * w / wd) * Math.sin(wd * t));
  }
  function slam(t, from, f, z) { return t <= 0 ? 0 : lerp(from == null ? 1.6 : from, 1, spring(t, f || 2.6, z || 0.45)); }
  function shakeOf(t, hits) {
    var dx = 0, dy = 0;
    hits.forEach(function (h) {
      var u = t - h[0];
      if (u < 0 || u > 0.7) return;
      var e = Math.exp(-u * 8) * h[1];
      dx += e * Math.sin(u * 71); dy += e * Math.cos(u * 59);
    });
    return [dx, dy];
  }
  function rad(d) { return d * Math.PI / 180; }

  // ------------------------------------------------------------------ colour: OKLab / OKLCH
  function toLin(c) { return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4); }
  function toGam(c) { return c <= 0.0031308 ? 12.92 * c : 1.055 * Math.pow(c, 1 / 2.4) - 0.055; }
  function rgb2lab(c) {
    var r = toLin(c[0] / 255), g = toLin(c[1] / 255), b = toLin(c[2] / 255);
    var l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
    var m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
    var s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
    return [0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s];
  }
  function lab2lin(c) {
    var l = Math.pow(c[0] + 0.3963377774 * c[1] + 0.2158037573 * c[2], 3);
    var m = Math.pow(c[0] - 0.1055613458 * c[1] - 0.0638541728 * c[2], 3);
    var s = Math.pow(c[0] - 0.0894841775 * c[1] - 1.291485548 * c[2], 3);
    return [4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
            -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s];
  }
  function hexOf(c) { return '#' + c.map(function (v) { return Math.round(clamp(v, 0, 255)).toString(16).padStart(2, '0'); }).join('').toUpperCase(); }
  function rgbOf(h) { return [1, 3, 5].map(function (i) { return parseInt(h.slice(i, i + 2), 16); }); }
  function lch(L, C, h) {                          // the most chromatic colour of that lightness and hue on screen
    var hr = rad(h);
    for (var c = C; c >= 0; c -= 0.004) {
      var lin = lab2lin([L, c * Math.cos(hr), c * Math.sin(hr)]);
      if (lin.every(function (v) { return v >= -0.0005 && v <= 1.0005; })) return hexOf(lin.map(function (v) { return toGam(clamp(v)) * 255; }));
    }
    return hexOf(lab2lin([L, 0, 0]).map(function (v) { return toGam(clamp(v)) * 255; }));
  }
  function lchOf(hx) { var c = rgb2lab(rgbOf(hx)); return [c[0], Math.hypot(c[1], c[2]), (Math.atan2(c[2], c[1]) * 180 / Math.PI + 360) % 360]; }
  function lum(hx) { var c = rgbOf(hx).map(function (v) { return toLin(v / 255); }); return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]; }
  function contrast(a, b) { var x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); }
  function hueDist(a, b) { var d = Math.abs(a - b) % 360; return d > 180 ? 360 - d : d; }
  function alpha(hx, a) { var c = rgbOf(hx); return 'rgba(' + c[0] + ',' + c[1] + ',' + c[2] + ',' + a + ')'; }

  // Borrow the energy, not the identity: no colour of the palette, and no mix of two of them, may sit on the hue
  // of the two services whose year recaps inspired this one (a green and a purple). Those are rotated out.
  var BRANDS = [lchOf('#1DB954'), lchOf('#9146FF')];
  function nearBrand(h, C) { return C > 0.08 && BRANDS.some(function (b) { return hueDist(h, b[2]) < 24; }); }
  function awayFromBrand(h) {
    for (var i = 0; i < BRANDS.length; i++) {
      var b = BRANDS[i];
      if (hueDist(h, b[2]) < 24) { var s = ((h - b[2] + 540) % 360) - 180 >= 0 ? 1 : -1; return (b[2] + s * 26 + 360) % 360; }
    }
    return h;
  }
  function guard(hx) { var c = lchOf(hx); return nearBrand(c[2], c[1]) ? lch(c[0], c[1], awayFromBrand(c[2])) : hx; }
  function mix(a, b, k) { var p = rgbOf(a), q = rgbOf(b); return guard(hexOf(p.map(function (v, i) { return v + (q[i] - v) * k; }))); }
  function vividL(h) { return h >= 70 && h < 120 ? 0.9 : h >= 180 && h < 215 ? 0.82 : h >= 225 && h < 300 ? 0.52 : h >= 300 || h < 20 ? 0.63 : 0.72; }

  // The palette: A leads (the icon's strongest colour), B a second hue, C a deep accent field, Y an acid
  // highlight, ink and paper. Read from a 64 px copy of the icon, in a fixed order: the same icon, the same film.
  var P = null;
  function clustersOf(img) {
    if (!img) return [];
    var n = 64, c = document.createElement('canvas'), d;
    c.width = c.height = n;
    try {
      var x = c.getContext('2d', {willReadFrequently: true});
      x.drawImage(img, 0, 0, n, n);
      d = x.getImageData(0, 0, n, n).data;
    } catch (e) { return []; }
    var buckets = {}, keys = [];
    for (var i = 0; i < d.length; i += 4) {
      if (d[i + 3] < 200) continue;
      var k = ((d[i] >> 3) << 10) | ((d[i + 1] >> 3) << 5) | (d[i + 2] >> 3);
      if (!buckets[k]) { buckets[k] = {r: 0, g: 0, b: 0, n: 0}; keys.push(k); }
      var bk = buckets[k]; bk.r += d[i]; bk.g += d[i + 1]; bk.b += d[i + 2]; bk.n++;
    }
    keys.sort(function (p, q) { return buckets[q].n - buckets[p].n || p - q; });
    var cl = [];
    keys.forEach(function (k2) {
      var b = buckets[k2], rgb = [b.r / b.n, b.g / b.n, b.b / b.n], lab = rgb2lab(rgb);
      var near = null;
      for (var j = 0; j < cl.length; j++) {
        if (Math.hypot(cl[j].lab[0] - lab[0], cl[j].lab[1] - lab[1], cl[j].lab[2] - lab[2]) < 0.07) { near = cl[j]; break; }
      }
      if (near) near.w += b.n; else cl.push({rgb: rgb, lab: lab, w: b.n});
    });
    return cl.filter(function (c2) { return c2.w / (n * n) > 0.008; }).map(function (c2) {
      return {L: c2.lab[0], C: Math.hypot(c2.lab[1], c2.lab[2]), h: (Math.atan2(c2.lab[2], c2.lab[1]) * 180 / Math.PI + 360) % 360,
              hex: hexOf(c2.rgb), w: c2.w};
    });
  }
  function makePalette(img) {
    var all = clustersOf(img);
    var darkest = all.slice().sort(function (p, q) { return p.L - q.L; })[0];
    var chroma = all.filter(function (c2) { return c2.C > 0.05; }).map(function (c2) {
      return {L: c2.L, C: c2.C, h: c2.h, score: c2.w * c2.C * (nearBrand(c2.h, c2.C) ? 0.4 : 1)};
    }).sort(function (p, q) { return q.score - p.score; });
    var acc = lchOf(/^#[0-9a-fA-F]{6}$/.test(D.accent || '') ? D.accent.toUpperCase() : '#FF4B1F');
    var accent = {L: acc[0], C: acc[1], h: acc[2]};
    if (D.accent_set) chroma = [accent].concat(chroma.filter(function (c2) { return hueDist(c2.h, accent.h) >= 40; }));
    else if (!chroma.length) chroma = [accent];
    var pick = [];
    chroma.forEach(function (c2) { if (pick.every(function (p) { return hueDist(p.h, c2.h) > 40; })) pick.push(c2); });
    function boost(c2, fallbackH) {
      if (!c2) return lch(0.66, 0.2, fallbackH);
      var moved = awayFromBrand(c2.h);
      return lch(moved !== c2.h ? 0.82 : clamp(c2.L, 0.56, 0.9), Math.max(c2.C, 0.19), moved);
    }
    var A = boost(pick[0], 25), hA = lchOf(A)[2];
    var B = boost(pick[1], (hA + 150) % 360), hB = lchOf(B)[2];
    function far(cands, used) {
      return cands.filter(function (h) { return !nearBrand(h, 1); }).map(function (h) {
        return {h: h, d: Math.min.apply(null, used.map(function (u) { return hueDist(h, u); }))};
      }).sort(function (p, q) { return q.d - p.d; })[0].h;
    }
    var hC = far([25, 60, 262, 330], [hA, hB]);
    var Cc = lch(vividL(hC), 0.24, hC);
    var hY = far([95, 200], [hA, hB, hC]);
    var Y = lch(hY === 95 ? 0.91 : 0.85, 0.19, hY);
    var ink = darkest && darkest.L < 0.3 ? guard(darkest.hex) : lch(0.22, 0.07, darkest ? darkest.h : hA);
    P = {A: A, B: B, C: Cc, Y: Y, ink: ink, paper: lch(0.965, 0.016, hA)};
    return P;
  }
  function on(bg) { return contrast(bg, P.ink) >= contrast(bg, P.paper) ? P.ink : P.paper; }

  // ------------------------------------------------------------------ type: SF Pro at three widths
  // The system font ships with macOS (and iOS): compressed for words, expanded for numbers. Nothing is downloaded;
  // elsewhere the width falls back to normal and every line still fits, because sizes are measured.
  var FAMILY = 'system-ui, -apple-system, "SF Pro Display", "Helvetica Neue", Helvetica, Arial, sans-serif';
  var STRETCH = {c: 'ultra-condensed', n: 'normal', x: 'ultra-expanded', sc: 'condensed', sx: 'expanded'};
  var TRACK = {c: -0.01, n: -0.03, x: -0.035, sc: -0.02, sx: -0.03};
  function setFont(size, w, weight, track) {
    ctx.font = (weight || 900) + ' ' + size + 'px ' + FAMILY;
    if ('fontStretch' in ctx) ctx.fontStretch = STRETCH[w] || 'normal';
    if ('letterSpacing' in ctx) ctx.letterSpacing = ((track || 0) * size).toFixed(2) + 'px';
  }
  var capCache = {};
  function cap(w, weight) {
    var k = (w || 'n') + (weight || 900);
    if (capCache[k]) return capCache[k];
    setFont(200, w, weight, 0);
    var m = ctx.measureText('H');
    return (capCache[k] = (m.actualBoundingBoxAscent || 143) / 200);
  }
  function trk(w, track) { return track == null ? TRACK[w || 'n'] : track; }
  function widthOf(s, size, w, weight, track) {
    track = trk(w, track);
    setFont(size, w, weight, track);
    return ctx.measureText(s).width - track * size;
  }
  function fitSize(s, w, maxW, maxCap, weight, track) {
    return Math.min(maxW / Math.max(1, widthOf(s, 100, w, weight, track)) * 100, maxCap / cap(w, weight));
  }
  function text(s, x, y, o) {
    o = o || {};
    var w = o.w || 'n', size = o.size, weight = o.weight || 900, track = trk(w, o.track);
    setFont(size, w, weight, track);
    var wid = ctx.measureText(s).width - track * size;
    var x0 = o.align === 'center' ? x - wid / 2 : o.align === 'right' ? x - wid : x;
    ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic'; ctx.fillStyle = o.color || P.ink;
    ctx.fillText(s, x0, y);
    return wid;
  }
  function koText(s, x, y, o, regions, outside) {   // the same words change colour where a shape passes under them
    text(s, x, y, Object.assign({}, o, {color: outside}));
    regions.forEach(function (r) {
      ctx.save(); ctx.beginPath();
      if (r.path) ctx.clip(r.path); else { ctx.rect(r.x, r.y, r.w, r.h); ctx.clip(); }
      text(s, x, y, Object.assign({}, o, {color: r.color}));
      ctx.restore();
    });
  }
  function wrap(s, maxW, size, w, weight) {
    var words = [], lines = [], cur = '';
    String(s).split(' ').forEach(function (wd) {      // a word wider than the line breaks between its letters
      if (widthOf(wd, size, w, weight || 800) <= maxW) { words.push(wd); return; }
      var part = '';
      graphemes(wd).forEach(function (g) {
        if (part && widthOf(part + g, size, w, weight || 800) > maxW) { words.push(part); part = g; } else part += g;
      });
      if (part) words.push(part);
    });
    words.forEach(function (wd) {
      var t = cur ? cur + ' ' + wd : wd;
      if (widthOf(t, size, w, weight || 800) > maxW && cur) { lines.push(cur); cur = wd; } else cur = t;
    });
    if (cur) lines.push(cur);
    return lines;
  }
  function wrapEven(s, maxW, size, w, weight) {      // as many lines as wrap(), as even as possible
    var n = wrap(s, maxW, size, w, weight).length, best = wrap(s, maxW, size, w, weight);
    for (var m = maxW - 10; m > maxW * 0.4; m -= 10) { var l = wrap(s, m, size, w, weight); if (l.length > n) break; best = l; }
    return best;
  }
  // a label under a tile: one line at `base` if it fits, else the largest size down to `floor` that fits on one
  // line, else two lines as even as can be; {lines, size}
  function labelLines(s, maxW, base, floor) {
    var size;
    for (size = base; size >= floor; size--) if (widthOf(s, size, 'n', 700, 0) <= maxW) return {lines: [s], size: size};
    for (size = base; size >= floor * 0.85; size--) {
      var two = wrapEven(s, maxW, size, 'n', 700);
      if (two.length <= 2 && two.every(function (l) { return widthOf(l, size, 'n', 700, 0) <= maxW; })) return {lines: two, size: size};
    }
    var last = wrapEven(s, maxW, floor * 0.85, 'n', 700).slice(0, 2);
    return {lines: last, size: Math.min.apply(null, [floor * 0.85].concat(last.map(function (l) { return fitSize(l, 'n', maxW, 999, 700, 0); })))};
  }
  function halves(s) {                               // a short sentence on two lines, as even as can be
    var words = String(s).split(' ');
    if (words.length < 2) return [s];
    var best = null;
    for (var i = 1; i < words.length; i++) {
      var a = words.slice(0, i).join(' '), b = words.slice(i).join(' '), d = Math.abs(a.length - b.length);
      if (!best || d < best[0]) best = [d, [a, b]];
    }
    return best[1];
  }
  function lines(s) { return String(s || '').split('|'); }

  // ------------------------------------------------------------------ shapes: squircles, stickers, stars, bubbles
  function squircle(x, y, w, h, r) {
    var p = new Path2D();
    r = r == null ? Math.min(w, h) * 0.225 : r;
    if (p.roundRect) p.roundRect(x, y, w, h, r);
    else { p.moveTo(x + r, y); p.arcTo(x + w, y, x + w, y + h, r); p.arcTo(x + w, y + h, x, y + h, r); p.arcTo(x, y + h, x, y, r); p.arcTo(x, y, x + w, y, r); p.closePath(); }
    return p;
  }
  function starPath(cx, cy, r1, r2, n, rot) {
    n = n || 5; rot = rot == null ? -90 : rot;
    var p = new Path2D();
    for (var i = 0; i < n * 2; i++) {
      var a = rad(rot + i * 180 / n), r = i % 2 ? r2 : r1;
      if (i) p.lineTo(cx + r * Math.cos(a), cy + r * Math.sin(a)); else p.moveTo(cx + r * Math.cos(a), cy + r * Math.sin(a));
    }
    p.closePath();
    return p;
  }
  function circle(cx, cy, r) { var p = new Path2D(); p.arc(cx, cy, r, 0, Math.PI * 2); return p; }
  function bubblePath(x, y, w, h, r, tail) {
    var p = squircle(x, y, w, h, r);
    p.moveTo(x + tail[0], y + h - 2); p.lineTo(x + tail[1], y + h + tail[2]); p.lineTo(x + tail[0] + tail[3], y + h - 2); p.closePath();
    return p;
  }
  function sticker(path, fill, o) {                  // a die-cut sticker: a paper edge and a hard ink shadow
    o = o || {};
    var line = o.line == null ? 12 : o.line, shadow = o.shadow === undefined ? P.ink : o.shadow;
    ctx.save(); ctx.lineJoin = 'round';
    if (shadow) {
      ctx.save(); ctx.translate(o.dx == null ? 10 : o.dx, o.dy == null ? 13 : o.dy);
      ctx.fillStyle = shadow; ctx.strokeStyle = shadow; ctx.lineWidth = line * 2;
      if (line) ctx.stroke(path);
      ctx.fill(path); ctx.restore();
    }
    if (line) { ctx.strokeStyle = o.edge || P.paper; ctx.lineWidth = line * 2; ctx.stroke(path); }
    ctx.fillStyle = fill; ctx.fill(path); ctx.restore();
  }
  function tf(x, y, rot, s, fn, sy) {
    ctx.save(); ctx.translate(x, y);
    if (rot) ctx.rotate(rad(rot));
    sy = sy == null ? s : sy;
    if (s !== 1 || sy !== 1) ctx.scale(s, sy);
    fn(); ctx.restore();
  }
  function pill(s, cx, cy, o) {
    o = o || {};
    var size = o.size || 38, w = o.w || 'n', weight = o.weight || 800, track = o.track == null ? 0.06 : o.track;
    var tw = widthOf(s, size, w, weight, track), padX = size * 0.75, ph = size * 1.75, pw = tw + padX * 2;
    var x0 = o.align === 'left' ? cx + pw / 2 : o.align === 'right' ? cx - pw / 2 : cx;
    tf(x0, cy, o.rot || 0, o.sc == null ? 1 : o.sc, function () {
      sticker(squircle(-pw / 2, -ph / 2, pw, ph, ph / 2), o.fill || P.ink, {line: o.line || 0, shadow: o.shadow || null, dx: 6, dy: 8});
      text(s, -tw / 2, size * 0.36, {size: size, w: w, weight: weight, track: track, color: o.color || P.paper});
    });
    return pw;
  }
  function fill(c) { ctx.fillStyle = c; ctx.fillRect(-60, -60, W + 120, H + 120); }

  // ------------------------------------------------------------------ the icon and the screenshots
  var ICON = null, SHOTS = [];
  // the letters of a name as the eye sees them: an emoji, a flag or an accented letter is one, never half of one
  function graphemes(s) {
    s = String(s || '');
    if (typeof Intl !== 'undefined' && Intl.Segmenter) {
      return Array.from(new Intl.Segmenter(D.lang, {granularity: 'grapheme'}).segment(s), function (x) { return x.segment; });
    }
    return Array.from(s);
  }
  // scripts whose letters join, or that run right to left: drawn as whole words, never one letter at a time
  var JOINED = /[\u0590-\u08FF\u0900-\u0DFF\u0E00-\u0EFF\u0F00-\u109F\u1780-\u18AF\uFB1D-\uFDFF\uFE70-\uFEFC]/;
  // a letter or a digit, in any script (built at run time: a browser without \p{} keeps the page)
  var LETTER = (function () { try { return new RegExp('[\\p{L}\\p{N}]', 'u'); } catch (e) { return /[0-9A-Za-z\u00C0-\u024F\u0370-\u052F\u3040-\u9FFF\uAC00-\uD7AF]/; } })();
  function initial() {
    var g = graphemes(String(D.intro.app || '').trim());
    var ch = g.filter(function (x) { return LETTER.test(x); })[0] || g[0] || 'A';
    return ch.toLocaleUpperCase(D.lang);
  }
  function drawIcon(cx, cy, size, rot, sc, o) {
    o = o || {};
    tf(cx, cy, rot || 0, sc == null ? 1 : sc, function () {
      var p = squircle(-size / 2, -size / 2, size, size);
      var shadow = o.shadow === undefined ? P.ink : o.shadow;
      if (shadow || o.line) sticker(p, P.ink, {line: o.line || 0, shadow: shadow, dx: o.dx == null ? 14 : o.dx, dy: o.dy == null ? 18 : o.dy});
      if (ICON) { ctx.save(); ctx.clip(p); ctx.drawImage(ICON, -size / 2, -size / 2, size, size); ctx.restore(); return; }
      ctx.fillStyle = P.A; ctx.fill(p);             // no icon yet: the app's initial on its first colour
      text(initial(), 0, size * 0.25, {size: size * 0.62, w: 'sc', color: on(P.A), align: 'center'});
    });
  }
  function photo(img, cx, cy, w, h, rot, sc, o) {    // a screenshot as a keylined sticker, cropped to fill
    if (!img) return;
    o = o || {};
    tf(cx, cy, rot || 0, sc == null ? 1 : sc, function () {
      var p = squircle(-w / 2, -h / 2, w, h, Math.min(w, h) * 0.09);
      sticker(p, P.ink, {line: o.line == null ? 12 : o.line, dx: 12, dy: 16});
      ctx.save(); ctx.clip(p);
      var k = Math.max(w / img.width, h / img.height), top = o.top ? h / 2 - img.height * k / 2 : 0;
      ctx.drawImage(img, -img.width * k / 2, -img.height * k / 2 + top, img.width * k, img.height * k);
      ctx.restore();
    });
  }

  // ------------------------------------------------------------------ words and numbers from the data
  var FACT = {};
  (D.facts || []).forEach(function (f) { FACT[f.key] = f; });
  function show(v, k) {                              // a value as drawn: '69%', '4.9', '#3', '14×', '17 min'
    if (!v) return '';
    if (v.text != null) return String(v.text);
    var n = v.num * (k == null ? 1 : k), d = v.decimals || 0;
    var s = d ? (Math.floor(n * 10 + 1e-6) / 10).toFixed(d) : String(Math.round(n));
    if (v.point === ',') s = s.replace('.', ',');
    if (v.group) s = s.replace(/\B(?=(\d{3})+(?!\d))/g, v.group);   // a count, only with --absolute: 12,345
    var suffix = v.suffix || '';
    if (suffix === '%' && D.lang === 'fr') suffix = '\u202f%';        // 69 %, as French writes it
    return (v.prefix || '') + s + suffix;
  }
  function bare(v, k) { return show({num: v.num, decimals: v.decimals, point: v.point, prefix: v.prefix}, k); }
  function unitOf(v) { return String((v && v.suffix) || '').replace(/^[\s  ]+/, ''); }
  function pct(share) { return Math.round(share * 100) + (D.lang === 'fr' ? ' %' : '%'); }
  var REGIONS = null;
  var SHORT = {en: {US: 'USA', GB: 'UK', AE: 'UAE'}, fr: {US: 'USA', GB: 'Royaume-Uni', AE: 'Émirats'}};
  function region(code, long) {
    if (!long && SHORT[D.lang] && SHORT[D.lang][code]) return SHORT[D.lang][code];
    try { REGIONS = REGIONS || new Intl.DisplayNames([D.lang], {type: 'region'}); return REGIONS.of(code) || code; } catch (e) { return code; }
  }
  function upper(s) { return String(s || '').toLocaleUpperCase(D.lang); }
  function cap1(s) { s = String(s || ''); return s.slice(0, 1).toLocaleUpperCase(D.lang) + s.slice(1); }

  // ------------------------------------------------------------------ the scenes
  // Each: dur (whole bars of 2 s), bars (the music of each bar), bg (its main colour), top(t) (the colour under
  // the folio), cues [[t, sound, arg]], draw(t), still (the time its PNG is taken).

  /* The open: the icon slammed onto a dealt hand of cards (its screenshots when fetch saved them). */
  function sceneOpen() {
    var name = D.intro.app || '', big = String(D.intro.big || '');
    var cues = [[0.05, 'whoosh'], [0.55, 'slap'], [0.62, 'thunk'], [1.05, 'pop'], [1.3, 'slap']];
    // one letter after the other, all of them down within the scene however long the name
    var letters = JOINED.test(name) ? [name] : graphemes(name), step = Math.min(0.05, 1.2 / Math.max(1, letters.length));
    letters.slice(0, 14).forEach(function (_, i) { cues.push([0.85 + i * step, 'type']); });
    return {
      bars: ['intro0', 'intro1'], bg: P.C, top: function () { return P.C; }, cues: cues, still: 2.7,
      draw: function (t) {
        fill(P.C);
        var sh = shakeOf(t, [[0.62, 14]]);
        ctx.save(); ctx.translate(sh[0], sh[1]);
        var g = mix(P.C, P.ink, 0.22), drift = (t * 18) % 200 * 0.2;   // the period, as texture
        var parts = /^\d{4}$/.test(big) ? [big.slice(0, 2), big.slice(2)] : [upper(big), upper(big)];
        text(parts[0], 540, 760 + drift, {size: fitSize(parts[0], 'c', 1100, 900), w: 'c', color: g, align: 'center'});
        text(parts[1], 540, 1700 + drift, {size: fitSize(parts[1], 'c', 1100, 900), w: 'c', color: g, align: 'center'});
        var hand = [{c: P.A}, {c: P.Y, img: SHOTS[0]}, {c: P.B}, {c: P.paper, img: SHOTS[2]}, {c: P.A, img: SHOTS[1]}, {c: P.Y}];
        var ang = [-33, -20, -7, 7, 20, 33];
        hand.forEach(function (cd, i) {
          var p = spring(t - 0.05 - i * 0.05, 1.9, 0.5);
          if (p <= 0) return;
          var a = lerp(0, ang[i], p) + Math.sin(t * 1.6 + i) * 2.2 * seg(t, 0.8, 0.6), R = lerp(0, 430, p);
          var cx = 540 + R * Math.sin(rad(a)), cy = 1260 - R * Math.cos(rad(a));
          if (cd.img) photo(cd.img, cx, cy, 380, 540, a, lerp(0.4, 1, p), {top: true});
          else tf(cx, cy, a, lerp(0.4, 1, p), function () { sticker(squircle(-190, -270, 380, 540, 40), cd.c, {line: 10, dx: 12, dy: 16}); });
        });
        var it = t - 0.5;
        if (it > 0) drawIcon(540, 820, 470, lerp(-14, -4, eOut3(seg(it, 0, 0.5))) + Math.sin(t * 2.1) * 1.2 * seg(t, 1.2, 0.5), slam(it, 2.4, 2.4, 0.42), {dx: 18, dy: 24});
        if (t > 1.3 && big) tf(845, 545, -12 + (t - 1.3) * 14, slam(t - 1.3, 2.2, 3, 0.45), function () {
          sticker(starPath(0, 0, 150, 118, 14), P.Y, {line: 10});
          text(big, 0, 26, {size: fitSize(big, 'x', 190, 54), w: 'x', color: on(P.Y), align: 'center'});
        });
        if (t > 1.05) pill(upper(WD.wrapped), 540, 1262, {size: 40, fill: P.paper, color: P.ink, sc: slam(t - 1.05, 1.5, 3, 0.5), rot: -2});
        var ns = fitSize(name, 'c', 980, 330);
        var drawn = letters.reduce(function (a, ch) { return a + widthOf(ch, ns, 'c') + TRACK.c * ns; }, -TRACK.c * ns);
        if (drawn > 980) ns *= 980 / drawn;               // letter by letter is wider than the word (no kerning)
        var x = 540 - Math.min(drawn, 980) / 2;
        letters.forEach(function (ch, i) {
          var lt = t - 0.85 - i * step, cw = widthOf(ch, ns, 'c') + TRACK.c * ns;
          if (lt > 0) text(ch, x, 1660 - (1 - spring(lt, 2.6, 0.45)) * 260, {size: ns, w: 'c', color: on(P.C)});
          x += cw;
        });
        if (t > 1.6) text(D.intro.dates || '', 540, 1770, {size: Math.min(42, fitSize(D.intro.dates || '', 'n', 960, 30, 800, 0)), weight: 800,
                                                         color: alpha(on(P.C), 0.85 * seg(t, 1.6, 0.3)), align: 'center', track: 0});
        ctx.restore();
      }
    };
  }

  /* The takeoff, or the best month: the screen is the year, each month a band as tall as its share. */
  function sceneBands(kind) {
    var f = kind === 'takeoff' ? FACT.takeoff : D.months;
    var months = f.months || f.items, bestIdx = 0;
    months.forEach(function (m, i) { if (m.best || (!months[bestIdx].best && m.share > months[bestIdx].share)) bestIdx = i; });
    var hs = months.map(function (m) { return Math.max(8, m.share * H); }), sum = hs.reduce(function (a, b) { return a + b; }, 0);
    var K = hs.map(function (h) { return h * H / sum; });
    var nPre = bestIdx;
    var growAt = months.map(function (m, i) {
      return i < bestIdx ? [0.4 + i * (1.35 / Math.max(1, nPre)), 0.16] : i === bestIdx ? [2.0, 0] : [2.7 + (i - bestIdx - 1) * 0.18, 0.3];
    });
    var after = months.map(function (m, i) { return i; }).filter(function (i) { return i > bestIdx; });
    var bigAfter = after.sort(function (p, q) { return months[q].share - months[p].share; })[0];
    function bandColour(i) {
      if (i === bestIdx) return P.A;
      if (i === bigAfter && months[i].share >= 0.05) return P.B;
      return i % 2 ? mix(P.ink, P.C, 0.42) : mix(P.ink, P.C, 0.26);
    }
    function bandsAt(t) {
      var y = H, out = [];
      months.forEach(function (m, i) {
        var g = growAt[i], p = i === bestIdx ? spring(t - g[0], 1.35, 0.42) : eOut3(seg(t, g[0], g[1]));
        var h = K[i] * p; y -= h;
        out.push({x: -60, y: y, w: W + 120, h: h, color: on(bandColour(i)), fill: bandColour(i)});
      });
      return out;
    }
    var act1 = kind === 'takeoff' ? halves(String(f.head || '').split(/\.\s/)[0].replace(/\.?$/, '.')) : lines(WD.month_q);
    var word = upper(months[bestIdx].name || f.month), big = show(f.value), sub = f.sub || f.text || '';
    var cues = growAt.map(function (g, i) { return i < bestIdx ? [g[0], 'tick', i] : null; }).filter(Boolean)
      .concat([[2.0, 'whoosh'], [2.35, 'thunk'], [2.55, 'slap']])
      .concat(growAt.map(function (g, i) { return i > bestIdx ? [g[0], 'pop'] : null; }).filter(Boolean));
    return {
      bars: ['quiet', 'drop', 'full'], bg: P.A, cues: cues, still: 4.4,
      top: function (t) { var b = bandsAt(t).filter(function (r) { return r.h > 0 && r.y <= 90 && r.y + r.h >= 90; })[0]; return b ? b.fill : P.ink; },
      draw: function (t) {
        fill(P.ink);
        var bands = bandsAt(t), sh = shakeOf(t, [[2.3, 22]]);
        ctx.save(); ctx.translate(sh[0], sh[1]);
        bands.forEach(function (b) { if (b.h > 0) { ctx.fillStyle = b.fill; ctx.fillRect(b.x, b.y, b.w, b.h + 1); } });
        var best = bands[bestIdx];
        var bandTop = H - K.slice(0, bestIdx + 1).reduce(function (a, b) { return a + b; }, 0);
        var mid = clamp(bandTop + K[bestIdx] / 2, 620, H - 560);   // room below for the line and the quiet months
        var slabTop = mid - 170 - 200 * cap('c') - 100, slabBot = mid + 400, field = best;
        // a best month too short to hold the hero bursts open into a slab of its own colour
        if (K[bestIdx] < slabBot - slabTop && t > 2.05) {
          var q = spring(t - 2.05, 1.7, 0.55);
          var y0 = best.y + (slabTop - best.y) * q, y1 = best.y + best.h + (slabBot - best.y - best.h) * q;
          ctx.fillStyle = P.ink; ctx.fillRect(-60, y0 - 14, W + 120, y1 - y0 + 28);
          ctx.fillStyle = P.A; ctx.fillRect(-60, y0, W + 120, y1 - y0);
          field = {x: -60, y: y0, w: W + 120, h: y1 - y0, color: on(P.A), fill: P.A};
        }
        if (field.h > 200) {                         // the month's name, repeated as texture in its own band
          ctx.save(); ctx.beginPath(); ctx.rect(-60, field.y, W + 120, field.h); ctx.clip();
          var ww = widthOf(word + '  ', 170, 'c');
          for (var r = 0; r < 9; r++) {
            var dir = r % 2 ? 1 : -1, off = ((t * 70 * dir) % ww + ww) % ww;
            for (var x = -ww * 2 + off; x < W + ww; x += ww) text(word, x, field.y + 150 + r * 200, {size: 170, w: 'c', color: mix(P.A, P.ink, 0.13)});
          }
          ctx.restore();
        }
        var regions = bands.filter(function (b) { return b.h > 0; });
        if (field !== best) regions.push(field);
        var out = eIn2(seg(t, 2.0, 0.4));
        if (out < 1) {                               // act one: the quiet, or the question
          var ls = Math.min.apply(null, act1.map(function (l) { return fitSize(l, 'c', 960, kind === 'takeoff' ? 230 : 170); }));
          act1.forEach(function (l, i) {
            var p = spring(t - 0.1 - i * 0.09, 2.2, 0.5);
            ctx.globalAlpha = clamp(p * 1.5);
            koText(l, 540, 560 + i * ls * cap('c') * 1.22 + (1 - p) * 160 - out * 1100, {size: ls, w: 'c', align: 'center'}, regions, P.paper);
            ctx.globalAlpha = 1;
          });
        }
        if (t > 2.15) {                              // act two: the month that exploded
          var ws = fitSize(word, 'c', 960, 200), wsc = slam(t - 2.3, 1.0, 2, 0.6);
          ctx.save(); ctx.beginPath(); ctx.rect(-60, 0, 80 + 1080 * eOut3(seg(t, 2.3, 0.35)), H); ctx.clip();
          koText(word, 540, mid - 170 * wsc, {size: ws, w: 'c', align: 'center'}, regions, P.paper);
          ctx.restore();
          var bs = fitSize(big, 'x', 960, 330);
          tf(540, mid + 220, (1 - spring(t - 2.15, 2.5, 0.45)) * -8, slam(t - 2.15, 1.9, 2.6, 0.42), function () {
            koText(big, 0, 0, {size: bs, w: 'x', align: 'center'}, regions.map(function (r) {
              return {x: r.x - 540, y: r.y - mid - 220, w: r.w, h: r.h, color: r.color};
            }), P.paper);
          });
          if (t > 2.7 && sub) {
            ctx.globalAlpha = seg(t, 2.7, 0.3);
            koText(sub, 540, mid + 330, {size: Math.min(50, fitSize(sub, 'n', 960, 36, 800, -0.01)), weight: 800, align: 'center', track: -0.01}, regions, P.paper);
            ctx.globalAlpha = 1;
          }
        }
        if (bigAfter !== undefined && t > 2.95) {    // the biggest month after it, labelled where there is room
          var b = bands[bigAfter], heroTop = mid - 170 - 200 * cap('c') - 20, heroBot = mid + 340;
          var lblTop = b.y + b.h - 70 - Math.min(160, b.h * 0.34) * cap('c');
          if (b.h > 160 && lblTop > 190 && (b.y + b.h - 70 < heroTop || lblTop > heroBot)) {
            var lbl = upper(months[bigAfter].name), ps = pct(months[bigAfter].share);
            var psz = Math.min(fitSize(ps, 'x', 360, b.h * 0.3), 120), pw = widthOf(ps, psz, 'x');
            ctx.globalAlpha = seg(t, 2.95, 0.25);
            text(lbl, 60, b.y + b.h - 70, {size: Math.min(fitSize(lbl, 'c', 960 - pw - 60, b.h * 0.34), 160), w: 'c', color: on(b.fill)});
            text(ps, 1020, b.y + b.h - 70, {size: psz, w: 'x', color: on(b.fill), align: 'right'});
            ctx.globalAlpha = 1;
          }
        }
        if (kind === 'takeoff' && nPre > 0 && t > 2.9 && f.before) {   // the quiet months together
          var hq = K.slice(0, bestIdx).reduce(function (a, b2) { return a + b2; }, 0);
          if (hq >= 44) {
            ctx.globalAlpha = seg(t, 2.9, 0.3);
            pill(upper(months[0].label + ' → ' + months[bestIdx - 1].label + WD.colon + show(f.before)), 60, H - hq / 2 - 4, {size: 28, fill: P.ink, color: P.paper, align: 'left'});
            ctx.globalAlpha = 1;
          }
        }
        ctx.restore();
      }
    };
  }

  /* The curve, when the period has no list of months: the downloads as a mountain, then its number on top (the
     best month, coloured in on the mountain, or the change). */
  function sceneCurve() {
    var g = D.growth, pts = g.points || [], b = g.best;
    var st = g.stat || (b ? {value: b.value, text: b.text, pill: b.label + WD.colon + b.name, x0: b.x0, x1: b.x1} : null);
    var act1 = halves(g.title || '');
    return {
      bars: ['quiet', 'drop', 'full'], bg: P.A, cues: [[0.3, 'whoosh'], [2.0, 'thunk'], [2.2, 'slap']], still: 4.4,
      top: function (t) { return t < 2 ? P.ink : P.A; },
      draw: function (t) {
        fill(t < 2 ? P.ink : P.A);
        var base = H - 120, top = 860, p = eOut3(seg(t, 0.2, 1.6)), hill = t < 2 ? P.A : P.ink;
        var path = new Path2D();
        path.moveTo(-60, H + 60); path.lineTo(-60, base);
        pts.forEach(function (q) { path.lineTo(q[0] * W, base - (base - top) * (q[1] / 100) * p); });
        path.lineTo(W + 60, base); path.lineTo(W + 60, H + 60); path.closePath();
        sticker(path, hill, {line: 0, shadow: t < 2 ? mix(P.A, P.ink, 0.5) : P.Y, dx: 0, dy: -18});
        if (st && st.x0 != null && t > 2.0) {         // the best month: its slice of the mountain
          var x0 = st.x0 * W, x1 = st.x1 * W, k = eOut3(seg(t, 2.0, 0.45));
          ctx.save(); ctx.clip(path); ctx.fillStyle = P.Y;
          ctx.fillRect((x0 + x1) / 2 - (x1 - x0) / 2 * k, 0, (x1 - x0) * k, H); ctx.restore();
        }
        if (t < 2.2) {
          var ls = Math.min.apply(null, act1.map(function (l) { return fitSize(l, 'c', 960, 170); }));
          act1.forEach(function (l, i) {
            var q2 = spring(t - 0.1 - i * 0.09, 2.2, 0.5);
            ctx.globalAlpha = clamp(q2 * 1.5) * (1 - seg(t, 1.9, 0.3));
            text(l, 540, 420 + i * ls * cap('c') * 1.22 + (1 - q2) * 160, {size: ls, w: 'c', color: P.paper, align: 'center'});
            ctx.globalAlpha = 1;
          });
        }
        if (t > 2.0 && st) {
          if (st.pill) pill(upper(st.pill), 540, 250, {size: Math.min(38, fitSize(upper(st.pill), 'n', 900, 27, 800, 0.06)), fill: P.ink, color: P.paper, sc: slam(t - 2.0, 1.4, 3, 0.5), rot: -2});
          var v = show(st.value), vs = fitSize(v, 'x', 960, 280);
          tf(540, 600, -3, slam(t - 2.0, 1.9, 2.6, 0.42), function () { text(v, 0, 0, {size: vs, w: 'x', color: on(P.A), align: 'center'}); });
          ctx.globalAlpha = seg(t, 2.5, 0.3);
          wrapEven(st.text, 920, 50, 'n', 800).slice(0, 2).forEach(function (l, i) {
            text(l, 540, 690 + i * 62, {size: 50, weight: 800, color: on(P.A), align: 'center', track: -0.01});
          });
          ctx.globalAlpha = 1;
        }
        if (t > 2.6 && g.total) {
          ctx.globalAlpha = seg(t, 2.6, 0.3);
          pill(show(g.total.value) + ' ' + g.total.text, 540, base - 60, {size: 32, fill: P.paper, color: P.ink});
          ctx.globalAlpha = 1;
        }
      }
    };
  }

  /* The biggest day: one icon is an average day; they stack into a tower. */
  function scenePeak() {
    var f = FACT.peak, x = (f.value && f.value.num) || 3;
    var n = clamp(Math.round(x), 1, 40), tile = clamp(1640 / n, 60, 260), dt = Math.min(0.085, 1.15 / n);
    function landAt(i) { return 0.3 + i * dt + 0.22; }
    var last = landAt(n - 1), full = show(f.value);
    var cues = [];
    for (var i = 0; i < n; i++) cues.push([landAt(i), 'tick', Math.min(i, 24)]);
    cues.push([last + 0.08, 'thunk'], [1.85, 'slap']);
    var jr = rngOf('tower'), jit = [];
    for (var j = 0; j < n; j++) jit.push([(jr() - 0.5) * tile * 0.22, (jr() - 0.5) * 9]);
    return {
      bars: ['full', 'full'], bg: P.Y, top: function () { return P.Y; }, cues: cues, still: 2.9,
      draw: function (t) {
        fill(P.Y);
        var bx = 1080 - 56 - tile / 2, by = 1810;
        if (t > last) {                              // rings from the top of the finished tower
          var topY = by - tile * n;
          for (var k = 0; k < 3; k++) {
            var u = ((t - last) * 1.2 + k / 3) % 1;
            ctx.strokeStyle = alpha(P.A, 0.55 * (1 - u)); ctx.lineWidth = 14 * (1 - u) + 4;
            ctx.beginPath(); ctx.arc(bx, topY + tile / 2, tile * 0.6 + u * 420, 0, Math.PI * 2); ctx.stroke();
          }
        }
        var sway = 1.3 * Math.sin(2 * Math.PI * 0.55 * (t - last)) * clamp((t - last) * 2);
        var sh = shakeOf(t, [[last + 0.02, 14]]);
        ctx.save(); ctx.translate(sh[0], sh[1]);
        ctx.save(); ctx.translate(bx, by); ctx.rotate(rad(t > last ? sway : 0));
        for (var i2 = 0; i2 < n; i2++) {
          var la = landAt(i2), from = la - 0.22;
          if (t < from) continue;
          var fy = -(tile * (i2 + 0.5)), y = t < la ? lerp(-by - tile, fy, eIn2(seg(t, from, 0.22))) : fy;
          var squash = t >= la ? 1 - 0.16 * Math.exp(-(t - la) * 16) * Math.cos((t - la) * 30) : 1;
          (function (i3, y3, sq) {
            tf(jit[i3][0], y3, jit[i3][1], 1, function () { drawIcon(0, 0, tile * 0.94, 0, 1, {dx: 5, dy: 7}); }, sq);
          })(i2, y, squash);
        }
        ctx.restore();
        var c = 0;
        for (var i4 = 0; i4 < n; i4++) if (t >= landAt(i4)) c++;
        if (c > 0) {
          var s = c === n ? full : c + (f.value.suffix || '×');
          var fs = fitSize(full, 'c', bx - tile * 0.6 - 110, 560);
          var sc = c === n ? slam(t - landAt(c - 1), 1.25, 2.4, 0.4) : 1 + 0.07 * Math.exp(-(t - landAt(c - 1)) * 14);
          tf(60, 1080, 0, sc, function () { text(s, 0, 0, {size: fs, w: 'c', color: P.ink}); });
        }
        if (t > 0.15) pill(upper(WD.peak_pill), 60, 470, {size: 38, fill: P.ink, color: P.paper, align: 'left', sc: slam(t - 0.15, 1.4, 3, 0.5)});
        if (t > last + 0.1) {
          ctx.globalAlpha = seg(t, last + 0.1, 0.25);
          text(WD.avg_day, 64, 1180, {size: Math.min(66, fitSize(WD.avg_day, 'n', bx - tile - 80, 48)), weight: 900, color: P.ink, track: -0.02});
          ctx.globalAlpha = 1;
        }
        if (t > 1.85 && f.name) tf(Math.min(700, bx - tile / 2 - 150), 560, -9, slam(t - 1.85, 2.0, 3, 0.45), function () {
          sticker(starPath(0, 0, 132, 106, 16), P.A, {line: 10});
          text(f.name, 0, 22, {size: fitSize(f.name, 'sc', 180, 64), w: 'sc', color: on(P.A), align: 'center'});
        });
        if (t > last + 0.35) {
          ctx.globalAlpha = seg(t, last + 0.35, 0.3);
          var ls = Math.min(tile, 110);
          drawIcon(60 + ls / 2, 1790 - ls / 2, ls * 0.94, -4, 1, {dx: 5, dy: 7});
          text(WD.legend, 90 + ls, 1790 - ls / 2 + 16, {size: Math.min(44, fitSize(WD.legend, 'n', bx - tile - 160 - ls, 32, 800)), weight: 800, color: P.ink});
          ctx.globalAlpha = 1;
        }
        ctx.restore();
      }
    };
  }

  /* The headline: a question, a countdown, then the answer. The top referring app talks in a speech bubble. */
  function sceneHeadline() {
    var h = D.headline, named = !!(h.hook && h.name);
    var q = named ? lines(WD.question) : halves(h.tease || WD.change_q.replace('|', ' '));
    var flashes = [P.A, P.Y, P.C];
    function bgAt(t) { return t < 0.5 ? P.ink : t < 2 ? flashes[Math.min(2, Math.floor((t - 0.5) / 0.5))] : P.B; }
    return {
      bars: ['build', 'drop', 'lead'], bg: P.B, top: bgAt, still: 4.3,
      cues: [[0.5, 'blip', 660], [1.0, 'blip', 660], [1.5, 'blip', 660], [2.0, 'pop'], [2.05, 'chime'], [2.35, 'slap'], [2.7, 'whoosh']],
      draw: function (t) {
        if (t < 2) {
          var bg = bgAt(t), fg = on(bg);
          fill(bg);
          var qs = Math.min.apply(null, q.map(function (l) { return fitSize(l, 'c', 960, 140); }));
          q.forEach(function (l, i) {
            var p = spring(t - i * 0.08, 2.4, 0.5);
            ctx.globalAlpha = clamp(p * 1.4);
            text(l, 540, 400 + i * qs * cap('c') * 1.25 + (1 - p) * 120, {size: qs, w: 'c', color: fg, align: 'center'});
          });
          ctx.globalAlpha = 1;
          if (t >= 0.5) {
            var k = Math.floor((t - 0.5) / 0.5), num = String(3 - k), lt = t - 0.5 - k * 0.5, ns = fitSize('3', 'x', 900, 720);
            tf(540, 1200, (k % 2 ? 6 : -6) * (1 - spring(lt, 3, 0.5)), slam(lt, 1.5, 3, 0.5), function () {
              text(num, 14, ns * cap('x') / 2 + 18, {size: ns, w: 'x', color: alpha(P.ink, 0.25), align: 'center'});
              text(num, 0, ns * cap('x') / 2, {size: ns, w: 'x', color: fg, align: 'center'});
            });
          }
          return;
        }
        var lt2 = t - 2;
        fill(P.B);
        var sh = shakeOf(lt2, [[0.08, 18]]);
        ctx.save(); ctx.translate(sh[0], sh[1]);
        tf(540, 860, lt2 * 7, eOut3(seg(lt2, 0, 0.5)), function () {      // rays
          ctx.fillStyle = mix(P.B, P.paper, 0.3);
          for (var i = 0; i < 18; i++) { var a = rad(i * 20); ctx.beginPath(); ctx.moveTo(0, 0); ctx.arc(0, 0, 1700, a, a + rad(10)); ctx.closePath(); ctx.fill(); }
        });
        var r = rngOf('confetti'), cols = [P.A, P.Y, P.C, P.paper, P.ink];
        for (var i2 = 0; i2 < 44; i2++) {                                  // confetti, a few screenshots and icons in it
          var a2 = r() * Math.PI * 2, sp = 900 + r() * 1500, kind = Math.floor(r() * 3), c = cols[Math.floor(r() * cols.length)];
          var spin = (r() - 0.5) * 900, sz = 24 + r() * 30, u = lt2 - 0.03;
          if (u < 0) continue;
          var x = 540 + Math.cos(a2) * sp * u, y = 840 + Math.sin(a2) * sp * u * 0.8 + 0.5 * 2600 * u * u;
          if (y > H + 80) continue;
          if (i2 < 6 && i2 % 2 === 0) {
            var img = SHOTS[(i2 / 2) % Math.max(1, SHOTS.length)];
            if (img) photo(img, x, y, 130, 130, spin * u * 0.3, 1, {line: 7});
            else drawIcon(x, y, 110, spin * u * 0.3, 1, {dx: 6, dy: 8});
            continue;
          }
          (function (k2, c2, sz2) {
            tf(x, y, spin * u, 1, function () {
              ctx.fillStyle = c2;
              if (k2 === 0) ctx.fill(squircle(-sz2 / 2, -sz2 / 2, sz2, sz2));
              else if (k2 === 1) ctx.fill(starPath(0, 0, sz2 * 0.7, sz2 * 0.32));
              else ctx.fill(squircle(-sz2, -sz2 * 0.3, sz2 * 2, sz2 * 0.6, sz2 * 0.3));
            });
          })(kind, c, sz);
        }
        var sc = spring(lt2, 1.9, 0.36), breathe = 1 + Math.sin(lt2 * 3.2) * 0.012 * seg(lt2, 0.8, 0.4);
        if (named) {
          tf(540, 860, lerp(10, -2.5, eOut3(seg(lt2, 0, 0.6))), sc * breathe, function () {
            sticker(bubblePath(-490, -260, 980, 520, 130, [150, 110, 130, 170]), P.A, {line: 14, dx: 16, dy: 20});
            var ns = fitSize(h.name, 'c', 860, 270);
            text(h.name, 0, ns * cap('c') / 2, {size: ns, w: 'c', color: on(P.A), align: 'center'});
          });
          if (lt2 > 0.35) tf(150, 610, -12 + lt2 * 18, slam(lt2 - 0.35, 2.2, 3, 0.45), function () {
            sticker(starPath(0, 0, 128, 100, 14), P.Y, {line: 10});
            text('#1', 0, 34, {size: 96, w: 'x', color: on(P.Y), align: 'center'});
          });
          if (lt2 > 0.25) pill(upper(WD.ref_pill), 540, 390, {size: Math.min(38, fitSize(upper(WD.ref_pill), 'n', 860, 27, 800, 0.06)), fill: P.ink, color: P.paper, sc: slam(lt2 - 0.25, 1.4, 3, 0.5), rot: 1.5});
        } else {
          var v = show(h.value), vs = fitSize(v, 'x', 940, 380);
          tf(540, 860 + vs * cap('x') / 2, lerp(-8, -3, eOut3(seg(lt2, 0, 0.6))), slam(lt2, 1.9, 2.6, 0.42), function () {
            text(v, 14, 18, {size: vs, w: 'x', color: P.ink, align: 'center'});
            text(v, 0, 0, {size: vs, w: 'x', color: on(P.B) === P.ink ? P.A : P.paper, align: 'center'});
          });
          var label = h.label || h.tease;
          if (label && lt2 > 0.25) pill(upper(label), 540, 390, {size: Math.min(36, fitSize(upper(label), 'n', 860, 26, 800, 0.06)), fill: P.ink, color: P.paper, sc: slam(lt2 - 0.25, 1.4, 3, 0.5), rot: 1.5});
        }
        if (lt2 > 0.7) {
          var p2 = spring(lt2 - 0.7, 2.2, 0.5), fgb = on(P.B);
          ctx.globalAlpha = clamp(p2 * 1.5);
          if (named) text(show(h.value), 540, 1590 + (1 - p2) * 140, {size: fitSize(show(h.value), 'x', 900, 230), w: 'x', color: fgb, align: 'center'});
          wrapEven(h.text, 940, 50, 'n', 800).slice(0, 2).forEach(function (l, i) {
            text(l, 540, (named ? 1690 : 1440) + i * 62 + (1 - p2) * 140, {size: 50, weight: 800, color: fgb, align: 'center', track: -0.01});
          });
          if (h.window && !named) text(h.window, 540, 1600 + (1 - p2) * 140, {size: 36, weight: 800, color: alpha(fgb, 0.75), align: 'center', track: 0});
          ctx.globalAlpha = 1;
        }
        ctx.restore();
      }
    };
  }

  /* The world: the top countries as slabs, each as tall as its share, and everyone else. */
  function sceneWorld() {
    var f = FACT.world, keys = ['A', 'C', 'Y'];
    var slabs = f.top.slice(0, 3).map(function (c, i) { return {name: upper(region(c.code)), s: c.share, v: show(c.value), k: keys[i]}; });
    if (f.rest > 0.03) slabs.push({name: upper(WD.rest), s: f.rest, v: show(f.rest_value), rest: true});
    var top = 250, tot = slabs.reduce(function (a, s) { return a + s.s; }, 0), y = top;
    slabs.forEach(function (s, i) {
      s.h = Math.max(150, (H - top) * s.s / tot); s.land = 0.2 + (slabs.length - 1 - i) * 0.33;
    });
    var scale = (H - top) / slabs.reduce(function (a, s) { return a + s.h; }, 0);
    slabs.forEach(function (s) { s.h *= scale; s.y = y; y += s.h; });
    return {
      bars: ['full', 'full'], bg: P.ink, top: function () { return P.ink; }, still: 2.9,
      cues: slabs.map(function (s, i) { return [s.land, i === 0 ? 'slap' : 'thunk']; }),
      draw: function (t) {
        fill(P.ink);
        var sh = shakeOf(t, slabs.map(function (s, i) { return [s.land, i === 0 ? 20 : 9]; }));
        ctx.save(); ctx.translate(sh[0], sh[1]);
        if (t > 0.05) pill(upper(WD.world_pill), 540, 170, {size: 38, fill: P.paper, color: P.ink, sc: slam(t - 0.05, 1.4, 3, 0.5)});
        slabs.forEach(function (s) {
          if (t < s.land - 0.3) return;
          var u = t - s.land, sy = u < 0 ? lerp(-s.h - 60, s.y, eIn2(seg(t, s.land - 0.3, 0.3))) : s.y + 24 * Math.exp(-u * 10) * Math.sin(u * 26);
          var sf = s.rest ? mix(P.ink, P.C, 0.3) : P[s.k], fg = on(sf);
          ctx.fillStyle = sf; ctx.fillRect(-60, sy, W + 120, s.h + 2);
          ctx.save(); ctx.beginPath(); ctx.rect(-60, sy, W + 120, s.h); ctx.clip();
          if (s.rest) {
            ctx.strokeStyle = alpha(P.paper, 0.07); ctx.lineWidth = 34;
            for (var x = -H + ((t * 60) % 96); x < W + H; x += 96) { ctx.beginPath(); ctx.moveTo(x, sy); ctx.lineTo(x + s.h, sy + s.h); ctx.stroke(); }
            var cs = Math.min(120, s.h * 0.16), bigc = Math.min(330, s.h * 0.42), p2 = spring(u - 0.05, 2.2, 0.5);
            var by = sy + s.h / 2 - (cs * cap('c') + 40 + bigc) / 2 - (f.text ? 30 : 0);
            ctx.globalAlpha = clamp(p2 * 1.5);
            text('+ ' + s.name, 540, by + cs * cap('c') + (1 - p2) * 120, {size: fitSize('+ ' + s.name, 'c', 900, cs), w: 'c', color: fg, align: 'center'});
            tf(540, by + cs * cap('c') + 40 + bigc + (1 - p2) * 160, Math.sin(t * 1.3) * 1.5, 1, function () {
              text(s.v, 0, 0, {size: fitSize(s.v, 'x', 900, bigc), w: 'x', color: alpha(fg, 0.92), align: 'center'});
            });
            if (f.text) text(f.text, 540, by + cs * cap('c') + 40 + bigc + 90, {size: Math.min(44, fitSize(f.text, 'n', 900, 32, 800)), weight: 800, color: fg, align: 'center', track: 0});
            ctx.globalAlpha = 1;
          } else {
            var pcap = Math.min(s.h * 0.36, 150), psz = fitSize(s.v, 'x', 330, pcap), pw = widthOf(s.v, psz, 'x');
            var nsz = fitSize(s.name, 'c', 1080 - 120 - pw - 50, Math.min(s.h * 0.64, 330));
            var base = sy + s.h / 2 + nsz * cap('c') / 2, nx = (1 - eOut3(seg(u, 0.02, 0.45))) * -700 + Math.sin(t * 0.9) * 6;
            text(s.name, 60 + nx, base, {size: nsz, w: 'c', color: fg});
            text(s.v, 1020 - nx * 0.5, base, {size: psz, w: 'x', color: fg, align: 'right'});
          }
          ctx.restore();
        });
        ctx.restore();
      }
    };
  }

  /* The rating: five stars slapped on, the last one cut to the decimal, and a five-star review in a bubble. */
  function sceneRating() {
    var f = FACT.rating, v = f.value && f.value.num != null ? f.value : null, stars = v ? v.num : 5, quote = f.quote;
    var quip = !v ? '' : v.num >= 4.7 ? WD.love : v.num >= 4.3 ? WD.like : WD.fine;
    var shift = quote ? -90 : 0;
    var cues = [[0.15, 'whoosh']].concat([0, 1, 2, 3, 4].map(function (i) { return [1.0 + i * 0.15, 'slap']; }), [[1.75, 'chime']]);
    if (quote) cues.push([2.2, 'pop']);
    return {
      bars: ['full', 'lead'], bg: P.C, top: function () { return P.C; }, cues: cues, still: 3.0,
      draw: function (t) {
        fill(P.C);
        var fg = on(P.C), r = rngOf('sparkle');
        for (var i = 0; i < 8; i++) {
          var x = 80 + r() * 920, y = 260 + r() * 1500, ph = r() * 6, sz = 18 + r() * 26, k = 0.5 + 0.5 * Math.sin(t * 4 + ph);
          (function (sz2) { tf(x, y, t * 40, k, function () { ctx.fillStyle = alpha(P.paper, 0.75); ctx.fill(starPath(0, 0, sz2, sz2 * 0.28, 4)); }); })(sz);
        }
        if (t > 0.05) pill(upper(v ? WD.rating_pill : WD.review_pill), 540, 380, {size: 38, fill: P.paper, color: P.ink, sc: slam(t - 0.05, 1.4, 3, 0.5)});
        if (v) {
          var s = bare(v, eOut3(seg(t, 0.15, 0.8))), ns = fitSize(bare(v), 'x', 940, quote ? 360 : 420);
          tf(540, 1330 + shift, 0, t > 0.95 ? slam(t - 0.95, 1.12, 3, 0.4) : 1, function () { text(s, 0, 0, {size: ns, w: 'x', color: fg, align: 'center'}); });
        }
        var rr = rngOf('stars');
        for (var i2 = 0; i2 < 5; i2++) {
          var lt = t - 1.0 - i2 * 0.15, rot0 = (rr() - 0.5) * 50, rot1 = (rr() - 0.5) * 18;
          if (lt < 0) continue;
          var sx = 140 + i2 * 200, sy = 760 + shift * 0.6 - 110 * Math.sin(Math.PI * i2 / 4) + Math.sin(t * 2.4 + i2) * 8, part = clamp(stars - i2);
          (function (part2) {
            tf(sx, sy, lerp(rot0, rot1, eOut3(seg(lt, 0, 0.4))) + Math.sin(t * 1.8 + i2) * 3, slam(lt, 2.3, 3, 0.45), function () {
              var p = starPath(0, 0, 108, 48);
              sticker(p, mix(P.C, P.ink, 0.35), {line: 10});
              if (part2 > 0) { ctx.save(); ctx.beginPath(); ctx.rect(-120, -130, 240 * part2, 260); ctx.clip(); ctx.fillStyle = P.Y; ctx.fill(p); ctx.restore(); }
            });
          })(part);
        }
        if (t > 1.8 && v) {
          var p3 = spring(t - 1.8, 2.2, 0.5);
          ctx.globalAlpha = clamp(p3 * 1.4);
          text(WD.out_of, 540, 1460 + shift + (1 - p3) * 100, {size: 64, weight: 800, color: fg, align: 'center', track: -0.01});
          pill(quip, 540, 1550 + shift + (1 - p3) * 100, {size: 48, weight: 900, track: -0.01, fill: P.Y, color: on(P.Y), rot: -3, line: 6, shadow: P.ink});
          ctx.globalAlpha = 1;
        }
        if (quote && t > 2.2) {                      // the review, in the words of whoever wrote it
          var qs = 46, ql = wrapEven(WD.quotes[0] + quote.text + WD.quotes[1], 820, qs, 'n', 900).slice(0, 3), bh = 70 + ql.length * 58 + 60;
          var cy = (v ? 1700 : 1250) + shift * 0.2;
          tf(540, cy, -2, spring(t - 2.2, 2.2, 0.42), function () {
            sticker(bubblePath(-470, -bh / 2, 940, bh, 60, [700, 760, 70, 80]), P.paper, {line: 0, dx: 12, dy: 16});
            ql.forEach(function (l, i3) { text(l, 0, -bh / 2 + 80 + i3 * 58, {size: qs, weight: 900, color: P.ink, align: 'center', track: -0.02}); });
            var by2 = (f.by || '') + (quote.country ? ', ' + region(quote.country, true) : '');
            text(by2, 0, bh / 2 - 34, {size: 30, weight: 800, color: alpha(P.ink, 0.6), align: 'center', track: 0});
          });
        }
      }
    };
  }

  /* Day one: a stopwatch, swept to the minute (or the second). */
  function sceneDayOne() {
    var f = FACT.day_one, v = f.value, n = v.num || 0, unit = upper(unitOf(v) || 'min');
    var parts = String(f.text || '').replace(/\.$/, '').split(/,\s*/);
    var ticks = Math.min(20, Math.max(1, Math.round(n)));
    var cues = [[0.25, 'whoosh']];
    for (var i = 0; i < ticks; i++) cues.push([0.3 + eOut3((i + 1) / ticks) * 1.05, 'type']);
    cues.push([1.4, 'thunk']);
    return {
      bars: ['full', 'full'], bg: P.B, top: function () { return P.B; }, cues: cues, still: 2.8,
      draw: function (t) {
        fill(P.B);
        var fg = on(P.B), R = 430;
        if (t > 0.05) pill(upper(f.label), 540, 380, {size: 40, fill: P.ink, color: P.paper, sc: slam(t - 0.05, 1.4, 3, 0.5), rot: -2});
        tf(540, 960, 0, slam(t - 0.05, 0.6, 2, 0.5), function () {
          sticker(circle(0, 0, R), P.ink, {line: 0, dx: 16, dy: 22, shadow: mix(P.B, P.ink, 0.35)});
          var sweep = Math.min(n, 60) / 60 * 360 * eOut3(seg(t, 0.3, 1.1));
          var wedge = new Path2D(); wedge.moveTo(0, 0); wedge.arc(0, 0, R - 26, rad(-90), rad(-90 + Math.max(0.01, sweep))); wedge.closePath();
          ctx.fillStyle = P.A; ctx.fill(wedge);
          ctx.lineCap = 'round';
          for (var i2 = 0; i2 < 60; i2++) {
            var a = rad(i2 * 6 - 90), major = i2 % 5 === 0, r1 = R - (major ? 70 : 46), r2 = R - 26;
            ctx.strokeStyle = alpha(P.paper, major ? 0.9 : 0.35); ctx.lineWidth = major ? 10 : 5;
            ctx.beginPath(); ctx.moveTo(r1 * Math.cos(a), r1 * Math.sin(a)); ctx.lineTo(r2 * Math.cos(a), r2 * Math.sin(a)); ctx.stroke();
          }
          if (t > 1.4) {
            var a2 = rad(-90 + ((t - 1.4) * 72) % 360);
            ctx.strokeStyle = alpha(P.Y, 0.9); ctx.lineWidth = 12;
            ctx.beginPath(); ctx.moveTo(-60 * Math.cos(a2), -60 * Math.sin(a2)); ctx.lineTo((R - 96) * Math.cos(a2), (R - 96) * Math.sin(a2)); ctx.stroke();
            ctx.fillStyle = P.Y; ctx.fill(circle((R - 96) * Math.cos(a2), (R - 96) * Math.sin(a2), 16));
          }
          var s = String(Math.round(n * eOut3(seg(t, 0.3, 1.1)))), ns = fitSize(String(Math.round(n)), 'x', 520, 280), base = ns * cap('x') / 2 - 10;
          koText(s, 0, base, {size: ns, w: 'x', align: 'center'}, [{path: wedge, color: on(P.A)}], P.paper);
          koText(unit, 0, base + 110, {size: 84, w: 'sx', align: 'center'}, [{path: wedge, color: on(P.A)}], P.paper);
        });
        if (t > 1.3) {
          var p = spring(t - 1.3, 2.2, 0.5);
          ctx.globalAlpha = clamp(p * 1.4);
          text(parts[0] || '', 540, 1560 + (1 - p) * 100, {size: Math.min(66, fitSize(parts[0] || '', 'n', 980, 48)), weight: 900, color: fg, align: 'center', track: -0.02});
          if (parts[1]) text(parts[1], 540, 1640 + (1 - p) * 100, {size: Math.min(44, fitSize(parts[1], 'n', 980, 32, 800)), weight: 800, color: alpha(fg, 0.7), align: 'center', track: -0.01});
          ctx.globalAlpha = 1;
        }
      }
    };
  }

  /* The search rank: the term typed out, the results, and the row that is the app's. */
  function sceneRank() {
    var f = FACT.rank, rank = Math.max(1, Math.round(f.value.num || 1)), term = String(f.term || '');
    var rows = [], a = Math.max(1, rank - 2), b = Math.max(a + 3, rank + 1);
    for (var p = a; p <= b; p++) rows.push(p);
    var cues = Array.prototype.map.call(term.slice(0, 30), function (_, i) { return [0.2 + i * 0.05, 'type']; })
      .concat(rows.map(function (_, i) { return [1.0 + i * 0.09, 'tick', 7 + i]; }), [[1.85, 'pop'], [2.05, 'thunk']]);
    var line = WD.rank_line.replace('{country}', region(f.country, true));
    return {
      bars: ['full', 'lead'], bg: P.paper, top: function () { return P.paper; }, cues: cues, still: 3.2,
      draw: function (t) {
        fill(P.paper);
        var ink = P.ink, ghost = mix(P.paper, P.ink, 0.1);
        if (t > 0.02) pill(upper(WD.rank_pill), 540, 220, {size: 38, fill: P.A, color: on(P.A), sc: slam(t - 0.02, 1.4, 3, 0.5), rot: -1.5});
        tf(540, 380, 0, lerp(0.85, 1, spring(t, 2.4, 0.6)), function () {
          ctx.fillStyle = ink; ctx.fill(squircle(-480, -72, 960, 144, 72));
          ctx.strokeStyle = alpha(P.paper, 0.75); ctx.lineWidth = 8; ctx.stroke(circle(-404, -8, 24));
          ctx.beginPath(); ctx.moveTo(-386, 10); ctx.lineTo(-366, 30); ctx.stroke();
          var n = clamp(Math.floor((t - 0.2) / 0.05) + 1, 0, term.length), typed = term.slice(0, Math.max(0, n));
          var ts = Math.min(56, fitSize(term, 'n', 640, 40, 800, -0.01));
          var tw = text(typed, -340, 20, {size: ts, weight: 800, color: P.paper, track: -0.01});
          if (n < term.length || Math.floor(t * 2.2) % 2 === 0) { ctx.fillStyle = P.Y; ctx.fillRect(-334 + tw, -30, 6, 66); }
          var cc = String(f.country || '').toUpperCase(), cw = widthOf(cc, 36, 'x', 900, 0) + 44;
          ctx.fillStyle = P.C; ctx.fill(squircle(450 - cw - 14, -34, cw, 68, 34));
          text(cc, 450 - cw / 2 - 14, 13, {size: 36, w: 'x', color: on(P.C), align: 'center', track: 0});
        });
        rows.forEach(function (p2, i) {
          var y = 560 + i * 172, mine = p2 === rank, sp = spring(t - 1.0 - i * 0.09, 2.2, 0.55);
          if (sp <= 0) return;
          var pop = mine ? spring(t - 1.85, 2.4, 0.4) : 0;
          tf(540 + (1 - sp) * 1100, y + 72, mine ? -2.5 * pop + Math.sin(t * 2.5) * 0.6 * pop : 0, 1 + 0.08 * pop, function () {
            if (mine && pop > 0) sticker(squircle(-470, -86, 940, 172, 50), P.C, {line: 0, dx: 12 * pop, dy: 16 * pop});
            var fgc = mine && pop > 0.5 ? on(P.C) : ink;
            text(String(p2), -420, 22, {size: 54, w: 'x', color: mine && pop > 0.5 ? fgc : alpha(ink, 0.35), align: 'center'});
            if (mine) {
              drawIcon(-280, 0, 118, 0, 1, {shadow: null});
              text(D.intro.app, -190, 18, {size: Math.min(58, fitSize(D.intro.app, 'n', 560, 42)), weight: 900, color: fgc});
            } else {
              var r = rngOf('row' + p2);
              ctx.fillStyle = ghost; ctx.fill(squircle(-339, -59, 118, 118));
              ctx.fill(squircle(-190, -42, 260 + r() * 260, 30, 15)); ctx.fill(squircle(-190, 12, 160 + r() * 140, 24, 12));
            }
          });
        });
        if (t > 2.05) {
          var s = show(f.value), ns = fitSize(s, 'x', 760, 400), lt = t - 2.05;
          // the face in the colour that stands out most on paper, an extrusion in the others, ink last
          var faces = [P.A, P.B, P.C].sort(function (p, q) { return contrast(q, P.paper) - contrast(p, P.paper); });
          var ext = [P.Y, faces[1], faces[2], P.ink], d = 11 * (1 + 0.25 * Math.sin(t * 5)) * eOut3(seg(lt, 0.1, 0.4));
          tf(540, 1640, -3, slam(lt, 1.8, 2.6, 0.42), function () {
            for (var k = ext.length; k >= 1; k--) text(s, k * d, k * d, {size: ns, w: 'x', color: ext[k - 1], align: 'center'});
            text(s, 0, 0, {size: ns, w: 'x', color: faces[0], align: 'center'});
          });
          ctx.globalAlpha = seg(lt, 0.4, 0.3);
          text(line, 540, 1790, {size: Math.min(46, fitSize(line, 'n', 980, 33, 800)), weight: 800, color: ink, align: 'center', track: -0.01});
          ctx.globalAlpha = 1;
        }
      }
    };
  }

  /* The personality: a slot reel through every one, then the app's, big. */
  function scenePersona() {
    var f = FACT.persona, name = String(f.name || ''), rocket = f.trait === 'rocket';
    var pool = (f.reel || []).filter(function (x) { return x !== name; });
    var r0 = rngOf('reel');
    var reel = pool.map(function (x) { return [r0(), x]; }).sort(function (p, q) { return p[0] - q[0]; }).map(function (e) { return e[1]; }).slice(0, 7).concat([name]);
    var steps = reel.length * 3 - 1;
    function reelPos(t) { return steps * eOut4(seg(t, 0.35, 1.65)); }
    var cues = [], lastK = 0;
    for (var tt = 0.35; tt <= 2.0; tt += 0.004) { var kk = Math.floor(reelPos(tt)); if (kk > lastK) { cues.push([tt, 'reel']); lastK = kk; } }
    cues.push([2.0, 'chime'], [2.0, 'whoosh'], [2.3, 'slap'], [3.1, 'pop']);
    // 'The Rocket', 'La Fusée', "L'Aimant": the article small, the rest big
    var arts = String(WD.articles || 'The').split('|').map(function (a) {
      var esc = a.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
      return /'$/.test(a) ? esc.replace(/'$/, "['\u2019]") : esc + '\\s+';
    });
    var m = name.match(new RegExp('^(' + arts.join('|') + ')(.+)$')), article = m ? m[1].trim() : '', rest = upper(m ? m[2] : name);
    var why = String(f.why || '').replace('{country}', f.country ? region(f.country, true) : '');
    return {
      bars: ['build', 'drop', 'lead'], bg: P.A, top: function (t) { return t < 2 ? P.ink : P.A; }, cues: cues, still: 4.6,
      draw: function (t) {
        if (t < 2) {
          fill(P.ink);
          var q = lines(WD.persona_q), qs = Math.min.apply(null, q.map(function (l) { return fitSize(l, 'c', 960, 150); }));
          q.forEach(function (l, i) {
            var p = spring(t - i * 0.08, 2.4, 0.5);
            ctx.globalAlpha = clamp(p * 1.4);
            text(l, 540, 470 + i * qs * cap('c') * 1.25 + (1 - p) * 120, {size: qs, w: 'c', color: P.paper, align: 'center'});
          });
          ctx.globalAlpha = 1;
          var pos = reelPos(t), k = Math.floor(pos), fr = pos - k, ROW = 300, top = 880, cols = [P.A, P.C, P.Y, P.B];
          ctx.save(); ctx.beginPath(); ctx.rect(-60, top, W + 120, ROW); ctx.clip();
          for (var j = -1; j <= 2; j++) {
            var idx = k + j, y = top + (j - fr) * ROW, nm = upper(reel[((idx % reel.length) + reel.length) % reel.length]);
            var bg = cols[((idx % 4) + 4) % 4], ns = fitSize(nm, 'c', 940, 170);
            ctx.fillStyle = bg; ctx.fillRect(-60, y, W + 120, ROW);
            text(nm, 540, y + ROW / 2 + ns * cap('c') / 2, {size: ns, w: 'c', color: on(bg), align: 'center'});
          }
          ctx.restore();
          ctx.fillStyle = P.paper; ctx.fillRect(0, top - 8, W, 8); ctx.fillRect(0, top + ROW, W, 8);
          ctx.fillStyle = P.Y;
          ctx.beginPath(); ctx.moveTo(10, top + ROW / 2 - 40); ctx.lineTo(70, top + ROW / 2); ctx.lineTo(10, top + ROW / 2 + 40); ctx.fill();
          ctx.beginPath(); ctx.moveTo(1070, top + ROW / 2 - 40); ctx.lineTo(1010, top + ROW / 2); ctx.lineTo(1070, top + ROW / 2 + 40); ctx.fill();
          return;
        }
        var lt = t - 2, fg = on(P.A);
        fill(P.A);
        var sh = shakeOf(lt, [[0.1, 20]]);
        ctx.save(); ctx.translate(sh[0], sh[1]);
        var r = rngOf('speed');
        for (var i2 = 0; i2 < 16; i2++) {                                  // speed lines
          var x = 40 + r() * 1000, len = 160 + r() * 260, sp = 1500 + r() * 1200, y0 = r() * H;
          ctx.fillStyle = alpha(rocket ? P.paper : fg, 0.18); ctx.fill(squircle(x, ((y0 + lt * sp) % (H + len)) - len, 12, len, 6));
        }
        tf(540, 680, lt * 9, spring(lt, 1.8, 0.45), function () { sticker(starPath(0, 0, 450, 365, 22), P.Y, {line: 12, dx: 16, dy: 20}); });
        var iy = rocket ? lerp(2150, 680, spring(lt, 1.5, 0.55)) : 680;
        for (var j2 = 0; j2 < 6; j2++) {                                   // its screenshots (or its colours) in orbit
          var a = rad(j2 * 60 + lt * 16 - 60), u = lt - 0.5 - j2 * 0.07, ox = 540 + 450 * Math.cos(a), oy = 680 + 450 * Math.sin(a) * 0.82;
          if (u <= 0) continue;
          var rot = (j2 % 2 ? 8 : -8) + Math.sin(lt * 2 + j2) * 4, sc = slam(u, 0.2, 2.4, 0.5);
          if (SHOTS.length) photo(SHOTS[j2 % SHOTS.length], ox, oy, 150, 150, rot, sc, {line: 8, top: true});
          else (function (c2) { tf(ox, oy, rot, sc, function () { sticker(j2 % 2 ? starPath(0, 0, 70, 34, 5) : squircle(-60, -60, 120, 120), c2, {line: 8, dx: 8, dy: 10}); }); })([P.C, P.B, P.paper][j2 % 3]);
        }
        var burn = 1 - seg(lt, 0.45, 0.35);
        if (rocket && burn > 0) {
          ctx.globalAlpha = burn;
          [P.paper, P.B, P.C, P.paper, P.B, P.C, P.paper].forEach(function (c3, j3) {
            var yy = iy + 230 + j3 * 110 + Math.sin(lt * 20 + j3) * 6;
            if (yy < H + 100) { ctx.fillStyle = c3; ctx.fill(circle(540 + Math.sin(lt * 14 + j3 * 1.7) * 16, yy, 90 - j3 * 10)); }
          });
          ctx.globalAlpha = 1;
        }
        drawIcon(540, iy, 340, Math.sin(lt * 3) * 3, rocket ? 1 : slam(lt, 2.2, 2.4, 0.42), {dx: 16, dy: 22});
        if (article && lt > 0.2) text(upper(article), 540, 1262, {size: 96, w: 'x', color: fg, align: 'center'});
        if (lt > 0.3) {
          var ns2 = fitSize(rest, 'c', 980, article ? 300 : 330);
          tf(540, 1296 + ns2 * cap('c') - (article ? 0 : 60), 0, slam(lt - 0.3, 1.5, 2.6, 0.45), function () { text(rest, 0, 0, {size: ns2, w: 'c', color: fg, align: 'center'}); });
        }
        if (lt > 0.8) {
          ctx.globalAlpha = seg(lt, 0.8, 0.3);
          wrapEven(why, 920, 46, 'n', 800).slice(0, 2).forEach(function (l, i3) { text(l, 540, 1690 + i3 * 58, {size: 46, weight: 800, color: fg, align: 'center', track: -0.01}); });
          ctx.globalAlpha = 1;
        }
        var also = (f.also || []).slice(0, 3);
        if (lt > 1.1 && also.length) {
          var ws = also.map(function (x2) { return widthOf(upper(x2), 28, 'n', 800, 0.05) + 42; });
          var lead = upper(WD.also), tot = ws.reduce(function (p, q) { return p + q; }, 0) + (also.length - 1) * 18 + widthOf(lead, 28, 'n', 800, 0.05) + 24;
          var size = tot > 1000 ? 28 * 1000 / tot : 28, x2 = 540 - Math.min(tot, 1000) / 2;
          ctx.globalAlpha = seg(lt, 1.1, 0.25);
          x2 += text(lead, x2, 1846, {size: size, weight: 800, color: fg, track: 0.05}) + 24 * size / 28;
          also.forEach(function (a2, i4) {
            pill(upper(a2), x2, 1836, {size: size, fill: P.paper, color: P.ink, align: 'left', rot: i4 % 2 ? 3 : -3, sc: slam(lt - 1.1 - i4 * 0.08, 1.6, 3, 0.5)});
            x2 += ws[i4] * size / 28 + 18;
          });
          ctx.globalAlpha = 1;
        }
        ctx.restore();
      }
    };
  }

  /* The share card: the year as a home screen. Its tiles (app icons with one number, widgets) come packed from
     Python, the strongest first. The story ends on it (1080x1920); the card film is it alone (1080x1350). */
  var wallKey = 'C';
  var FILLS = ['A', 'Y', 'B', 'paper', 'ink', 'C'];
  function drawCard(t, h, final) {
    var wall = P[wallKey], fg = on(wall), story = h > 1500, PO = D.poster || {};
    var tiles = PO.tiles || [], rows = Math.max(1, (PO.rows || []).length);
    function at(a) { return final ? 9 : t - a; }
    fill(wall);
    var T = story ? 290 : 205, G = story ? 45 : 32, k = T / 290;
    var big = String(D.intro.big || ''), bs = Math.min(story ? 760 : 560, fitSize(big, 'c', 1500, story ? 760 : 560));
    text(big, -30, h + (story ? 120 : 90), {size: bs, w: 'c', color: mix(wall, P.ink, 0.12)});   // texture
    var top = story ? 180 : 76, head = upper(WD.wrapped + ' ' + big);
    if (at(0.1) > 0) pill(head, 60, top, {size: story ? 32 : 28, fill: P.ink, color: P.paper, align: 'left', sc: final ? 1 : slam(at(0.1), 1.4, 3, 0.5)});
    var isz = story ? 300 : 200, ix = 60 + isz / 2, iy = top + (story ? 70 : 60) + isz / 2;
    if (at(0.25) > 0) drawIcon(ix, iy, isz, -5, final ? 1 : slam(at(0.25), 2.0, 2.4, 0.42), {dx: 14, dy: 18});
    var nx = 60 + isz + 50, nw = 1020 - nx, app = D.intro.app || '';
    if (at(0.45) > 0) {
      var ns = fitSize(app, 'c', nw, story ? 220 : 150), p = final ? 1 : spring(at(0.45), 2.4, 0.5);
      ctx.globalAlpha = clamp(p * 1.5);
      text(app, nx, iy + (story ? 40 : 30) - (1 - p) * 80, {size: ns, w: 'c', color: fg});
      ctx.globalAlpha = 1;
    }
    if (at(0.7) > 0 && FACT.persona) {
      var pn = upper(FACT.persona.name), psz = Math.min(story ? 44 : 34, fitSize(pn, 'n', nw - 60, (story ? 44 : 34) * 0.72, 900, 0.02));
      pill(pn, nx, iy + (story ? 120 : 80), {size: psz, fill: P.Y, color: on(P.Y), align: 'left', rot: 3, weight: 900, track: 0.02, line: 8, shadow: P.ink, sc: final ? 1 : slam(at(0.7), 2.0, 3, 0.45)});
    }
    var fills = FILLS.filter(function (x) { return x !== wallKey; });
    var x0 = (W - (3 * T + 2 * G)) / 2, rowH = T + (story ? 92 : 74);
    var y0 = (story ? 660 : 400) + (3 - rows) * rowH / 2;
    tiles.forEach(function (tl, i) {
      var a = at(0.95 + i * 0.12);
      if (a <= 0) return;
      var used = (PO.rows || [])[tl.row] || 3;            // a row that is not full is centred
      var w = tl.span === 2 ? 2 * T + G : T, x = x0 + (tl.col + (3 - used) / 2) * (T + G), y = y0 + tl.row * rowH;
      var jig = !final && t > 3.0 && t < 4.4 ? Math.sin(t * 34 + i * 1.9) * 1.3 * Math.sin(Math.PI * seg(t, 3.0, 1.4)) : 0;
      var r = rngOf('tile' + i), tfill = P[fills[i % fills.length]];
      tf(x + w / 2, y + T / 2, (final ? 0 : lerp((r() - 0.5) * 30, 0, eOut3(seg(a, 0, 0.45)))) + jig, final ? 1 : spring(a, 2.3, 0.45), function () {
        sticker(squircle(-w / 2, -T / 2, w, T, T * 0.225), tfill, {line: 0, dx: 8 * k, dy: 11 * k, shadow: mix(wall, P.ink, 0.45)});
        var c = on(tfill), sub = alpha(c, 0.85);
        if (tl.kind === 'ref' || tl.kind === 'total') {
          if (tl.head) text(upper(tl.head), -w / 2 + 36 * k, -T / 2 + 60 * k, {size: Math.min(28 * k, fitSize(upper(tl.head), 'n', w - 72 * k, 20 * k, 800, 0.05)), weight: 800, color: sub, track: 0.05});
          var main = tl.kind === 'ref' ? tl.name : show(tl.value), ms = fitSize(main, 'c', w - 72 * k, (tl.kind === 'ref' ? 120 : 150) * k);
          text(main, -w / 2 + 34 * k, tl.kind === 'ref' ? 40 * k : ms * cap('c') / 2, {size: ms, w: 'c', color: c});
          if (tl.kind === 'ref') {
            var line = show(tl.value) + ' ' + tl.text;
            text(line, -w / 2 + 36 * k, T / 2 - 36 * k, {size: Math.min(28 * k, fitSize(line, 'n', w - 72 * k, 20 * k, 800, 0)), weight: 800, color: sub, track: 0});
          }
        } else if (tl.kind === 'bars') {
          text(upper(tl.head), -w / 2 + 36 * k, -T / 2 + 60 * k, {size: Math.min(28 * k, fitSize(upper(tl.head), 'n', w - 72 * k, 20 * k, 800, 0.05)), weight: 800, color: sub, track: 0.05});
          var items = tl.items.slice(0, 3), names = items.map(function (it) { return it.code || upper(it.label); });
          var lsz = Math.min(46 * k, Math.min.apply(null, names.map(function (n) { return fitSize(n, 'sc', 170 * k, 46 * k * cap('x')); })));
          var lw = Math.max.apply(null, names.map(function (n) { return widthOf(n, lsz, 'sc'); })) + 24 * k;
          var most = Math.max.apply(null, items.map(function (it) { return it.share; })) || 1;
          items.forEach(function (it, j) {
            var yy = -T / 2 + (118 + j * 62) * k, tw = widthOf(it.text, 42 * k, 'x') + 20 * k;
            text(names[j], -w / 2 + 36 * k, yy + 16 * k, {size: lsz, w: 'sc', color: c});
            var bw = (w - 72 * k - lw - tw) * (it.share / most);
            ctx.fillStyle = c; ctx.fill(squircle(-w / 2 + 36 * k + lw, yy - 16 * k, Math.max(20 * k, bw * (final ? 1 : eOut3(seg(a, 0.2, 0.5)))), 34 * k, 17 * k));
            text(it.text, w / 2 - 36 * k, yy + 16 * k, {size: 42 * k, w: 'x', color: c, align: 'right'});
          });
        } else {
          var v = show(tl.value), unit = unitOf(tl.value), sb = tl.sub;
          if (unit && /^[a-z]+$/i.test(unit)) { v = bare(tl.value); sb = sb || upper(unit); }
          var vs = fitSize(v, 'c', T - 60 * k, (sb ? 120 : 150) * k), vy = sb ? 20 * k : vs * cap('c') / 2;
          text(v, 0, vy, {size: vs, w: 'c', color: c, align: 'center'});
          if (sb) text(sb, 0, vy + 70 * k, {size: Math.min(40 * k, fitSize(sb, 'n', T - 50 * k, 28 * k, 800, 0)), weight: 800, color: sub, align: 'center', track: 0});
          if (tl.star) { ctx.fillStyle = tfill === P.A ? P.Y : P.A; ctx.fill(starPath(T / 2 - 52 * k, -T / 2 + 52 * k, 34 * k, 15 * k)); }
        }
      });
      ctx.globalAlpha = final ? 1 : seg(a, 0.2, 0.3);
      var ll = labelLines(tl.label || '', w - 4, story ? 32 : 25, story ? 26 : 21);
      ll.lines.forEach(function (l, j) {
        text(l, x + w / 2, y + T + (ll.lines.length > 1 ? (story ? 40 : 30) : (story ? 50 : 38)) + j * ll.size * 1.08,
             {size: ll.size, weight: 700, color: fg, align: 'center', track: 0});
      });
      ctx.globalAlpha = 1;
    });
    if (at(2.0) > 0) {                               // the footer: where to make one, and what the numbers are
      ctx.globalAlpha = final ? 1 : seg(at(2.0), 0, 0.3);
      var fy = h - (story ? 92 : 80), fs = story ? 32 : 28, l1 = WD.make + ' ' + D.repo;
      text(l1, 540, fy, {size: Math.min(fs, fitSize(l1, 'n', 980, fs * 0.72, 900, 0)), weight: 900, color: fg, track: 0, align: 'center'});
      text(D.footer, 540, fy + fs * 1.3, {size: Math.min(fs * 0.78, fitSize(D.footer, 'n', 980, fs * 0.56, 700, 0)), weight: 700, color: alpha(fg, 0.75), track: 0, align: 'center'});
      ctx.globalAlpha = 1;
    }
  }
  function sceneCard(story) {
    var n = ((D.poster || {}).tiles || []).length, cues = [[0.25, 'slap'], [0.3, 'thunk'], [0.7, 'slap'], [2.0, 'chime']];
    for (var i = 0; i < n; i++) cues.push([0.95 + i * 0.12, 'pop']);
    return {
      bars: story ? ['full', 'lead', 'outro', 'end'] : ['full', 'lead', 'end'], wall: true, cues: cues,
      top: function () { return P[wallKey]; }, still: story ? 7.9 : 5.9,
      draw: function (t) { drawCard(t, H, false); }
    };
  }

  // ------------------------------------------------------------------ timeline
  // Python decides the scenes and their lengths (whole bars); each is built here from the film's data.
  var S = [], DUR = 0, BAR = 2;
  function buildTimeline() {
    var make = {
      open: sceneOpen,
      takeoff: function () { return sceneBands('takeoff'); },
      month: function () { return D.months ? sceneBands('month') : sceneCurve(); },
      peak: scenePeak, headline: sceneHeadline, world: sceneWorld, rating: sceneRating,
      day_one: sceneDayOne, rank: sceneRank, persona: scenePersona,
      finale: function () { return sceneCard(true); },
      card: function () { return sceneCard(false); }
    };
    S = []; DUR = 0;
    D.scenes.forEach(function (sc) {
      if (!make[sc.name]) return;
      var s = make[sc.name](), n = Math.max(1, Math.round(sc.dur / BAR));
      s.name = sc.name; s.dur = sc.dur; s.start = DUR; DUR += sc.dur;
      while (s.bars.length < n) s.bars.splice(s.bars.length - 1, 0, 'full');
      s.bars = s.bars.slice(0, n);
      if (s.wall) s.bg = P[wallKey];
      S.push(s);
    });
  }
  function setWall(key) {
    wallKey = key;
    S.forEach(function (s) { if (s.wall) s.bg = P[wallKey]; });
  }
  function sceneAt(t) {
    for (var i = S.length - 1; i > 0; i--) if (t >= S[i].start) return i;
    return 0;
  }
  // The folio, on every scene of the story: the icon, the app, the period. (The progress bars and the buttons are
  // HTML over the canvas, so they stay out of the saved images and the video.)
  function folio(s, lt) {
    var fg = on(s.top(lt));
    ctx.save();
    var p = squircle(40, 62, 56, 56);
    if (ICON) { ctx.save(); ctx.clip(p); ctx.drawImage(ICON, 40, 62, 56, 56); ctx.restore(); }
    else { ctx.fillStyle = P.A; ctx.fill(p); text(initial(), 68, 103, {size: 36, w: 'sc', color: on(P.A), align: 'center'}); }
    var app = D.intro.app || '';
    text(app, 112, 90, {size: Math.min(30, fitSize(app, 'n', 640, 22, 900, -0.01)), weight: 900, color: fg, track: -0.01});
    text(WD.wrapped + ' ' + (D.intro.big || ''), 112, 120, {size: 22, weight: 700, color: alpha(fg, 0.75), track: 0});
    ctx.restore();
  }
  function draw(c, t) {
    ctx = c;
    t = Math.max(0, Math.min(DUR - 1e-6, t));
    var i = sceneAt(t), s = S[i], lt = t - s.start;
    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.globalAlpha = 1;
    s.draw(lt);
    ctx.restore();
    if (STORY) { ctx.save(); ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.globalAlpha = 1; folio(s, lt); ctx.restore(); }
  }
  // the frame of a scene that is saved as its image: the moment it holds its reveal
  function posterTime(i) { return S[i].start + Math.min(S[i].still || S[i].dur - 0.1, S[i].dur - 0.04); }

  // ------------------------------------------------------------------ music
  // An original track at 120 BPM made here with WebAudio, no sample and no file: a key and a hook picked from the
  // data's hash, layers that follow the story bar by bar (quiet, build, drop, full, lead, outro), and the sound
  // effects each scene cues on its beats. Rendered once, offline, so the story and the MP4 play the very same track.
  var RATE = 44100, STEP = 0.125;
  var LAYERS = {
    intro0: {pad: 900, arp: 0.5, hat: 1},
    intro1: {pad: 1800, arp: 0.7, hat: 1, kick: 1, bass: 1, fill: 1},
    quiet: {pad: 520, arp: 0.35, riser: 1},
    build: {pad: 640, riser: 1, roll: 1},
    drop: {pad: 3200, kick: 1, clap: 1, hat: 1, hat16: 1, bass: 1, stab: 1, arp: 0.8, lead: 1, fill: 1, crash: 1},
    full: {pad: 2600, kick: 1, clap: 1, hat: 1, hat16: 1, bass: 1, stab: 1, arp: 0.8, fill: 1},
    lead: {pad: 3000, kick: 1, clap: 1, hat: 1, hat16: 1, bass: 1, stab: 1, arp: 0.6, lead: 1, fill: 1},
    outro: {pad: 2400, kick: 1, clap: 1, hat: 1, hat16: 1, bass: 1, arp: 0.6, lead: 1},
    end: {pad: 1200, hat: 1, arp: 0.4}
  };
  function mtof(n) { return 440 * Math.pow(2, (n - 69) / 12); }
  function plan() {
    var ev = [], bars = [], lastBar = [];
    S.forEach(function (s) { s.bars.forEach(function (b, j) { bars.push(b); lastBar.push(j === s.bars.length - 1); }); });
    var r = rngOf('music'), key = [57, 59, 60, 62, 64, 55, 53][SEED % 7];
    var prog = [0, -4, 3, -2], qual = [[0, 3, 7], [0, 4, 7], [0, 4, 7], [0, 4, 7]], penta = [0, 3, 5, 7, 10];
    var rhythms = [[0, 3, 6, 8, 10, 14, 16, 19, 22, 24, 27, 30], [0, 2, 4, 7, 10, 12, 16, 18, 20, 23, 26, 28], [0, 3, 4, 6, 8, 11, 14, 16, 19, 20, 22, 26]];
    var rh = rhythms[(SEED >>> 3) % 3], deg = 4;
    var hook = rh.map(function (s, i) {
      deg = clamp(deg + [-2, -1, 1, 2, 0, -1][Math.floor(r() * 6)], 1, 8);
      if (s % 8 === 0) deg = [2, 4, 5, 7][Math.floor(r() * 4)];
      return {s: s, deg: deg, len: (i + 1 < rh.length ? rh[i + 1] : 32) - s};
    });
    var leadRun = 0, endAt = (bars.length - 1) * BAR;
    bars.forEach(function (kind, bar) {
      if (bar === bars.length - 1) return;           // the last bar is the last chord, ringing out
      var L = LAYERS[kind] || LAYERS.full, t0 = bar * BAR, ci = bar % 4, cr = key + prog[ci];
      var tones = qual[ci].map(function (x) { return cr + x; });
      if (L.crash) ev.push({t: t0, type: 'crash'}, {t: t0, type: 'boom'});
      if (L.pad) ev.push({t: t0, type: 'pad', notes: tones, dur: BAR + 0.05, cut: L.pad});
      if (L.riser) ev.push({t: t0, type: 'riser', dur: BAR});
      for (var s = 0; s < 16; s++) {
        var t = t0 + s * STEP;
        if (L.kick && s % 4 === 0) ev.push({t: t, type: 'kick'});
        if (L.clap && (s === 4 || s === 12)) ev.push({t: t, type: 'clap'});
        if (L.hat) { if (s % 4 === 2) ev.push({t: t, type: 'ohat'}); else if (L.hat16) ev.push({t: t, type: 'hat', v: s % 2 ? 0.55 : 1}); }
        if (L.bass && (s % 4 === 2 || s === 7 || s === 15)) ev.push({t: t, type: 'bass', note: cr - 24 + (s === 7 || s === 15 ? 12 : 0), dur: STEP * 1.5});
        if (L.stab && (s === 3 || s === 6 || s === 11)) ev.push({t: t, type: 'stab', notes: tones.map(function (n) { return n + 12; }), dur: STEP * 1.1});
        if (L.arp) { var a = [0, 1, 2, 1, 0, 2, 1, 2][s % 8]; ev.push({t: t, type: 'arp', note: tones[a] + 12 + (s >= 8 ? 12 : 0), v: L.arp}); }
        if (L.fill && lastBar[bar] && s >= 12) ev.push({t: t, type: 'snare', v: 0.45 + (s - 12) * 0.17});
      }
      if (L.roll) {
        var hits = [], i;
        for (i = 0; i < 8; i++) hits.push(i * 0.125);
        for (i = 0; i < 8; i++) hits.push(1 + i * 0.0625);
        for (i = 0; i < 8; i++) hits.push(1.5 + i * 0.0625);
        hits.forEach(function (h, j) { ev.push({t: t0 + h, type: 'snare', v: 0.15 + 0.85 * (j / hits.length)}); });
      }
      if (L.lead) {
        var half = (leadRun % 2) * 16;
        hook.forEach(function (h) {
          if (h.s < half || h.s >= half + 16) return;
          ev.push({t: t0 + (h.s - half) * STEP, type: 'lead', note: key + 12 + penta[h.deg % 5] + 12 * Math.floor(h.deg / 5), dur: Math.min(h.len, 3) * STEP});
        });
        leadRun++;
      } else leadRun = 0;
    });
    ev.push({t: endAt, type: 'crash'}, {t: endAt, type: 'pad', notes: [key, key + 3, key + 7, key + 12], dur: 1.5, cut: 2400, end: 1}, {t: endAt, type: 'boom'});
    S.forEach(function (sc) {
      (sc.cues || []).forEach(function (c) { var at = sc.start + c[0]; if (at < sc.start + sc.dur && at < DUR - 0.3) ev.push({t: at, type: c[1], arg: c[2]}); });
    });
    ev.sort(function (p, q) { return p.t - q.t; });
    return ev;
  }
  function rig(ac, dest) {
    var len = ac.sampleRate * 2, nb = ac.createBuffer(1, len, ac.sampleRate), d = nb.getChannelData(0), r = rngOf('noise');
    for (var i = 0; i < len; i++) d[i] = r() * 2 - 1;
    var master = ac.createGain(), comp = ac.createDynamicsCompressor();
    master.gain.value = 0.82;
    comp.threshold.value = -14; comp.knee.value = 8; comp.ratio.value = 4; comp.attack.value = 0.004; comp.release.value = 0.16;
    master.connect(comp); comp.connect(dest);
    var duck = ac.createGain(); duck.connect(master);
    var drum = ac.createGain(); drum.connect(master);
    var sfx = ac.createGain(); sfx.gain.value = 0.9; sfx.connect(master);
    var dl = ac.createDelay(1), fb = ac.createGain(), dlf = ac.createBiquadFilter(), wet = ac.createGain();
    dl.delayTime.value = 0.375; fb.gain.value = 0.3; dlf.type = 'lowpass'; dlf.frequency.value = 2800; wet.gain.value = 0.26;
    dl.connect(dlf); dlf.connect(fb); fb.connect(dl); dlf.connect(wet); wet.connect(duck);
    return {ac: ac, noise: nb, master: master, duck: duck, drum: drum, sfx: sfx, send: dl};
  }
  function env(g, w, peak, a, dcy) { g.gain.setValueAtTime(0.0001, w); g.gain.linearRampToValueAtTime(peak, w + a); g.gain.exponentialRampToValueAtTime(0.0001, w + a + dcy); }
  function osc(ac, type, f, w, stop, detune) { var o = ac.createOscillator(); o.type = type; o.frequency.setValueAtTime(f, w); o.detune.value = detune || 0; o.start(w); o.stop(stop); return o; }
  function noiseSrc(R, w, stop) { var s = R.ac.createBufferSource(); s.buffer = R.noise; s.loop = true; s.start(w, (w * 7.31) % 1.5); s.stop(stop); return s; }
  function filt(ac, type, f, q) { var b = ac.createBiquadFilter(); b.type = type; b.frequency.value = f; b.Q.value = q == null ? 0.7 : q; return b; }
  function chain() { for (var i = 0; i < arguments.length - 1; i++) arguments[i].connect(arguments[i + 1]); return arguments[arguments.length - 1]; }
  function play(R, e, w) {
    var ac = R.ac, v = e.v == null ? 1 : e.v, o, o2, g, g2, s, b, lp;
    switch (e.type) {
      case 'kick':
        o = osc(ac, 'sine', 160, w, w + 0.5); g = ac.createGain();
        o.frequency.exponentialRampToValueAtTime(44, w + 0.12); env(g, w, 1.0, 0.002, 0.42); chain(o, g, R.drum);
        R.duck.gain.setValueAtTime(0.32, w); R.duck.gain.linearRampToValueAtTime(1, w + 0.2);
        break;
      case 'clap':
        s = noiseSrc(R, w, w + 0.3); b = filt(ac, 'bandpass', 1500, 0.9); g = ac.createGain();
        g.gain.setValueAtTime(0.0001, w);
        [0, 0.011, 0.022].forEach(function (k) { g.gain.setValueAtTime(0.5, w + k); g.gain.exponentialRampToValueAtTime(0.06, w + k + 0.009); });
        g.gain.setValueAtTime(0.42, w + 0.031); g.gain.exponentialRampToValueAtTime(0.0001, w + 0.24);
        chain(s, b, g, R.drum); break;
      case 'snare':
        s = noiseSrc(R, w, w + 0.2); b = filt(ac, 'bandpass', 1900, 0.8); g = ac.createGain();
        env(g, w, 0.3 * v, 0.001, 0.13); chain(s, b, g, R.drum);
        o = osc(ac, 'triangle', 190, w, w + 0.12); g2 = ac.createGain(); env(g2, w, 0.16 * v, 0.001, 0.08); chain(o, g2, R.drum);
        break;
      case 'hat': case 'ohat':
        var open = e.type === 'ohat';
        s = noiseSrc(R, w, w + 0.4); b = filt(ac, 'highpass', open ? 7000 : 8200); g = ac.createGain();
        env(g, w, (open ? 0.12 : 0.07) * v, 0.001, open ? 0.2 : 0.04); chain(s, b, g, R.drum); break;
      case 'bass':
        o = osc(ac, 'sawtooth', mtof(e.note), w, w + e.dur + 0.1); o2 = osc(ac, 'square', mtof(e.note) / 2, w, w + e.dur + 0.1);
        lp = filt(ac, 'lowpass', 300, 7); g = ac.createGain(); g2 = ac.createGain(); g2.gain.value = 0.5;
        lp.frequency.setValueAtTime(900, w); lp.frequency.exponentialRampToValueAtTime(220, w + e.dur);
        env(g, w, 0.34, 0.004, e.dur); o.connect(lp); chain(o2, g2, lp); chain(lp, g, R.duck); break;
      case 'stab':
        lp = filt(ac, 'lowpass', 3200, 2); g = ac.createGain();
        lp.frequency.setValueAtTime(4200, w); lp.frequency.exponentialRampToValueAtTime(700, w + e.dur);
        env(g, w, 0.09, 0.003, e.dur + 0.05);
        e.notes.forEach(function (n) { [-9, 9].forEach(function (dt) { osc(ac, 'sawtooth', mtof(n), w, w + e.dur + 0.1, dt).connect(lp); }); });
        chain(lp, g, R.duck); g.connect(R.send); break;
      case 'pad':
        lp = filt(ac, 'lowpass', e.cut, 0.9); g = ac.createGain();
        var lv = e.end ? 0.075 : 0.055;
        g.gain.setValueAtTime(0.0001, w); g.gain.linearRampToValueAtTime(lv, w + (e.end ? 0.01 : 0.25));
        g.gain.setValueAtTime(lv, w + e.dur - 0.2); g.gain.exponentialRampToValueAtTime(0.0001, w + e.dur + (e.end ? 0.45 : 0.15));
        e.notes.forEach(function (n) { [-12, 12].forEach(function (dt) { osc(ac, 'sawtooth', mtof(n), w, w + e.dur + 0.8, dt).connect(lp); }); });
        chain(lp, g, R.duck); break;
      case 'arp':
        o = osc(ac, 'triangle', mtof(e.note), w, w + 0.2); g = ac.createGain();
        env(g, w, 0.07 * v, 0.002, 0.13); chain(o, g, R.duck); g.connect(R.send); break;
      case 'lead':
        lp = filt(ac, 'lowpass', 2600, 1.2); g = ac.createGain(); g2 = ac.createGain(); g2.gain.value = 0.35;
        o = osc(ac, 'square', mtof(e.note), w, w + e.dur + 0.2); o2 = osc(ac, 'sawtooth', mtof(e.note) * 2, w, w + e.dur + 0.2, 6);
        env(g, w, 0.11, 0.006, e.dur + 0.08); o.connect(lp); chain(o2, g2, lp); chain(lp, g, R.duck); g.connect(R.send); break;
      case 'riser':
        s = noiseSrc(R, w, w + e.dur + 0.05); b = filt(ac, 'bandpass', 300, 2.2); g = ac.createGain();
        b.frequency.setValueAtTime(300, w); b.frequency.exponentialRampToValueAtTime(7000, w + e.dur);
        g.gain.setValueAtTime(0.0001, w); g.gain.exponentialRampToValueAtTime(0.22, w + e.dur); g.gain.linearRampToValueAtTime(0, w + e.dur + 0.04);
        chain(s, b, g, R.sfx);
        o = osc(ac, 'sawtooth', 180, w, w + e.dur); g2 = ac.createGain(); lp = filt(ac, 'lowpass', 2000);
        o.frequency.exponentialRampToValueAtTime(1100, w + e.dur);
        g2.gain.setValueAtTime(0.0001, w); g2.gain.exponentialRampToValueAtTime(0.035, w + e.dur); g2.gain.linearRampToValueAtTime(0, w + e.dur + 0.02);
        chain(o, lp, g2, R.sfx); break;
      case 'crash':
        s = noiseSrc(R, w, w + 1.8); b = filt(ac, 'highpass', 4800); g = ac.createGain();
        env(g, w, 0.2, 0.002, 1.6); chain(s, b, g, R.drum); break;
      case 'boom':
        o = osc(ac, 'sine', 84, w, w + 1.3); g = ac.createGain();
        o.frequency.exponentialRampToValueAtTime(31, w + 0.9); env(g, w, 0.85, 0.003, 1.1); chain(o, g, R.drum); break;
      // the sound effects the scenes cue
      case 'tick':
        o = osc(ac, 'triangle', 760 * Math.pow(2, (e.arg || 0) / 12), w, w + 0.1); g = ac.createGain();
        env(g, w, 0.2, 0.001, 0.07); chain(o, g, R.sfx); break;
      case 'thunk':
        o = osc(ac, 'sine', 150, w, w + 0.3); g = ac.createGain();
        o.frequency.exponentialRampToValueAtTime(52, w + 0.16); env(g, w, 0.55, 0.002, 0.22); chain(o, g, R.sfx);
        s = noiseSrc(R, w, w + 0.06); lp = filt(ac, 'lowpass', 900); g2 = ac.createGain(); env(g2, w, 0.25, 0.001, 0.05); chain(s, lp, g2, R.sfx);
        break;
      case 'pop':
        o = osc(ac, 'sine', 420, w, w + 0.12); g = ac.createGain();
        o.frequency.exponentialRampToValueAtTime(1250, w + 0.07); env(g, w, 0.2, 0.002, 0.08); chain(o, g, R.sfx); break;
      case 'slap':
        s = noiseSrc(R, w, w + 0.12); b = filt(ac, 'bandpass', 2400, 0.7); g = ac.createGain();
        env(g, w, 0.32, 0.001, 0.07); chain(s, b, g, R.sfx); break;
      case 'whoosh':
        s = noiseSrc(R, w, w + 0.5); b = filt(ac, 'bandpass', 400, 1.4); g = ac.createGain();
        b.frequency.setValueAtTime(400, w); b.frequency.exponentialRampToValueAtTime(3600, w + 0.32);
        g.gain.setValueAtTime(0.0001, w); g.gain.exponentialRampToValueAtTime(0.16, w + 0.2); g.gain.exponentialRampToValueAtTime(0.0001, w + 0.45);
        chain(s, b, g, R.sfx); break;
      case 'type':
        s = noiseSrc(R, w, w + 0.03); b = filt(ac, 'highpass', 3200); g = ac.createGain();
        env(g, w, 0.09, 0.001, 0.018); chain(s, b, g, R.sfx); break;
      case 'blip':
        o = osc(ac, 'square', e.arg || 990, w, w + 0.12); g = ac.createGain(); lp = filt(ac, 'lowpass', 3000);
        env(g, w, 0.08, 0.002, 0.1); chain(o, lp, g, R.sfx); break;
      case 'reel':
        o = osc(ac, 'square', 2100, w, w + 0.03); g = ac.createGain();
        env(g, w, 0.035, 0.001, 0.015); chain(o, g, R.sfx); break;
      case 'chime':
        [0, 4, 7, 12].forEach(function (k2, i2) {
          var oc = osc(ac, 'sine', mtof(81 + k2), w + i2 * 0.045, w + 1.2), gc = ac.createGain();
          env(gc, w + i2 * 0.045, 0.07, 0.003, 0.9); chain(oc, gc, R.sfx);
        });
        break;
      default: break;
    }
  }
  // The whole track as an AudioBuffer as long as the film (a promise; null when the browser has no offline audio).
  var SONG = null;
  function music() {
    if (SONG) return SONG;
    var Offline = window.OfflineAudioContext || window.webkitOfflineAudioContext;
    SONG = new Promise(function (resolve) {
      if (!Offline) { resolve(null); return; }
      try {
        var ac = new Offline(2, Math.ceil(DUR * RATE), RATE), R = rig(ac, ac.destination);
        plan().forEach(function (e) { if (e.t < DUR) play(R, e, e.t + 0.0001); });
        R.master.gain.setValueAtTime(0.82, DUR - 0.3);
        R.master.gain.linearRampToValueAtTime(0.0001, DUR - 0.01);
        ac.oncomplete = function (ev) { resolve(ev.renderedBuffer); };
        var p = ac.startRendering();
        if (p && p.then) p.then(resolve, function () { resolve(null); });
      } catch (e) { resolve(null); }
    });
    return SONG;
  }

  // ------------------------------------------------------------------ MP4 (H.264 in an ISO BMFF file)
  function bytes(view) {
    return view instanceof ArrayBuffer ? new Uint8Array(view.slice(0))
      : new Uint8Array(view.buffer.slice(view.byteOffset, view.byteOffset + view.byteLength));
  }
  function u32(v) { return [(v >>> 24) & 255, (v >>> 16) & 255, (v >>> 8) & 255, v & 255]; }
  function u16(v) { return [(v >>> 8) & 255, v & 255]; }
  function ascii(s) { var a = []; for (var i = 0; i < s.length; i++) a.push(s.charCodeAt(i)); return a; }
  function zeros(n) { return new Array(n).fill(0); }
  function join(parts) {
    var n = 0, i, out, at = 0;
    for (i = 0; i < parts.length; i++) n += parts[i].length;
    out = new Uint8Array(n);
    for (i = 0; i < parts.length; i++) { out.set(parts[i], at); at += parts[i].length; }
    return out;
  }
  function box(type) {
    var body = join(Array.prototype.slice.call(arguments, 1));
    return join([u32(body.length + 8), ascii(type), body]);
  }
  function full(type, version, flags) {
    var rest = Array.prototype.slice.call(arguments, 3);
    return box.apply(null, [type, [version, (flags >> 16) & 255, (flags >> 8) & 255, flags & 255]].concat(rest));
  }
  function table(values) {
    var out = new Uint8Array(values.length * 4);
    for (var i = 0; i < values.length; i++) out.set(u32(values[i]), i * 4);
    return out;
  }
  function descriptor(tag) {                     // an MPEG-4 descriptor (esds); every one here is under 128 bytes
    var body = join(Array.prototype.slice.call(arguments, 1));
    return join([[tag, body.length], body]);
  }
  var MATRIX = [].concat(u32(0x10000), u32(0), u32(0), u32(0), u32(0x10000), u32(0), u32(0), u32(0), u32(0x40000000));
  // One track whose samples sit in one run at `offset`. o: {id, video, entry, scale, delta, sizes, keys, ms, w, h}
  function track(o, offset) {
    var n = o.sizes.length;
    var stbl = box('stbl',
      full('stsd', 0, 0, u32(1), o.entry),
      full('stts', 0, 0, u32(1), u32(n), u32(o.delta)),
      o.keys ? full('stss', 0, 0, u32(o.keys.length), table(o.keys)) : [],
      full('stsc', 0, 0, u32(1), u32(1), u32(n), u32(1)),
      full('stsz', 0, 0, u32(0), u32(n), table(o.sizes)),
      full('stco', 0, 0, u32(1), u32(offset)));
    var minf = box('minf', o.video ? full('vmhd', 0, 1, zeros(8)) : full('smhd', 0, 0, zeros(4)),
                   box('dinf', full('dref', 0, 0, u32(1), full('url ', 0, 1))), stbl);
    var mdia = box('mdia', full('mdhd', 0, 0, u32(0), u32(0), u32(o.scale), u32(n * o.delta), u16(0x55c4), u16(0)),
                   full('hdlr', 0, 0, u32(0), ascii(o.video ? 'vide' : 'soun'), zeros(12),
                        ascii(o.video ? 'VideoHandler' : 'SoundHandler'), [0]), minf);
    var tkhd = full('tkhd', 0, 3, u32(0), u32(0), u32(o.id), u32(0), u32(o.ms), zeros(8), u16(0), u16(0),
                    u16(o.video ? 0 : 0x100), u16(0), MATRIX, u32((o.w || 0) * 65536), u32((o.h || 0) * 65536));
    // an edit list skips the encoder's lead-in, so the sound starts with the picture
    var edts = o.skip ? box('edts', full('elst', 0, 0, u32(1), u32(o.ms), u32(o.skip), u16(1), u16(0))) : [];
    return box('trak', tkhd, edts, mdia);
  }
  // video: [{data, key}] (H.264, avcC); audio: null or {samples: [bytes] (AAC, 1024 frames each), asc, rate, bitrate, skip}
  function mp4(video, avcC, w, h, fps, audio) {
    var i, vBytes = 0, aBytes = 0, keys = [], tracks = [];
    for (i = 0; i < video.length; i++) { vBytes += video[i].data.length; if (video[i].key) keys.push(i + 1); }
    var ms = Math.round(video.length * 1000 / fps);
    tracks.push({id: 1, video: true, scale: fps * 1000, delta: 1000, ms: ms, w: w, h: h, keys: keys,
                 sizes: video.map(function (s) { return s.data.length; }),
                 entry: box('avc1', zeros(6), u16(1), zeros(16), u16(w), u16(h), u32(0x480000), u32(0x480000), u32(0),
                            u16(1), zeros(32), u16(0x18), u16(0xffff), box('avcC', avcC))});
    if (audio) {
      for (i = 0; i < audio.samples.length; i++) aBytes += audio.samples[i].length;
      var esds = full('esds', 0, 0, descriptor(3, u16(0), [0],
        descriptor(4, [0x40, 0x15], [0, 0, 0], u32(audio.bitrate), u32(audio.bitrate), descriptor(5, audio.asc)),
        descriptor(6, [2])));
      tracks.push({id: 2, video: false, scale: audio.rate, delta: 1024, skip: audio.skip,
                   ms: Math.min(ms, Math.round((audio.samples.length * 1024 - audio.skip) * 1000 / audio.rate)),
                   sizes: audio.samples.map(function (s) { return s.length; }),
                   entry: box('mp4a', zeros(6), u16(1), zeros(8), u16(2), u16(16), u16(0), u16(0),
                              u32(audio.rate * 65536), esds)});
    }
    var ftyp = box('ftyp', ascii('isom'), u32(0x200), ascii('isom'), ascii('iso2'), ascii('avc1'), ascii('mp41'));
    function moov(base) {
      var all = Math.max.apply(null, tracks.map(function (t) { return t.ms; }));
      var mvhd = full('mvhd', 0, 0, u32(0), u32(0), u32(1000), u32(all), u32(0x10000), u16(0x100), zeros(10),
                      MATRIX, zeros(24), u32(tracks.length + 1));
      return box.apply(null, ['moov', mvhd].concat(tracks.map(function (t, k) { return track(t, base + (k ? vBytes : 0)); })));
    }
    var mv = moov(ftyp.length + moov(0).length + 8);
    return new Blob([ftyp, mv, new Uint8Array(u32(vBytes + aBytes + 8).concat(ascii('mdat')))].concat(
      video.map(function (s) { return s.data; }), audio ? audio.samples : []), {type: 'video/mp4'});
  }
  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
  async function encode(progress) {
    if (typeof VideoEncoder === 'undefined') throw new Error('This browser cannot make videos (no WebCodecs).');
    var config = null, codecs = ['avc1.640028', 'avc1.4d0028', 'avc1.42e028'];
    for (var c = 0; c < codecs.length && !config; c++) {
      var cfg = {codec: codecs[c], width: W, height: H, bitrate: 8000000, framerate: FPS, avc: {format: 'avc'}};
      try { if ((await VideoEncoder.isConfigSupported(cfg)).supported) config = cfg; } catch (e) { /* next */ }
    }
    if (!config) throw new Error('This browser cannot encode H.264 video.');
    var canvas = document.createElement('canvas');
    canvas.width = W; canvas.height = H;
    var ctx = canvas.getContext('2d'), samples = [], avcC = null, failure = null, last = -1;
    var encoder = new VideoEncoder({
      output: function (chunk, meta) {
        if (!avcC && meta && meta.decoderConfig && meta.decoderConfig.description) avcC = bytes(meta.decoderConfig.description);
        if (chunk.timestamp < last) failure = new Error('frames came back out of order');
        last = chunk.timestamp;
        var data = new Uint8Array(chunk.byteLength);
        chunk.copyTo(data);
        samples.push({data: data, key: chunk.type === 'key'});
      },
      error: function (e) { failure = e; }
    });
    encoder.configure(config);
    var total = Math.round(DUR * FPS);
    for (var i = 0; i < total; i++) {
      draw(ctx, i / FPS);
      var frame = new VideoFrame(canvas, {timestamp: Math.round(i * 1e6 / FPS), duration: Math.round(1e6 / FPS)});
      encoder.encode(frame, {keyFrame: i % (FPS * 2) === 0});
      frame.close();
      while (encoder.encodeQueueSize > 6) await sleep(2);
      if (failure) throw failure;
      if (progress && i % 15 === 0) progress(i / total);
    }
    await encoder.flush();
    encoder.close();
    if (failure) throw failure;
    if (!avcC) throw new Error('the encoder gave no stream description');
    var sound = null;
    try { sound = await encodeAudio(await music()); } catch (e) { sound = null; }
    AUDIO = sound ? 'aac' : 'none';
    return mp4(samples, avcC, W, H, FPS, sound);
  }
  // The music as AAC, when this browser can encode it; else null and the video is silent.
  var AUDIO = null;
  async function encodeAudio(buffer) {
    if (!buffer || typeof AudioEncoder === 'undefined' || typeof AudioData === 'undefined') return null;
    var cfg = {codec: 'mp4a.40.2', sampleRate: buffer.sampleRate, numberOfChannels: 2, bitrate: 160000};
    if (!(await AudioEncoder.isConfigSupported(cfg)).supported) return null;
    var samples = [], asc = null, failure = null;
    var encoder = new AudioEncoder({
      output: function (chunk, meta) {
        if (!asc && meta && meta.decoderConfig && meta.decoderConfig.description) asc = bytes(meta.decoderConfig.description);
        var data = new Uint8Array(chunk.byteLength);
        chunk.copyTo(data);
        samples.push(data);
      },
      error: function (e) { failure = e; }
    });
    encoder.configure(cfg);
    var left = buffer.getChannelData(0), right = buffer.getChannelData(1), step = 4096;
    for (var at = 0; at < buffer.length; at += step) {
      var n = Math.min(step, buffer.length - at), data = new Float32Array(n * 2);
      data.set(left.subarray(at, at + n), 0);
      data.set(right.subarray(at, at + n), n);
      var chunk = new AudioData({format: 'f32-planar', sampleRate: buffer.sampleRate, numberOfFrames: n,
                                 numberOfChannels: 2, timestamp: Math.round(at * 1e6 / buffer.sampleRate), data: data});
      encoder.encode(chunk);
      chunk.close();
    }
    await encoder.flush();
    encoder.close();
    if (failure || !samples.length) return null;
    // without a description from the encoder: AAC-LC, stereo, at 44.1 or 48 kHz
    return {samples: samples, asc: asc || (buffer.sampleRate === 48000 ? [0x11, 0x90] : [0x12, 0x10]),
            rate: buffer.sampleRate, bitrate: cfg.bitrate,
            // AAC encoders put silence first (2112 samples for the usual ones); never more than what was added
            skip: Math.max(0, Math.min(2112, samples.length * 1024 - buffer.length))};
  }
  function base64(blob) {
    return new Promise(function (resolve, reject) {
      var reader = new FileReader();
      reader.onload = function () { resolve(String(reader.result).split(',')[1]); };
      reader.onerror = function () { reject(reader.error); };
      reader.readAsDataURL(blob);
    });
  }
  function stillCanvas(i) {
    var canvas = document.createElement('canvas');
    canvas.width = W; canvas.height = H;
    draw(canvas.getContext('2d'), posterTime(i));
    return canvas;
  }

  // ------------------------------------------------------------------ the story, played
  // Tap or click the right side for the next scene, the left side to go back; hold to pause; arrows and space.
  // A first tap starts it, so the browser lets the music play. After the last scene comes one more segment, the
  // share slide (HTML over the canvas): the poster, its colour, save the image or the video, share, replay.
  var $ = function (id) { return document.getElementById(id); };
  var view = $('film'), vctx = view.getContext('2d'), frame = $('frame');
  var bars = document.querySelectorAll('.bars i');
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var now = 0, last = null, started = false, paused = false, ended = false, endedAt = 0;

  var audio = null, out = null, voice = null, muted = false;      // the AudioContext, its volume, what plays
  var wanted = 0;                                   // bumps on every sound() call: an older pending start is dropped
  function sound(on, slow) {                        // (re)start the track at the film's time, or stop it
    if (!audio) return;
    var ask = ++wanted;
    if (voice) {                                    // `slow`: the music fades out under the share slide
      voice.fade.gain.setTargetAtTime(0, audio.currentTime, slow ? 0.3 : 0.02);
      voice.node.stop(audio.currentTime + (slow ? 1.6 : 0.15));
      voice = null;
    }
    if (!on || reduce || now >= DUR - 0.05) return;
    if (audio.state === 'suspended' && audio.resume) audio.resume();
    music().then(function (buffer) {
      // the track may finish rendering after the film has moved on: it then starts where the film is now
      if (!buffer || ask !== wanted || voice || paused || ended || now >= DUR - 0.05) return;
      var node = audio.createBufferSource(), fade = audio.createGain();
      node.buffer = buffer;
      fade.gain.setValueAtTime(0, audio.currentTime);
      fade.gain.setTargetAtTime(1, audio.currentTime, 0.015);
      node.connect(fade); fade.connect(out);
      node.start(0, Math.min(now, DUR - 0.05));
      voice = {node: node, fade: fade};
    });
  }
  function finish() {                               // the share slide: the segment after the last scene
    now = DUR; ended = true; paused = false; endedAt = performance.now();
    sound(false, true);
    showFinal();
    document.body.classList.remove('paused');
    document.body.classList.add('ended');
  }
  function seek(t) {
    now = Math.max(0, Math.min(DUR, t));
    ended = false; paused = false;
    document.body.classList.remove('ended', 'paused');
    aria(playButton, D.ui.pause);
    sound(true);
  }
  function go(step) {
    if (ended) {                                    // from the share slide: back into the finale; no further
      if (step < 0) seek(reduce ? posterTime(S.length - 1) : S[S.length - 1].start);
      return;
    }
    var i = sceneAt(Math.min(now, DUR - 0.01)) + step;
    if (i >= S.length) { if (!ended) { finish(); } return; }
    seek(reduce ? posterTime(Math.max(0, i)) : S[Math.max(0, i)].start);
  }
  var starting = false;
  function begin() {
    if (started || starting) return;
    starting = true;
    document.body.classList.add('loading');
    var Ctx = window.AudioContext || window.webkitAudioContext;
    if (Ctx && !reduce) {
      try {
        audio = new Ctx();
        out = audio.createGain();
        out.gain.value = muted ? 0 : 1;
        out.connect(audio.destination);
        if (audio.resume) audio.resume();
      } catch (e) { audio = null; }
    }
    // the track renders while the cover shows; if it is not ready yet, wait for it (at most 4 s)
    var ready = audio ? Promise.race([music(), new Promise(function (r) { setTimeout(r, 4000); })]) : Promise.resolve();
    ready.then(function () {
      starting = false; started = true;
      document.body.classList.remove('loading');
      document.body.classList.add('started');
      if (reduce) now = posterTime(0);
      sound(true);
    });
  }
  function pause(on) {
    if (!started || ended) return;
    paused = on;
    document.body.classList.toggle('paused', on);
    aria(playButton, on ? D.ui.play : D.ui.pause);
    sound(!on);
  }
  function tick(ts) {
    var dt = last === null ? 0 : Math.min(0.25, (ts - last) / 1000);
    last = ts;
    if (started && !paused && !ended && !reduce) {
      now += dt;
      if (now >= DUR) finish();
    }
    draw(vctx, now);
    var i = sceneAt(Math.min(now, DUR - 0.01));
    if (glow && glow.dataset.scene !== String(i)) {        // the light behind the frame takes the scene's colour
      glow.dataset.scene = String(i);
      glow.style.backgroundColor = S[i].bg;
    }
    for (var b = 0; b < bars.length; b++) {         // one bar per scene, and a last one for the share slide
      var full = b >= S.length ? (ended ? clamp((ts - endedAt) / 450) : 0)
        : ended || b < i ? 1 : b > i ? 0 : clamp((now - S[i].start) / S[i].dur);
      bars[b].style.width = 100 * full + '%';
    }
    requestAnimationFrame(tick);
  }
  var hold = null, held = false;
  frame.addEventListener('pointerdown', function (e) {
    if (e.target.closest && (e.target.closest('button') || e.target.closest('.final'))) return;
    if (!started || ended) return;
    held = false;
    clearTimeout(hold);
    hold = setTimeout(function () { held = true; pause(true); }, 240);
  });
  function release() { clearTimeout(hold); if (held) { pause(false); } }
  frame.addEventListener('pointerleave', function () { release(); held = false; });
  frame.addEventListener('pointercancel', function () { release(); held = false; });
  frame.addEventListener('pointerup', function (e) {
    if (e.target.closest && e.target.closest('button')) return;
    if (ended) {                                    // on the share slide, a tap on the left goes back
      var fr = frame.getBoundingClientRect();
      if (!e.target.closest('canvas') && e.clientX - fr.left < fr.width / 3) go(-1);
      return;
    }
    if (!started) { begin(); return; }
    release();
    if (held) { held = false; return; }
    if (paused) { pause(false); return; }
    var r = view.getBoundingClientRect();
    go(e.clientX - r.left < r.width / 3 ? -1 : 1);
  });
  frame.addEventListener('contextmenu', function (e) { e.preventDefault(); });
  document.addEventListener('keydown', function (e) {
    if (e.key === ' ' || e.key === 'Enter') {
      e.preventDefault();
      if (!started) begin(); else if (ended) seek(0); else pause(!paused);
      return;
    }
    if (!started) return;
    if (e.key === 'ArrowRight') go(1);
    if (e.key === 'ArrowLeft') go(-1);
    if (e.key === 'm' || e.key === 'M') mute();
  });
  var muteButton = $('mute'), playButton = $('play'), glow = $('glow');
  function aria(el, text) { if (el) { el.setAttribute('aria-label', text); el.title = text; } }
  function mute() {
    muted = !muted;
    if (out) out.gain.setTargetAtTime(muted ? 0 : 1, audio.currentTime, 0.02);
    document.body.classList.toggle('muted', muted);
    aria(muteButton, muted ? D.ui.unmute : D.ui.mute);
  }
  if (muteButton) muteButton.addEventListener('click', mute);
  if ($('go')) $('go').addEventListener('click', begin);
  if (playButton) playButton.addEventListener('click', function () {
    if (!started) begin(); else if (ended) seek(0); else pause(!paused);
  });
  [['prev', -1], ['next', 1]].forEach(function (p) {
    var b = $(p[0]);
    if (b) b.addEventListener('click', function () { if (!started) begin(); else go(p[1]); });
  });

  function download(blob, name) {
    var a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = name;
    document.body.appendChild(a); a.click(); a.remove();
  }
  var replay = $('replay'), saveVideo = $('video'), savePng = $('png'), status = $('status'), shareButton = $('share');
  // The share slide: the poster as a preview, on the wall colour the person picks; the pick also colours the
  // image they save and the finale of the video they save.
  var swatches = $('swatches'), preview = $('preview');
  function showFinal() {
    if (!preview) return;
    preview.getContext('2d').drawImage(stillCanvas(S.length - 1), 0, 0);
    if (swatches && !swatches.childNodes.length) {
      var seen = [];
      ['C', 'A', 'B', 'ink'].forEach(function (key) {
        if (seen.indexOf(P[key]) >= 0) return;
        seen.push(P[key]);
        var b = document.createElement('button');
        b.type = 'button';
        b.style.background = P[key];
        b.dataset.wall = key;
        b.setAttribute('aria-label', D.ui.colour);
        b.title = D.ui.colour;
        b.setAttribute('aria-pressed', String(key === wallKey));
        b.addEventListener('click', function () {
          setWall(key);
          Array.prototype.forEach.call(swatches.childNodes, function (x) { x.setAttribute('aria-pressed', String(x === b)); });
          showFinal();
        });
        swatches.appendChild(b);
      });
    }
  }
  function pngBlob() {
    return new Promise(function (resolve) { stillCanvas(S.length - 1).toBlob(resolve, 'image/png'); });
  }
  if (shareButton && navigator.canShare && navigator.share) {          // the system share sheet, where there is one
    try {
      var probe = new File([new Blob([''], {type: 'image/png'})], 'x.png', {type: 'image/png'});
      shareButton.hidden = !navigator.canShare({files: [probe]});
    } catch (e) { shareButton.hidden = true; }
    shareButton.addEventListener('click', async function () {
      try {
        var file = new File([await pngBlob()], D.file + '.png', {type: 'image/png'});
        await navigator.share({files: [file], text: D.ui.share_text});
      } catch (e) { /* closed without sharing */ }
    });
  }
  if (replay) replay.addEventListener('click', function () { seek(0); });
  if (savePng) savePng.addEventListener('click', async function () {    // the poster, in the colour picked
    download(await pngBlob(), D.file + '.png');
  });
  if (saveVideo) saveVideo.addEventListener('click', async function () {
    var label = saveVideo.textContent;
    saveVideo.disabled = true;
    if (status) status.textContent = '';
    try {
      var blob = await encode(function (p) { saveVideo.textContent = D.ui.encoding + ' ' + Math.round(p * 100) + ' %'; });
      download(blob, D.file + '.mp4');
      if (status && AUDIO !== 'aac') status.textContent = D.ui.silent;
    } catch (e) {
      if (status) status.textContent = e.message;
    }
    saveVideo.textContent = label;
    saveVideo.disabled = false;
  });

  // The film starts once the icon is decoded (its colours make the palette); without one, at once. The
  // screenshots, when there are any, are decoded first; one that fails is left out.
  function load(src) {
    return new Promise(function (resolve) {
      var img = new Image();
      img.onload = function () { resolve(img); };
      img.onerror = function () { resolve(null); };
      img.src = src;
    });
  }
  function start(img, shots) {
    ICON = img || null;
    SHOTS = (shots || []).filter(Boolean);
    ctx = vctx;
    makePalette(ICON);
    var root = document.documentElement.style;            // the cover and the buttons take the film's colours
    [['--paper', P.paper], ['--ink', P.ink], ['--a', P.A], ['--b', P.B], ['--c', P.C], ['--y', P.Y],
     ['--on-a', on(P.A)], ['--on-c', on(P.C)], ['--on-y', on(P.Y)]].forEach(function (v) { root.setProperty(v[0], v[1]); });
    var coverIcon = $('cover-icon');
    if (coverIcon && ICON) { coverIcon.src = D.icon; coverIcon.hidden = false; }
    var finalIcon = $('final-icon');
    if (finalIcon && ICON) { finalIcon.src = D.icon; finalIcon.hidden = false; }
    buildTimeline();
    if (!reduce) music();                                  // render the track while the cover shows
    window.wrapped = {
      ready: true,
      duration: DUR,
      scenes: S.map(function (s) { return s.name; }),
      starts: S.map(function (s) { return s.start; }),
      palette: [P.paper, P.ink, P.A, P.B, P.C, P.Y],
      audio: null,                                 // after video(): 'aac', or 'none' when the MP4 is silent
      posters: function () { return S.map(function (s, i) { return stillCanvas(i).toDataURL('image/png'); }); },
      frame: function (t) { var c = document.createElement('canvas'); c.width = W; c.height = H; draw(c.getContext('2d'), t); return c.toDataURL('image/png'); },
      video: async function () { var data = await base64(await encode()); window.wrapped.audio = AUDIO; return data; }
    };
    requestAnimationFrame(tick);
  }
  Promise.all([D.icon ? load(D.icon) : Promise.resolve(null), Promise.all((D.shots || []).map(load))]).then(function (r) {
    start(r[0], r[1]);
  });
})();
