/* App Store Wrapped, in motion.
   One timeline, drawn frame by frame on a canvas: the page plays it, and the same frames become the PNGs
   and the MP4 (WebCodecs H.264, written into an MP4 file below). No library, no network.

   The look: flat colour fields taken from the app's own icon, very large type, one idea per scene.
   Every scene has three beats: a tease, the reveal, then a still hold that reads when paused.
   The story: the cold open, the year's takeoff (or its best month), its biggest day, who sends the users,
   where they are, what they say, day one, the app's personality, then the poster and "Make yours.".
   Python (motion.py) decides which scenes play and for how long; durations sit on a 120 BPM grid.

   The page plays the film as a story to tap through, with music made in the page; the PNG and the MP4
   (with the same music) are made from the same timeline. */
(function () {
  'use strict';

  var D = JSON.parse(document.getElementById('wrapped-data').textContent);
  var W = D.width, H = D.height, FPS = 30;
  var FONT = '"SF Pro Display", system-ui, -apple-system, "Helvetica Neue", Helvetica, Arial, sans-serif';
  var M = 72, CW = W - 2 * M;
  var PACE = D.pace || 1;           // every animation plays this much slower than drawn (scene time = lt / PACE)
  var TR = 0.5 * PACE;              // a colour change takes one beat, at pace

  // ------------------------------------------------------------------ easing
  function clamp(x) { return x < 0 ? 0 : x > 1 ? 1 : x; }
  function lerp(a, b, k) { return a + (b - a) * k; }
  function outExpo(x) { return x >= 1 ? 1 : 1 - Math.pow(2, -10 * x); }
  function outCubic(x) { return 1 - Math.pow(1 - x, 3); }
  function inCubic(x) { return x * x * x; }
  function inOutQuart(x) { return x < 0.5 ? 8 * x * x * x * x : 1 - Math.pow(-2 * x + 2, 4) / 2; }
  function inOutCubic(x) { return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; }
  // overshoots its target, then settles; c is how far
  function outBack(x, c) { c = c == null ? 1.7 : c; return 1 + (c + 1) * Math.pow(x - 1, 3) + c * Math.pow(x - 1, 2); }
  function ph(t, at, dur) { return clamp((t - at) / dur); }
  function mod(a, n) { return ((a % n) + n) % n; }

  // ------------------------------------------------------------------ colour
  function rgb(hex) { var n = parseInt(hex.slice(1), 16); return [n >> 16 & 255, n >> 8 & 255, n & 255]; }
  function css(c) { return 'rgb(' + Math.round(c[0]) + ',' + Math.round(c[1]) + ',' + Math.round(c[2]) + ')'; }
  function mix(a, b, k) { return [lerp(a[0], b[0], k), lerp(a[1], b[1], k), lerp(a[2], b[2], k)]; }
  function lum(c) {
    var v = c.map(function (x) { x /= 255; return x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4); });
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2];
  }
  function contrast(a, b) { var x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); }
  function hue(c) {
    var r = c[0], g = c[1], b = c[2], mx = Math.max(r, g, b), mn = Math.min(r, g, b), d = mx - mn, h;
    if (!d) return 0;
    h = mx === r ? ((g - b) / d) % 6 : mx === g ? (b - r) / d + 2 : (r - g) / d + 4;
    return mod(h * 60, 360);
  }
  function far(a, b) { return Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]) + Math.abs(a[2] - b[2]); }

  // The icon's own colours: its strongest hues (by area and vividness), its dark if it has one, and the colour
  // of its edge. Read from a 48 px copy, in a fixed order, so the same icon always gives the same film.
  function iconColours(img) {
    var n = 48, c = document.createElement('canvas'), px, i, k;
    c.width = c.height = n;
    try {
      var x = c.getContext('2d', {willReadFrequently: true});
      x.drawImage(img, 0, 0, n, n);
      px = x.getImageData(0, 0, n, n).data;
    } catch (e) { return null; }
    var BINS = 24, bins = [], dark = [0, 0, 0, 0], edge = [0, 0, 0, 0], total = 0;
    for (i = 0; i < BINS; i++) bins.push([0, 0, 0, 0, 0]);           // r, g, b (weighted), weight, pixels
    for (i = 0; i < n * n; i++) {
      var r = px[4 * i], g = px[4 * i + 1], b = px[4 * i + 2];
      if (px[4 * i + 3] < 128) continue;
      total++;
      var X = i % n, Y = (i / n) | 0;
      if (X < 2 || Y < 2 || X >= n - 2 || Y >= n - 2) { edge[0] += r; edge[1] += g; edge[2] += b; edge[3]++; }
      var mx = Math.max(r, g, b), mn = Math.min(r, g, b), chroma = (mx - mn) / 255, light = (mx + mn) / 510;
      if (chroma >= 0.2 && light > 0.15 && light < 0.9) {
        var bin = bins[Math.floor(hue([r, g, b]) / (360 / BINS)) % BINS];
        bin[0] += r * chroma; bin[1] += g * chroma; bin[2] += b * chroma; bin[3] += chroma; bin[4]++;
      } else if (light < 0.16) {
        dark[0] += r; dark[1] += g; dark[2] += b; dark[3]++;
      }
    }
    if (!total) return null;
    function around(j) {                         // a bin with its two neighbours: one colour of the icon
      var s = [0, 0, 0, 0, 0];
      for (k = -1; k <= 1; k++) { var q = bins[mod(j + k, BINS)]; for (var z = 0; z < 5; z++) s[z] += q[z]; }
      return s;
    }
    var picks = [], taken = [];
    for (var round = 0; round < 3; round++) {
      var best = -1, bestW = 0;
      for (i = 0; i < BINS; i++) {
        var free = taken.every(function (j) { var dd = Math.abs(i - j); return Math.min(dd, BINS - dd) >= 3; });
        var s = around(i);
        if (free && s[4] >= total * 0.02 && s[3] > bestW) { best = i; bestW = s[3]; }
      }
      if (best < 0) break;
      taken.push(best);
      var m = around(best);
      picks.push([m[0] / m[3], m[1] / m[3], m[2] / m[3]]);
    }
    return {
      colours: picks,
      dark: dark[3] >= total * 0.12 ? [dark[0] / dark[3], dark[1] / dark[3], dark[2] / dark[3]] : null,
      edge: edge[3] ? [edge[0] / edge[3], edge[1] / edge[3], edge[2] / edge[3]] : null
    };
  }

  // The film's palette: a neutral base (cream and ink) and two colours for the fields.
  var CREAM = [242, 237, 226], INK = [21, 19, 15], COL_A, COL_B, EDGE = null;
  var F = {};                        // the four fields: cream, ink, a, b
  function field(bg) {
    var fg = contrast(bg, INK) >= contrast(bg, CREAM) ? INK : CREAM, pop = fg, best = 2.4;
    [COL_A, COL_B].forEach(function (c) {       // on a neutral field, the icon colour that stands out most
      if (far(c, bg) > 24 && contrast(c, bg) > best) { best = contrast(c, bg); pop = c; }
    });
    return {rgb: bg, bg: css(bg), fg: css(fg), fgRgb: fg, pop: css(pop), popRgb: pop,
            quiet: css(mix(fg, bg, 0.34)), faint: css(mix(fg, bg, 0.8)), alt: css(fg === INK ? CREAM : INK)};
  }
  function buildPalette(found) {
    var accent = rgb(D.accent), cols = [];
    if (found) {
      if (found.dark && lum(found.dark) < 0.03) INK = found.dark;
      EDGE = found.edge;
      cols = found.colours.filter(function (c) { return lum(c) > 0.035 && contrast(c, CREAM) > 1.3; });
    }
    if (D.accent_set) cols = [accent].concat(cols.filter(function (c) {
      var d = Math.abs(hue(c) - hue(accent)); return Math.min(d, 360 - d) >= 40;
    }));
    COL_A = cols[0] || accent;
    COL_B = cols[1] || (lum(COL_A) < 0.25 ? mix(COL_A, CREAM, 0.62) : mix(COL_A, INK, 0.55));
    F.cream = field(CREAM); F.ink = field(INK); F.a = field(COL_A); F.b = field(COL_B);
  }

  // ------------------------------------------------------------------ type
  function setFont(ctx, weight, size, track) {
    ctx.font = weight + ' ' + size + 'px ' + FONT;
    if ('letterSpacing' in ctx) ctx.letterSpacing = ((track || 0) * size).toFixed(2) + 'px';
  }
  var MONO = 'ui-monospace, "SF Mono", SFMono-Regular, Menlo, Consolas, monospace';
  function setMono(ctx, weight, size, track) {
    ctx.font = weight + ' ' + size + 'px ' + MONO;
    if ('letterSpacing' in ctx) ctx.letterSpacing = ((track || 0) * size).toFixed(2) + 'px';
  }
  function measure(ctx, s) { return ctx.measureText(s).width; }
  function fit(ctx, s, weight, track, maxW, maxSize) {
    setFont(ctx, weight, maxSize, track);
    var w = measure(ctx, s);
    return w <= maxW ? maxSize : Math.floor(maxSize * maxW / w);
  }
  function wrap(ctx, text, weight, size, track, maxW) {
    setFont(ctx, weight, size, track);
    var lines = [], cur = '';
    String(text || '').split(' ').forEach(function (word) {
      var next = cur ? cur + ' ' + word : word;
      if (cur && measure(ctx, next) > maxW) { lines.push(cur); cur = word; } else { cur = next; }
    });
    if (cur) lines.push(cur);
    return lines;
  }
  // the largest size (down to `min`) at which the text takes at most `max` lines
  function wrapFit(ctx, text, weight, size, track, maxW, max, min) {
    var lines = wrap(ctx, text, weight, size, track, maxW);
    while (lines.length > max && size > min) { size -= 2; lines = wrap(ctx, text, weight, size, track, maxW); }
    return {lines: lines, size: size};
  }

  // A line that rises into place through its own mask. o: {at, dur, size, weight, track, color, align, mono}
  function rise(ctx, s, x, y, o, t) {
    var a = ph(t, o.at, o.dur || 0.5);
    if (!s || a <= 0) return;
    var size = o.size, h = size * 1.36, top = y - size * 1.02;
    ctx.save();
    ctx.beginPath(); ctx.rect(0, top, W, h); ctx.clip();
    (o.mono ? setMono : setFont)(ctx, o.weight || 700, size, o.track || 0);
    ctx.fillStyle = o.color;
    ctx.textAlign = o.align || 'left';
    ctx.fillText(s, x, y + (1 - outExpo(a)) * h);
    ctx.restore();
  }
  function riseLines(ctx, lines, x, y, lh, o, t) {
    lines.forEach(function (s, i) {
      rise(ctx, s, x, y + i * lh, {at: o.at + i * (o.stagger == null ? 0.07 : o.stagger), dur: o.dur, weight: o.weight,
                                   size: o.size, track: o.track, color: o.color, align: o.align}, t);
    });
  }
  // A word that slams in: it lands from larger, dips under its size, and settles.
  function slam(ctx, s, x, y, o, t) {
    var a = ph(t, o.at, o.dur || 0.45);
    if (!s || a <= 0) return;
    var k = outBack(a, 2.2), sc = lerp(o.from || 1.5, 1, k);
    ctx.save();
    ctx.translate(x, y - o.size * 0.36); ctx.scale(sc, sc);
    ctx.globalAlpha = clamp(a * 5);
    setFont(ctx, o.weight || 900, o.size, o.track || 0);
    ctx.fillStyle = o.color;
    ctx.textAlign = o.align || 'left';
    ctx.fillText(s, 0, o.size * 0.36);
    ctx.restore();
  }
  // Letters that jump up one after the other, each past its line and back.
  function chars(ctx, s, x, y, o, t) {
    if (!s || t <= o.at) return;
    var size = o.size, h = size * 1.4, top = y - size * 1.04, step = o.stagger == null ? 0.04 : o.stagger;
    ctx.save();
    ctx.beginPath(); ctx.rect(0, top - size * 0.2, W, h + size * 0.2); ctx.clip();
    setFont(ctx, o.weight || 900, size, o.track || 0);
    ctx.fillStyle = o.color;
    ctx.textAlign = 'left';
    for (var i = 0; i < s.length; i++) {
      var a = ph(t, o.at + i * step, o.dur || 0.5);
      if (a <= 0) break;
      ctx.fillText(s[i], x + measure(ctx, s.slice(0, i)), y + (1 - outBack(a, 1.6)) * h);
    }
    ctx.restore();
  }

  // Numbers: digits sit in fixed cells so a counting number never wobbles; a % is raised and smaller,
  // a unit (min, s) sits small on the line, a × a little smaller, a # leads small and raised.
  function numText(v, c) {
    var d = c.decimals || 0, s = (Math.round(v * Math.pow(10, d)) / Math.pow(10, d)).toFixed(d);
    if (c.group) s = s.replace(/\B(?=(\d{3})+(?!\d))/g, c.group);
    if (c.point) s = s.replace('.', c.point);      // the decimal separator of the film's language
    return s;
  }
  function cellsWidth(ctx, s, cell) {
    var w = 0;
    for (var i = 0; i < s.length; i++) w += /\d/.test(s[i]) ? cell : measure(ctx, s[i]);
    return w;
  }
  function valueLayout(ctx, v, size, weight, track) {
    setFont(ctx, weight, size, track);
    if (v.num == null) return {w: measure(ctx, v.text || '')};
    var L = {cell: 0, pre: 0, preSize: size, preDy: 0, suf: 0, sufSize: size, sufDy: 0, gap: 0, sufText: ''};
    for (var d = 0; d < 10; d++) L.cell = Math.max(L.cell, measure(ctx, String(d)));
    L.digits = cellsWidth(ctx, numText(v.num, v), L.cell);
    if (v.prefix) {
      if (v.prefix === '#') { L.preSize = size * 0.56; L.preDy = -(size - L.preSize) * 0.72; }
      setFont(ctx, weight, L.preSize, track);
      L.pre = measure(ctx, v.prefix) + (v.prefix === '#' ? size * 0.03 : 0);
    }
    if (v.suffix) {
      L.sufText = v.suffix.replace(/^[\s  ]+/, '');
      if (L.sufText === '\u00d7') { L.sufSize = size * 0.66; L.gap = size * 0.02; }           // 14×
      else if (L.sufText !== '%') { L.sufSize = size * 0.36; L.gap = size * 0.07; }
      else if (size >= 90) { L.sufSize = size * 0.5; L.sufDy = -(size - L.sufSize) * 0.72; L.gap = size * 0.03; }
      else { L.sufSize = size * 0.8; L.gap = size * 0.06; }
      setFont(ctx, weight, L.sufSize, 0);
      L.suf = L.gap + measure(ctx, L.sufText);
    }
    L.w = L.pre + L.digits + L.suf;
    return L;
  }
  function fitValue(ctx, v, weight, track, maxW, maxSize) {
    var w = valueLayout(ctx, v, maxSize, weight, track).w;
    return w <= maxW ? maxSize : Math.floor(maxSize * maxW / w);
  }
  // Draws a value ({num, prefix, suffix} or {text}): it rolls up to its number while it lands, with overshoot.
  // o: {at, count, color, weight, track, align}. Returns its width.
  function value(ctx, v, x, y, size, o, t) {
    var weight = o.weight || 900, track = o.track == null ? -0.05 : o.track;
    var L = valueLayout(ctx, v, size, weight, track);
    if (v.num == null) {
      slam(ctx, v.text, x, y, {at: o.at, size: size, weight: weight, track: track, color: o.color, align: o.align,
                               from: 1.3}, t);
      return L.w;
    }
    var a = ph(t, o.at, 0.6);
    if (a <= 0) return L.w;
    var count = outExpo(ph(t, o.at, o.count || 0.7)), cur = v.num * count;
    if (v.prefix === '#') {                       // a position climbs: it counts down to the rank
      var from = Math.min(v.num + 8, Math.pow(10, String(Math.round(v.num)).length) - 1);
      cur = Math.round(lerp(from, v.num, count));
    }
    var left = o.align === 'right' ? x - L.w : o.align === 'center' ? x - L.w / 2 : x;
    var sc = lerp(0.72, 1, outBack(a, 2.4));
    ctx.save();
    ctx.translate(left, y); ctx.scale(sc, sc);
    ctx.globalAlpha = clamp(a * 6);
    ctx.fillStyle = o.color;
    if (v.prefix) {
      setFont(ctx, weight, L.preSize, track);
      ctx.textAlign = 'left';
      ctx.fillText(v.prefix, 0, L.preDy);
    }
    setFont(ctx, weight, size, track);
    var s = numText(cur, v), right = L.pre + L.digits;
    ctx.textAlign = 'center';
    for (var i = s.length - 1; i >= 0; i--) {
      var cw = /\d/.test(s[i]) ? L.cell : measure(ctx, s[i]);
      right -= cw;
      ctx.fillText(s[i], right + cw / 2, 0);
    }
    if (L.sufText) {
      setFont(ctx, weight, L.sufSize, 0);
      ctx.textAlign = 'left';
      ctx.fillText(L.sufText, L.pre + L.digits + L.gap, L.sufDy);
    }
    ctx.restore();
    return L.w;
  }
  // A bar that draws itself from the left.
  function bar(ctx, x, y, w, thick, color, at, dur, t) {
    var a = inOutCubic(ph(t, at, dur || 0.5));
    if (a <= 0) return;
    ctx.fillStyle = color;
    ctx.fillRect(x, y, w * a, thick);
  }

  // ------------------------------------------------------------------ the icon
  var ICON = null, MINI = null;
  // The iOS icon shape, as a superellipse.
  function squircle(ctx, cx, cy, size) {
    var r = size / 2, n = 5, steps = 72;
    ctx.beginPath();
    for (var i = 0; i <= steps; i++) {
      var a = i / steps * Math.PI * 2, ca = Math.cos(a), sa = Math.sin(a);
      var x = cx + r * Math.sign(ca) * Math.pow(Math.abs(ca), 2 / n);
      var y = cy + r * Math.sign(sa) * Math.pow(Math.abs(sa), 2 / n);
      if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y);
    }
    ctx.closePath();
  }
  // the size at which a squircle centred on (cx, cy) covers the whole frame
  function squircleCover(cx, cy) {
    var dx = Math.max(cx, W - cx), dy = Math.max(cy, H - cy);
    return 2 * Math.pow(Math.pow(dx, 5) + Math.pow(dy, 5), 1 / 5) + 4;
  }
  function initial() { return (String(D.intro.app || 'A').trim()[0] || 'A').toUpperCase(); }
  // The app icon on a field `f`; without an icon, the app's initial in a squircle.
  function icon(ctx, cx, cy, size, rot, f) {
    if (size <= 0) return;
    ctx.save();
    ctx.translate(cx, cy); ctx.rotate(rot || 0);
    squircle(ctx, 0, 0, size);
    if (ICON) {
      ctx.save(); ctx.clip();
      ctx.imageSmoothingQuality = 'high';
      ctx.drawImage(ICON, -size / 2, -size / 2, size, size);
      ctx.restore();
      if (EDGE && far(EDGE, f.rgb) < 90) {        // an icon the colour of the field gets an outline
        ctx.lineWidth = Math.max(2, size * 0.014); ctx.strokeStyle = f.fg; ctx.stroke();
      }
    } else {
      ctx.fillStyle = f.pop === f.fg ? f.fg : f.pop; ctx.fill();
      setFont(ctx, 900, size * 0.6, 0);
      ctx.fillStyle = f.bg; ctx.textAlign = 'center';
      ctx.fillText(initial(), 0, size * 0.21);
    }
    ctx.restore();
  }
  function makeMini() {
    if (!ICON) return;
    MINI = document.createElement('canvas');
    MINI.width = MINI.height = 144;
    var x = MINI.getContext('2d');
    squircle(x, 72, 72, 144); x.clip();
    x.imageSmoothingQuality = 'high';
    x.drawImage(ICON, 0, 0, 144, 144);
  }
  function mini(ctx, cx, cy, size, f) {
    if (size <= 0.5) return;
    if (MINI) { ctx.drawImage(MINI, cx - size / 2, cy - size / 2, size, size); return; }
    squircle(ctx, cx, cy, size);
    ctx.fillStyle = f.fg; ctx.fill();
  }

  // ------------------------------------------------------------------ what every scene carries
  // The folio: icon and app name, the period, the repo link; `o.note` is a quiet line about the data's dates.
  function chrome(ctx, f, o) {
    o = o || {};
    ctx.globalAlpha = 1;
    mini(ctx, M + 24, 112, 48, f);
    setFont(ctx, 800, 24, 0.1);
    ctx.fillStyle = f.fg;
    // name and period both on the left: the top right stays free for the page's play and sound buttons
    var name = D.folio.left.toUpperCase(), when = D.folio.right.toUpperCase(), x = M + 64 + measure(ctx, name) + 22;
    ctx.textAlign = 'left'; ctx.fillText(name, M + 64, 121);
    if (x + measure(ctx, when) <= W - M - 150) { ctx.fillStyle = f.quiet; ctx.fillText(when, x, 121); }
    setFont(ctx, 600, 24, 0.01);
    ctx.fillStyle = o.bottom || f.quiet;
    ctx.textAlign = 'left'; ctx.fillText(D.repo, M, H - 84);
    if (o.note) {
      var room = CW - measure(ctx, D.repo) - 40;
      if (measure(ctx, o.note) <= room) {
        ctx.textAlign = 'right'; ctx.fillText(o.note, W - M, H - 84);
      } else {
        var lines = wrap(ctx, o.note, 600, 24, 0.01, CW);
        lines.forEach(function (s, i) { ctx.fillText(s, M, H - 84 - 44 - (lines.length - 1 - i) * 32); });
      }
    }
  }
  // The small label that opens a scene: a square, then capitals.
  function label(ctx, s, f, at, t) {
    if (!s) return;
    var a = outExpo(ph(t, at, 0.4));
    if (a <= 0) return;
    var text = s.toUpperCase(), size = fit(ctx, text, 800, 0.1, CW - 36, 28);
    ctx.fillStyle = f.pop;
    ctx.fillRect(M, 262 - 21, 22 * a, 22);
    rise(ctx, text, M + 36, 262, {at: at + 0.05, size: size, weight: 800, track: 0.1, color: f.fg}, t);
  }

  // ------------------------------------------------------------------ scenes
  // Cold open: the icon pops, takes its place, and the title lands under it.
  var OPEN_ICON = {x: M + 180, y: 360, size: 360};
  function open(ctx, t, s) {
    var f = s.f, d = D.intro;
    var k = outBack(ph(t, 0, 0.5), 2.4), m = inOutQuart(ph(t, 0.55, 0.5));
    icon(ctx, lerp(W / 2, OPEN_ICON.x, m), lerp(H * 0.45, OPEN_ICON.y, m),
         lerp(640, OPEN_ICON.size, m) * lerp(0.8, 1, k), (1 - k) * -0.16, f);
    var gs = fit(ctx, d.big, 900, -0.05, CW, 430), ts = Math.min(fit(ctx, d.top, 900, -0.04, CW, 190),
                                                               fit(ctx, d.title, 900, -0.04, CW, 190));
    var dates = wrap(ctx, d.dates, 600, 30, 0, CW);
    var by = H - 300 - (dates.length - 1) * 40, ty = by - gs * 0.74 - 56;
    chars(ctx, d.top, M - ts * 0.02, ty - ts * 0.96, {at: 0.8, size: ts, track: -0.04, color: f.fg}, t);
    chars(ctx, d.title, M - ts * 0.02, ty, {at: 0.9, size: ts, track: -0.04, color: f.fg}, t);
    var ns = fit(ctx, d.app, 900, -0.03, CW, 104);
    rise(ctx, d.app, M, OPEN_ICON.y + OPEN_ICON.size / 2 + 44 + ns * 0.8, {at: 0.75, size: ns, weight: 900,
                                                                         track: -0.03, color: f.fg}, t);
    setFont(ctx, 900, gs, -0.05);
    for (var i = 0; i < d.big.length; i++) {
      var gx = M - gs * 0.03 + measure(ctx, d.big.slice(0, i));
      slam(ctx, d.big[i], gx, by, {at: 1.05 + i * 0.07, size: gs, track: -0.05, color: f.pop, from: 1.7}, t);
      setFont(ctx, 900, gs, -0.05);
    }
    riseLines(ctx, dates, M, by + 84, 40, {at: 1.5, size: 30, weight: 600, color: f.quiet}, t);
  }

  // Headline: a short line, then the number rolls up; the name it leads to lands at the foot of the frame.
  function headline(ctx, t, s) {
    var f = s.f, h = s.data;
    chrome(ctx, f, {note: h.window});
    label(ctx, h.tease || '', f, 0.15, t);
    var size = fitValue(ctx, h.value, 900, -0.05, CW, 600);
    var text = wrapFit(ctx, h.text, 700, 68, -0.015, CW, 3, 48), lh = text.size * 1.2;
    var block = size * 0.72 + 70 + text.lines.length * lh;
    var y = (h.name ? 350 : Math.max(350, (H - block) / 2 - 40)) + size * 0.72;
    value(ctx, h.value, M - size * 0.04, y, size, {at: 0.6, color: f.fg}, t);
    y += 70 + text.size * 0.8;
    riseLines(ctx, text.lines, M, y, lh, {at: 1.0, size: text.size, weight: 700, track: -0.015, color: f.fg}, t);
    if (!h.name) return;
    y = Math.max(y + (text.lines.length - 1) * lh + 80, H - 540);    // the name sits at the foot of the frame
    bar(ctx, M, y, CW, 8, f.fg, 1.25, 0.4, t);
    rise(ctx, h.label, M, y + 72, {at: 1.35, size: 32, weight: 600, color: f.fg}, t);
    var ns = fit(ctx, h.name, 900, -0.04, CW, 190);
    slam(ctx, h.name, M - ns * 0.03, y + 96 + ns * 0.76, {at: 1.55, size: ns, track: -0.04, color: f.fg}, t);
  }

  // Monotone cubic through the points (no overshoot: the curve never shows a value the data does not have).
  function monotone(px) {
    var n = px.length, d = [], m = [], i;
    for (i = 0; i < n - 1; i++) d.push((px[i + 1][1] - px[i][1]) / ((px[i + 1][0] - px[i][0]) || 1));
    m[0] = d[0]; m[n - 1] = d[n - 2];
    for (i = 1; i < n - 1; i++) m[i] = d[i - 1] * d[i] <= 0 ? 0 : (d[i - 1] + d[i]) / 2;
    for (i = 0; i < n - 1; i++) {
      if (d[i] === 0) { m[i] = 0; m[i + 1] = 0; continue; }
      var a = m[i] / d[i], b = m[i + 1] / d[i], s = a * a + b * b;
      if (s > 9) { var k = 3 / Math.sqrt(s); m[i] = k * a * d[i]; m[i + 1] = k * b * d[i]; }
    }
    return m;
  }
  function tracePath(ctx, px, m) {
    for (var i = 0; i < px.length - 1; i++) {
      var h = px[i + 1][0] - px[i][0];
      ctx.bezierCurveTo(px[i][0] + h / 3, px[i][1] + m[i] * h / 3,
                        px[i + 1][0] - h / 3, px[i + 1][1] - m[i + 1] * h / 3, px[i + 1][0], px[i + 1][1]);
    }
  }
  // Best month: the year as a skyline that draws itself across the frame, the month in the other neutral.
  function month(ctx, t, s) {
    var f = s.f, g = D.growth, best = g.best, base = H - 210, top = base - 640;
    chrome(ctx, f);
    label(ctx, best ? best.label : g.title, f, 0.2, t);
    var px = g.points.map(function (p) { return [p[0] * W, base - p[1] / 100 * (base - top)]; });
    var slopes = monotone(px), reach = W * inOutCubic(ph(t, 0.2, 0.8));
    function skyline() {
      ctx.beginPath();
      ctx.moveTo(0, H); ctx.lineTo(0, px[0][1]); ctx.lineTo(px[0][0], px[0][1]);
      tracePath(ctx, px, slopes);
      ctx.lineTo(W, px[px.length - 1][1]); ctx.lineTo(W, H); ctx.closePath();
    }
    if (reach > 0) {
      ctx.save();
      ctx.beginPath(); ctx.rect(0, 0, reach, H); ctx.clip();
      skyline(); ctx.fillStyle = f.fg; ctx.fill();
      if (best) {
        var bk = inOutQuart(ph(t, 0.9, 0.4));
        if (bk > 0) {
          ctx.save();
          skyline(); ctx.clip();
          ctx.fillStyle = f.alt;
          ctx.fillRect(best.x0 * W, H - (H - top + 20) * bk, (best.x1 - best.x0) * W, H);
          ctx.restore();
        }
      }
      setFont(ctx, 700, 24, 0.04);
      g.ticks.forEach(function (tk) {
        if (tk.x * W > W - 90) return;
        var inBest = best && tk.x >= best.x0 - 0.001 && tk.x < best.x1 && t > 1.1;
        ctx.fillStyle = inBest ? f.fg : f.bg;
        ctx.textAlign = 'left';
        ctx.fillText(tk.label.toUpperCase(), Math.min(tk.x * W + 10, W - 60), base + 62);
      });
      setFont(ctx, 600, 24, 0.01);
      ctx.fillStyle = f.bg; ctx.textAlign = 'left';
      ctx.fillText(D.repo, M, H - 84);
      ctx.restore();
    }
    var y = 262;
    if (best) {
      var ns = fit(ctx, best.name, 900, -0.045, CW, 230);
      y += 80 + ns * 0.76;
      chars(ctx, best.name, M - ns * 0.03, y, {at: 0.85, size: ns, track: -0.045, color: f.fg}, t);
    }
    var block = best || g.stat, size = fitValue(ctx, block.value, 900, -0.05, CW, best ? 360 : 480);
    y += 96 + size * 0.72;
    value(ctx, block.value, M - size * 0.04, y, size, {at: best ? 1.3 : 1.0, color: f.fg}, t);
    var text = wrapFit(ctx, block.text, 700, 60, -0.01, CW, 2, 44);
    riseLines(ctx, text.lines, M, y + 50 + text.size * 0.8, text.size * 1.2,
              {at: best ? 1.6 : 1.35, size: text.size, weight: 700, track: -0.01, color: f.fg}, t);
  }

  // Day one: the number as large as the frame takes, its unit and the sentence under it, and one band per minute
  // rising from the bottom of the frame like a level, with the counter.
  var DAY_ONE = {x: W / 2, y: 700};
  // when the i-th of n marks shows, so that marks and the counter of value() (at, count) move together
  function markAt(i, n, at, count) { return at + count * -Math.log2(1 - (i + 0.5) / n) / 10; }
  function unitOf(v) { return (v.suffix || '').replace(/^[\s  ]+/, ''); }
  function dayOne(ctx, t, s) {
    var f = s.f, d = s.data, v = d.value, band = second(f), n = Math.min(240, Math.max(0, Math.round(v.num || 0))), i, shown = 0;
    var zone = 560, unit = n ? Math.min(H / 60, zone / n) : 0, gap = Math.min(9, unit * 0.28);
    ctx.fillStyle = css(band);
    for (i = 0; i < n; i++) {
      var g = outCubic(ph(t, markAt(i, n, 0.6, 1.0), 0.3));
      if (g <= 0) continue;
      shown++;
      ctx.fillRect(i % 2 ? W * (1 - g) : 0, H - (i + 1) * unit + gap, W * g, unit - gap);
    }
    chrome(ctx, f, shown * unit > 110 ? {bottom: onColour(band)} : null);
    label(ctx, d.label, f, 0.15, t);
    var text = wrapFit(ctx, d.text, 700, 60, -0.01, CW, 3, 42), tl = text.size * 1.2, word = unitOf(v);
    var floor = H - n * unit - 70, ty = floor - (text.lines.length - 1) * tl, us = word ? 160 : 0;
    var uy = ty - text.size - 50, room = uy - us * 0.78 - 40 - (262 + 60);
    var num = v.num == null ? v : {num: v.num, prefix: v.prefix, suffix: '', decimals: v.decimals, point: v.point};
    var size = Math.min(fitValue(ctx, num, 900, -0.05, CW, 800), Math.floor(room / 0.72));
    value(ctx, num, M - size * 0.04, uy - us * 0.78 - 40, size, {at: 0.6, count: 1.0, color: f.fg}, t);
    if (word) slam(ctx, word, M - 6, uy, {at: 1.35, size: us, track: -0.04, color: f.fg, from: 1.3}, t);
    riseLines(ctx, text.lines, M, ty, tl, {at: 1.6, size: text.size, weight: 700, track: -0.01, color: f.fg}, t);
  }

  // Search rank: the term is typed, the results line up under it, the app takes its row; then the position.
  function rank(ctx, t, s) {
    var f = s.f, d = s.data, y = 262, n = Math.round(d.value.num || 0);
    chrome(ctx, f);
    label(ctx, d.label, f, 0.15, t);
    if (d.term) {
      var term = '\u201c' + d.term + '\u201d', ts = fit(ctx, term, 800, -0.02, CW - 30, 104);
      var per = Math.min(0.045, 0.6 / term.length), typed = Math.floor(clamp((t - 0.3) / (per * term.length)) * term.length);
      y += 120 + ts * 0.5;
      setFont(ctx, 800, ts, -0.02);
      ctx.fillStyle = f.fg; ctx.textAlign = 'left';
      var shown = term.slice(0, typed);
      ctx.fillText(shown, M, y);
      var blink = typed < term.length || Math.floor(t * 2.5) % 2 === 0;
      if (t > 0.2 && blink) ctx.fillRect(M + measure(ctx, shown) + 8, y - ts * 0.78, 12, ts * 0.96);
      bar(ctx, M, y + 44, CW, 8, f.fg, 0.15, 0.45, t);
      y += 52;
    }
    if (d.value.prefix === '#' && n >= 1) {
      var rows = Math.min(n, 5), rh = 100, gap = 12;
      y += 40;
      for (var i = 0; i < rows; i++) {
        var place = n - rows + 1 + i, mine = i === rows - 1, at = 0.95 + i * (0.3 / rows) + (mine ? 0.1 : 0);
        var g = mine ? outBack(ph(t, at, 0.4), 1.2) : inOutCubic(ph(t, at, 0.35)), ry = y + i * (rh + gap);
        if (g <= 0) continue;
        ctx.fillStyle = mine ? f.fg : f.faint;
        ctx.fillRect(M, ry, CW * Math.min(g, 1), rh);
        if (g < 0.9) continue;
        setFont(ctx, 900, 50, -0.02);
        ctx.fillStyle = mine ? f.bg : f.quiet; ctx.textAlign = 'left';
        ctx.fillText(String(place), M + 28, ry + rh / 2 + 18);
        if (mine) {
          mini(ctx, M + 150, ry + rh / 2, 68 * Math.min(1.15, g), {fg: f.bg});
          setFont(ctx, 800, fit(ctx, D.intro.app, 800, -0.02, CW - 240, 48), -0.02);
          ctx.fillText(D.intro.app, M + 206, ry + rh / 2 + 17);
        }
      }
      y += rows * (rh + gap) - gap;
    }
    var text = wrapFit(ctx, d.text, 700, 58, -0.01, CW, 3, 42), lh = text.size * 1.2;
    var ty = H - 230 - (text.lines.length - 1) * lh;
    var size = Math.min(fitValue(ctx, d.value, 900, -0.05, CW, 660), Math.floor((ty - text.size - 50 - y - 70) / 0.72));
    value(ctx, d.value, M - size * 0.02, ty - text.size - 50, size, {at: 1.4, count: 0.5, color: f.fg}, t);
    riseLines(ctx, text.lines, M, ty, lh, {at: 1.7, size: text.size, weight: 700, track: -0.01, color: f.fg}, t);
  }

  // ------------------------------------------------------------------ small helpers of the new scenes
  function sentences(text) {
    return (String(text || '').match(/[^.!?…]+[.!?…]*/g) || []).map(function (x) { return x.trim(); }).filter(Boolean);
  }
  // the largest size (down to `min`) at which the text takes at most `max` lines and no word is wider than the line
  function fitLines(ctx, text, weight, track, maxW, max, size, min) {
    for (;; size -= 4) {
      var lines = wrap(ctx, text, weight, size, track, maxW), wide = 0;
      for (var i = 0; i < lines.length; i++) wide = Math.max(wide, measure(ctx, lines[i]));
      var ok = lines.length <= max && wide <= maxW;
      if (ok || size - 4 < min) return {lines: lines, size: size, ok: ok};
    }
  }
  var REGIONS = null;
  function country(code) {                          // a country code, named in the film's language
    try {
      REGIONS = REGIONS || new Intl.DisplayNames([D.lang], {type: 'region'});
      return REGIONS.of(code) || code;
    } catch (e) { return code; }
  }
  function starPath(ctx, cx, cy, r) {
    ctx.beginPath();
    for (var i = 0; i < 10; i++) {
      var a = -Math.PI / 2 + i * Math.PI / 5, q = i % 2 ? r * 0.42 : r;
      if (i) ctx.lineTo(cx + Math.cos(a) * q, cy + Math.sin(a) * q); else ctx.moveTo(cx + Math.cos(a) * q, cy + Math.sin(a) * q);
    }
    ctx.closePath();
  }

  // The takeoff: the months as bars, flat for the quiet ones; then the best month shoots up, past its height.
  function takeoff(ctx, t, s) {
    var f = s.f, d = s.data, months = d.months || [], n = months.length, best = -1, max = 0;
    months.forEach(function (m, i) { max = Math.max(max, m.share); if (m.best) best = i; });
    chrome(ctx, f);
    label(ctx, d.label, f, 0.1, t);
    var parts = sentences(d.head), two = parts.length === 2, hs = 150, y = 262 + 60;
    if (two) parts.forEach(function (p) { hs = Math.min(hs, fit(ctx, p, 900, -0.045, CW, 150)); });
    if (!two || hs < 76) { var hw = wrapFit(ctx, d.head, 900, 120, -0.045, CW, 3, 64); parts = hw.lines; hs = hw.size; two = false; }
    parts.forEach(function (p, i) {
      y += hs * (i ? 1.0 : 0.86);
      slam(ctx, p, M - hs * 0.02, y, {at: two && i ? 1.0 : 0.25 + i * 0.1, size: hs, track: -0.045, color: f.fg, from: 1.25}, t);
    });
    // the number, with its line beside it when that takes three lines at most, else under it (and smaller)
    var size = fitValue(ctx, d.value, 900, -0.05, CW, 300), room = CW - valueLayout(ctx, d.value, size, 900, -0.05).w - 40;
    var side = wrapFit(ctx, d.text, 700, 54, -0.01, Math.max(room, 100), 3, 40), sl = side.size * 1.18;
    var beside = side.lines.length <= 3 && room > 320;
    if (!beside) { size = Math.min(size, 250); side = wrapFit(ctx, d.text, 700, 50, -0.01, CW, 2, 36); sl = side.size * 1.18; }
    var base = beside ? 1190 : 1110, top = Math.max(y + 130, beside ? 720 : 690), gap = n > 12 ? 6 : 12;
    var bw = n ? (CW - (n - 1) * gap) / n : 0, ls = 26;
    months.forEach(function (m) { ls = Math.min(ls, fit(ctx, m.label.toUpperCase(), 700, 0.04, bw - 2, 26)); });
    months.forEach(function (m, i) {
      var x = M + i * (bw + gap), late = best >= 0 && i >= best;
      var at = late ? 1.0 + (i - best) * 0.16 : 0.4 + i * 0.045, a = ph(t, at, late ? 0.6 : 0.3);
      if (a <= 0) return;
      var hgt = Math.max(10, (max ? m.share / max : 0) * (base - top)) * (late ? outBack(a, m.best ? 2.4 : 1.3) : outCubic(a));
      ctx.fillStyle = m.best ? f.fg : f.quiet;
      ctx.fillRect(x, base - hgt, bw, hgt);
      if (ls < 13 && i % 2 && !m.best) return;
      setFont(ctx, m.best ? 900 : 700, Math.max(ls, 13), 0);
      ctx.textAlign = 'center';
      ctx.fillText(m.label.toUpperCase(), x + bw / 2, base + 46);
    });
    var vy = base + 126 + size * 0.72, w = value(ctx, d.value, M - size * 0.04, vy, size, {at: 1.35, color: f.fg}, t);
    if (beside) {
      riseLines(ctx, side.lines, M + w + 40, vy - (side.lines.length - 1) * sl, sl,
                {at: 1.65, size: side.size, weight: 700, track: -0.01, color: f.fg}, t);
    } else {
      riseLines(ctx, side.lines, M, vy + 34 + side.size * 0.8, sl, {at: 1.65, size: side.size, weight: 700, track: -0.01, color: f.fg}, t);
      vy += 34 + side.lines.length * sl;
    }
    if (d.then) {
      var th = wrapFit(ctx, d.then, 600, 36, 0, CW, 2, 28);
      bar(ctx, M, vy + 62, CW, 4, f.fg, 2.0, 0.4, t);
      riseLines(ctx, th.lines, M, vy + 62 + 34 + th.size, th.size * 1.3, {at: 2.1, size: th.size, weight: 600, color: f.fg}, t);
    }
  }

  // a colour for a second shape on the field `f`: far from the field and from its text
  function second(f) {
    var c = [f.popRgb, f.fgRgb === INK ? CREAM : INK, COL_A, COL_B];
    for (var i = 0; i < c.length; i++) if (far(c[i], f.rgb) > 90 && far(c[i], f.fgRgb) > 90) return c[i];
    return mix(f.fgRgb, f.rgb, 0.45);
  }
  function onColour(c) { return css(contrast(c, INK) >= contrast(c, CREAM) ? INK : CREAM); }

  // the colour of a full-bleed shape on the field `f`, under type in the field's text colour
  function shapeColour(f) {
    var c = [f.fgRgb === INK ? CREAM : INK, f.popRgb, COL_A, COL_B];
    for (var i = 0; i < c.length; i++) if (far(c[i], f.rgb) > 90 && contrast(c[i], f.fgRgb) >= 3) return css(c[i]);
    return css(mix(f.rgb, f.fgRgb === INK ? CREAM : INK, 0.5));
  }
  // The biggest day, on day one's grammar: as many full-height columns as the day was worth rise edge to edge
  // while the number counts; then they close up and sink into one block that fills the frame's lower part, and
  // the date lands on it.
  function peak(ctx, t, s) {
    var f = s.f, d = s.data, n = Math.min(60, Math.max(1, Math.round(d.value.num || 1))), i;
    var size = fitValue(ctx, d.value, 900, -0.05, CW, 620), vy = 262 + 96 + size * 0.72, top = Math.max(vy + 110, 900);
    var merge = inOutQuart(ph(t, 1.25, 0.5)), pitch = W / n, gap = Math.min(16, pitch * 0.22) * (1 - merge);
    ctx.fillStyle = shapeColour(f);
    for (i = 0; i < n; i++) {
      var g = outCubic(ph(t, markAt(i, n, 0.5, 0.8), 0.3));
      if (g <= 0) continue;
      var y = lerp(H * (1 - g), top, merge);
      ctx.fillRect(i * pitch + gap / 2, y, pitch - gap + (merge > 0 ? 1 : 0), H - y);
    }
    chrome(ctx, f, merge > 0.5 ? {bottom: f.fg} : null);
    label(ctx, d.label, f, 0.1, t);
    value(ctx, d.value, M - size * 0.04, vy, size, {at: 0.5, count: 0.8, color: f.fg}, t);
    var ns = fit(ctx, d.name, 900, -0.05, CW, 330), ny = top + 100 + ns * 0.76;
    slam(ctx, d.name, M - ns * 0.03, ny, {at: 1.65, size: ns, track: -0.05, color: f.fg, from: 1.35}, t);
    var text = wrapFit(ctx, d.text, 700, 68, -0.01, CW, 3, 44), tl = text.size * 1.2;
    var ty = Math.max(ny + 110 + text.size * 0.8, H - 230 - (text.lines.length - 1) * tl - 120);
    riseLines(ctx, text.lines, M, ty, tl, {at: 1.95, size: text.size, weight: 700, track: -0.01, color: f.fg}, t);
  }

  // The top referrer: its name, as large as the frame takes, and what it does; under a rule, the share of new
  // users that come from links in other apps (all of them: the name is the first of those, not the whole share).
  function referrer(ctx, t, s) {
    var f = s.f, h = s.data;
    chrome(ctx, f, {note: h.window});
    label(ctx, h.label, f, 0.1, t);
    var ns = fit(ctx, h.name, 900, -0.05, CW, 330), y = 262 + 84 + ns * 0.76;
    chars(ctx, h.name, M - ns * 0.03, y, {at: 0.25, size: ns, track: -0.05, color: f.fg, stagger: 0.05}, t);
    var hook = fitLines(ctx, h.hook, 800, -0.03, CW, 2, 104, 56), hl = hook.size * 1.08;
    y += 36 + hook.size * 0.86;
    riseLines(ctx, hook.lines, M, y, hl, {at: 0.8, size: hook.size, weight: 800, track: -0.03, color: f.fg}, t);
    y += (hook.lines.length - 1) * hl;
    var text = wrapFit(ctx, h.text, 700, 58, -0.01, CW, 3, 42), tl = text.size * 1.2;
    var ty = H - 250 - (text.lines.length - 1) * tl;
    var size = Math.min(fitValue(ctx, h.value, 900, -0.05, CW, 380), Math.floor((ty - text.size - 46 - y - 240) / 0.72));
    var vy = ty - text.size - 46, ry = vy - size * 0.72 - 128;
    bar(ctx, M, ry, CW, 8, f.fg, 1.25, 0.4, t);
    if (h.tease) {
      var tease = h.tease.toUpperCase();
      rise(ctx, tease, M, ry + 66, {at: 1.35, size: fit(ctx, tease, 800, 0.1, CW, 28), weight: 800, track: 0.1, color: f.fg}, t);
    }
    value(ctx, h.value, M - size * 0.04, vy, size, {at: 1.5, color: f.fg}, t);
    riseLines(ctx, text.lines, M, ty, tl, {at: 1.8, size: text.size, weight: 700, track: -0.01, color: f.fg}, t);
  }

  // The world: how many countries (one dot each), then the first ones as a ranked list; the best search rank,
  // when there is one, is the last line.
  function world(ctx, t, s) {
    var f = s.f, d = s.data, rows = (d.top || []).slice(0, 5), n = rows.length, y = 262, i;
    chrome(ctx, f);
    label(ctx, d.label, f, 0.1, t);
    if (d.text && d.count) {
      var v = {num: d.count, prefix: '', suffix: '', decimals: 0};
      var size = fitValue(ctx, v, 900, -0.05, CW * 0.62, 400), dh = size * 0.72;
      y += 76 + dh;
      var w = value(ctx, v, M - size * 0.04, y, size, {at: 0.3, count: 0.9, color: f.fg}, t);
      var rw = CW - w - 56, dots = Math.min(d.count, 240), cols = dots > 120 ? 16 : 10, lines = Math.ceil(dots / cols);
      if (rw > 200) {
        var pitch = Math.min(rw / cols, dh / lines), shown = Math.round(dots * outExpo(ph(t, 0.3, 0.9)));
        ctx.fillStyle = f.fg;
        for (i = 0; i < shown; i++) {
          ctx.beginPath();
          ctx.arc(W - M - (cols - 0.5 - i % cols) * pitch, y - dh + (Math.floor(i / cols) + 0.5) * pitch, pitch * 0.3, 0, Math.PI * 2);
          ctx.fill();
        }
      }
      var text = wrapFit(ctx, d.text, 700, 60, -0.01, CW, 2, 44);
      y += 44 + text.size * 0.8;
      riseLines(ctx, text.lines, M, y, text.size * 1.2, {at: 0.75, size: text.size, weight: 700, track: -0.01, color: f.fg}, t);
      y += (text.lines.length - 1) * text.size * 1.2;
    }
    var rk = s.rank, tail = null;
    if (rk) tail = wrapFit(ctx, (rk.value.prefix || '') + numText(rk.value.num || 0, rk.value) + ' ' + rk.text, 600, 36, 0, CW, 2, 28);
    var top = y + (y > 262 ? 96 : 110), bottom = H - 190 - (tail ? tail.lines.length * tail.size * 1.3 + 70 : 0);
    var rh = n ? Math.min(d.text && d.count ? 190 : 250, (bottom - top) / n) : 0, rs = Math.min(112, rh * 0.52);
    for (i = 0; i < n; i++) {
      var ry = top + i * rh, at = 1.1 + i * 0.2, by = ry + rh * 0.5 + rs * 0.36;
      bar(ctx, M, ry, CW, 4, f.fg, at, 0.35, t);
      var vw = valueLayout(ctx, rows[i].value, rs, 900, -0.04).w, name = country(rows[i].code);
      rise(ctx, String(i + 1), M, by, {at: at + 0.05, size: rs, weight: 900, track: -0.04, color: f.quiet}, t);
      var nx = M + rs * 0.86, nsz = fit(ctx, name, 900, -0.035, CW - rs * 0.86 - vw - 36, rs);
      rise(ctx, name, nx, by - (rs - nsz) * 0.3, {at: at + 0.1, size: nsz, weight: 900, track: -0.035, color: f.fg}, t);
      value(ctx, rows[i].value, W - M, by, rs, {at: at + 0.15, count: 0.5, color: f.fg, track: -0.04, align: 'right'}, t);
    }
    if (n) bar(ctx, M, top + n * rh, CW, 4, f.fg, 1.1 + n * 0.2, 0.35, t);
    if (tail) riseLines(ctx, tail.lines, M, H - 190 - (tail.lines.length - 1) * tail.size * 1.3, tail.size * 1.3,
                        {at: 1.3 + n * 0.2, size: tail.size, weight: 600, color: f.fg}, t);
  }

  // The rating: five drawn stars fill, the average counts up; then a review's title types itself out.
  function rating(ctx, t, s) {
    var f = s.f, d = s.data, q = d.quote, has = d.value && d.value.num != null, y = 262, i;
    chrome(ctx, f);
    label(ctx, d.label, f, 0.1, t);
    var qa = has ? 1.5 : 0.4;
    if (has) {
      var r = q ? 80 : 88, pitch = (CW - 2 * r) / 4, cy = y + 76 + r;
      for (i = 0; i < 5; i++) {
        var a = outBack(ph(t, 0.25 + i * 0.08, 0.4), 2.2), cx = M + r + i * pitch;
        if (a <= 0) continue;
        starPath(ctx, cx, cy, r * a);
        ctx.fillStyle = f.faint; ctx.fill();
        var fill = clamp((d.stars || d.value.num) - i) * inOutCubic(ph(t, 0.65 + i * 0.1, 0.3));
        if (fill <= 0) continue;
        ctx.save();
        ctx.beginPath(); ctx.rect(cx - r, cy - r, 2 * r * fill, 2 * r); ctx.clip();
        starPath(ctx, cx, cy, r * a);
        ctx.fillStyle = f.fg; ctx.fill();
        ctx.restore();
      }
      var size = fitValue(ctx, d.value, 900, -0.05, CW, q ? 380 : 520);
      y = cy + r + (q ? 64 : 130) + size * 0.72;
      value(ctx, d.value, M - size * 0.04, y, size, {at: 0.9, count: 0.7, color: f.fg}, t);
      var text = wrapFit(ctx, d.text, 700, 56, -0.01, CW, 2, 40);
      y += 46 + (d.value.point === ',' ? size * 0.1 : 0) + text.size * 0.8;       // a comma hangs under the line
      riseLines(ctx, text.lines, M, y, text.size * 1.2, {at: 1.2, size: text.size, weight: 700, track: -0.01, color: f.fg}, t);
      y += (text.lines.length - 1) * text.size * 1.2 + 84;
      if (q) bar(ctx, M, y, CW, 8, f.fg, qa - 0.15, 0.4, t);
    } else {
      y += 150;
    }
    if (!q || !q.text) return;
    var open = D.lang === 'fr' ? '« ' : '“', close = D.lang === 'fr' ? ' »' : '”';
    var said = wrapFit(ctx, open + q.text + close, 800, has ? 116 : 168, -0.025, CW, has ? 4 : 6, 56), ql = said.size * 1.12;
    var total = said.lines.join(' ').length, typed = Math.floor(clamp((t - qa) / Math.min(0.9, total * 0.035)) * total), done = 0;
    y += 50 + said.size * 0.82;
    setFont(ctx, 800, said.size, -0.025);
    ctx.fillStyle = f.fg; ctx.textAlign = 'left';
    for (i = 0; i < said.lines.length && t > qa; i++) {
      var line = said.lines[i], part = line.slice(0, Math.max(0, typed - done)), ly = y + i * ql;
      if (part) ctx.fillText(part, M - (i === 0 && open.length === 1 ? said.size * 0.04 : 0), ly);
      if (typed < total && typed - done >= 0 && typed - done <= line.length) {
        ctx.fillRect(M + measure(ctx, part) + 6, ly - said.size * 0.78, 10, said.size * 0.96);
      }
      done += line.length + 1;
    }
    var by = '— ' + (d.by || '') + (q.country ? (d.by ? ', ' : '') + country(q.country) : '');
    rise(ctx, by, M, y + (said.lines.length - 1) * ql + 86, {at: qa + 1.0, size: fit(ctx, by, 600, 0, CW, 34), weight: 600, color: f.fg}, t);
  }

  // One emblem per personality, a set of ten: large flat shapes in two colours (c.a the text's, c.b a second one), in a
  // box w x h whose corner is (0, 0); each has its own entrance. a: the entrance (0..1); t: the scene's time.
  var EMBLEM = {
    rocket: function (ctx, w, h, c, a, t, oy) {     // a launch: two bands run along the ground, turn up, leave the frame
      var top = -oy - 260, len = 2 * (w + h + oy);
      [[c.a, 150, 0, 0], [c.b, 74, 150, 0.16]].forEach(function (band) {
        var k = inOutCubic(clamp((a - band[3]) / (1 - band[3])));
        if (k <= 0) return;
        var yb = h - 190 + band[2], xe = w * 0.74 + band[2];
        ctx.strokeStyle = band[0]; ctx.lineWidth = band[1]; ctx.lineCap = 'butt';
        ctx.setLineDash([len * k, len * 2]);
        ctx.beginPath(); ctx.moveTo(-M - 20, yb); ctx.bezierCurveTo(w * 0.5, yb, xe, h * 0.62, xe, top); ctx.stroke();
        ctx.setLineDash([]);
      });
    },
    ai_pick: function (ctx, w, h, c, a, t) {        // eight equal discs; a ring tries them and settles on one
      var cols = 4, rows = h >= 430 ? 2 : 1, gap = 44, d = Math.min((w - (cols - 1) * gap) / cols, (h - (rows - 1) * gap) / rows);
      var hops = rows > 1 ? [0, 5, 3, 6, 1, 4, 2] : [0, 3, 1, 2], pick = hops[hops.length - 1], i;
      var step = clamp((a - 0.3) / 0.7) * (hops.length - 1), at = hops[Math.min(hops.length - 1, Math.floor(step))];
      var done = a >= 1 ? outBack(ph(t, 1.15, 0.4), 2.6) : 0;
      function centre(j) { return [d / 2 + (j % cols) * (d + gap), d / 2 + Math.floor(j / cols) * (d + gap)]; }
      for (i = 0; i < cols * rows; i++) {
        var g = outBack(clamp((a - i * 0.03) / 0.3), 1.8), p = centre(i);
        if (g <= 0 || (i === pick && done > 0)) continue;
        ctx.fillStyle = c.a;
        ctx.beginPath(); ctx.arc(p[0], p[1], d / 2 * g, 0, Math.PI * 2); ctx.fill();
      }
      var q = centre(done > 0 ? pick : at);
      if (done > 0) {
        ctx.fillStyle = c.b;
        ctx.beginPath(); ctx.arc(q[0], q[1], d / 2 * (1 + 0.16 * done), 0, Math.PI * 2); ctx.fill();
      } else if (a > 0.3) {
        ctx.strokeStyle = c.b; ctx.lineWidth = 30;
        ctx.beginPath(); ctx.arc(q[0], q[1], d / 2 + 6, 0, Math.PI * 2); ctx.stroke();
      }
    },
    globetrotter: function (ctx, w, h, c, a, t) {   // a globe that turns, and a route round it
      var r = Math.min(h, w * 0.7) / 2, cx = w / 2, cy = h / 2, k = outBack(clamp(a / 0.6), 1.5), i;
      var rx = r * 1.5, ry = r * 0.46, tilt = -0.42, sweep = inOutCubic(clamp((a - 0.35) / 0.65)) * Math.PI * 1.25;
      function route(from, to) {
        ctx.save();
        ctx.translate(cx, cy); ctx.rotate(tilt);
        ctx.strokeStyle = c.b; ctx.lineWidth = 46; ctx.lineCap = 'butt';
        ctx.beginPath(); ctx.ellipse(0, 0, rx, ry, 0, from, to); ctx.stroke();
        ctx.restore();
      }
      var start = Math.PI * 1.08;                   // the route starts behind the globe and comes round in front
      if (sweep > 0) route(start, start + Math.min(sweep, Math.PI * 0.92));
      ctx.save();
      ctx.translate(cx, cy); ctx.scale(k, k);
      ctx.fillStyle = c.a;
      ctx.beginPath(); ctx.arc(0, 0, r, 0, Math.PI * 2); ctx.fill();
      ctx.save();
      ctx.beginPath(); ctx.arc(0, 0, r, 0, Math.PI * 2); ctx.clip();
      ctx.strokeStyle = c.bg; ctx.lineWidth = 22;
      for (i = 0; i < 3; i++) {
        ctx.beginPath();
        ctx.ellipse(0, 0, Math.max(0.5, r * Math.abs(Math.cos(t * 0.7 + i * Math.PI / 3))), r, 0, 0, Math.PI * 2);
        ctx.stroke();
      }
      [-0.5, 0, 0.5].forEach(function (y) { ctx.fillStyle = c.bg; ctx.fillRect(-r, y * r - 11, 2 * r, 22); });
      ctx.restore();
      ctx.restore();
      if (sweep > Math.PI * 0.92) route(start + Math.PI * 0.92, start + sweep);
      if (sweep > 0) {
        var e = start + sweep, hx = Math.cos(e) * rx, hy = Math.sin(e) * ry;
        ctx.fillStyle = c.b;
        ctx.beginPath();
        ctx.arc(cx + hx * Math.cos(tilt) - hy * Math.sin(tilt), cy + hx * Math.sin(tilt) + hy * Math.cos(tilt), 44, 0, Math.PI * 2);
        ctx.fill();
      }
    },
    magnet: function (ctx, w, h, c, a, t) {         // a horseshoe swings round; blocks fly in and stick to its poles
      var R = Math.min(h / 2, 300), T = R * 0.5, leg = R * 0.72, cy = h / 2, k = outBack(clamp(a / 0.6), 1.4), i;
      ctx.save();
      ctx.translate(R, cy); ctx.rotate((1 - k) * -1.6); ctx.scale(lerp(0.6, 1, k), lerp(0.6, 1, k));
      ctx.fillStyle = c.a;
      ctx.beginPath();
      ctx.arc(0, 0, R, Math.PI / 2, Math.PI * 1.5); ctx.lineTo(leg, -R); ctx.lineTo(leg, -R + T); ctx.lineTo(0, -R + T);
      ctx.arc(0, 0, R - T, Math.PI * 1.5, Math.PI / 2, true); ctx.lineTo(leg, R - T); ctx.lineTo(leg, R); ctx.closePath();
      ctx.fill();
      ctx.fillStyle = c.b;
      ctx.fillRect(leg * 0.52, -R, leg * 0.48, T); ctx.fillRect(leg * 0.52, R - T, leg * 0.48, T);
      ctx.restore();
      for (i = 0; i < 4; i++) {
        var fly = inCubic(clamp((a - 0.5 - i * 0.09) / 0.23));
        if (fly <= 0) continue;
        var tx = R + leg + 18 + Math.floor(i / 2) * (T + 18), x = lerp(w + M + 40, tx, fly);
        ctx.fillStyle = c.a;
        ctx.fillRect(x, i % 2 ? cy + R - T : cy - R, T, T);
      }
    },
    search: function (ctx, w, h, c, a, t) {         // a lens draws itself, its handle shoots out
      var Ro = Math.min(h / 2.62, w / 2.9), T = Ro * 0.36, k = inOutCubic(clamp(a / 0.6)), g = outBack(clamp((a - 0.5) / 0.5), 1.6);
      var d = Math.SQRT1_2, sx = Ro + (Ro - T * 0.3) * d, len = Ro * 1.3;
      if (g > 0) {
        ctx.strokeStyle = c.b; ctx.lineWidth = T * 1.5; ctx.lineCap = 'butt';
        ctx.beginPath(); ctx.moveTo(sx, sx); ctx.lineTo(sx + len * d * g, sx + len * d * g); ctx.stroke();
      }
      ctx.strokeStyle = c.a; ctx.lineWidth = T;
      ctx.beginPath(); ctx.arc(Ro, Ro, Ro - T / 2, Math.PI / 4, Math.PI / 4 + Math.PI * 2 * k); ctx.stroke();
    },
    steady: function (ctx, w, h, c, a, t) {         // equal bars come up to one level; a band draws that level
      var n = 9, bw = w / (n * 1.5 - 0.5), full = h - 100, i;
      ctx.fillStyle = c.a;
      for (i = 0; i < n; i++) {
        var g = outBack(clamp((a - i * 0.055) / 0.42), 2.6 - (i % 3) * 0.7);
        if (g > 0) ctx.fillRect(i * bw * 1.5, h - full * g, bw, full * g);
      }
      ctx.fillStyle = c.b;
      ctx.fillRect(0, 0, w * inOutCubic(clamp((a - 0.45) / 0.55)), 56);
    },
    showcase: function (ctx, w, h, c, a, t) {       // two shelves of goods; one stands taller, in the second colour
      var rows = 2, cols = 4, rh = h / rows, gap = 36, iw = (w - (cols + 1) * gap) / cols, shelf = 34, i;
      var tall = [0.5, 0.66, 0.9, 0.42, 0.6, 0.38, 0.52, 0.7], star = 2;
      for (i = 0; i < rows; i++) {
        ctx.fillStyle = c.a;
        ctx.fillRect(0, (i + 1) * rh - shelf, w * inOutCubic(clamp((a - i * 0.12) / 0.4)), shelf);
      }
      for (i = 0; i < rows * cols; i++) {
        var mine = i === star, g = outBack(clamp((a - (mine ? 0.62 : 0.2 + i * 0.045)) / 0.36), mine ? 2.6 : 1.4);
        if (g <= 0) continue;
        var full = (rh - shelf - 26) * tall[i], x = gap + (i % cols) * (iw + gap), base = (Math.floor(i / cols) + 1) * rh - shelf;
        ctx.fillStyle = mine ? c.b : c.a;
        ctx.fillRect(x, base - full * g, iw, full * g);
      }
    },
    word_of_mouth: function (ctx, w, h, c, a, t) {  // it passes on: a disc, its waves, the next disc, and again
      var r = Math.min(92, h * 0.17), cy = h / 2, span = (w - 2 * r) / 2, i, k;
      ctx.lineCap = 'butt'; ctx.lineWidth = Math.min(46, r * 0.5);
      for (i = 0; i < 3; i++) {
        var at = i * 0.3, g = outBack(clamp((a - at) / 0.22), i === 2 ? 2.8 : 1.8), cx = r + i * span;
        if (g > 0) {
          ctx.fillStyle = i === 2 ? c.b : c.a;
          ctx.beginPath(); ctx.arc(cx, cy, r * g, 0, Math.PI * 2); ctx.fill();
        }
        for (k = 0; k < 3 && i < 2; k++) {
          var rr = r + (span - 2 * r) * (k + 0.75) / 3.25, open = Math.min(0.92, (h / 2 - 12) / rr);
          var grow = outCubic(clamp((a - at - 0.1 - k * 0.055) / 0.2));
          if (grow <= 0) continue;
          var half = Math.asin(open) * grow;
          ctx.strokeStyle = c.a;
          ctx.beginPath(); ctx.arc(cx, cy, rr, -half, half); ctx.stroke();
        }
      }
    },
    local_hero: function (ctx, w, h, c, a, t) {     // a podium where one step towers, and the hero lands on it
      var bw = w / 3, r = h * 0.1, top = h - 2 * r - 8, steps = [[0, 0.34, 0.0], [2, 0.2, 0.1], [1, 1, 0.3]];
      steps.forEach(function (st) {
        var g = outBack(clamp((a - st[2]) / 0.4), st[0] === 1 ? 1.5 : 1.2), full = (st[0] === 1 ? top : h) * st[1];
        if (g <= 0) return;
        ctx.fillStyle = st[0] === 1 ? c.b : c.a;
        ctx.fillRect(st[0] * bw, h - full * g, bw, full * g);
      });
      var fall = clamp((a - 0.66) / 0.34);
      if (fall > 0) {
        var bounce = fall < 0.6 ? inCubic(fall / 0.6) : 1 - 0.16 * Math.sin((fall - 0.6) / 0.4 * Math.PI);
        ctx.fillStyle = c.a;
        ctx.beginPath(); ctx.arc(w / 2, lerp(-r * 4, h - top - r, bounce), r, 0, Math.PI * 2); ctx.fill();
      }
    },
    newcomer: function (ctx, w, h, c, a, t) {       // a first morning: a half disc comes up over a band, rays open
      var band = 84, y0 = h - band, R = Math.min(h * 0.5, w * 0.3), R2 = Math.min(y0 - 6, w / 2 - 4), n = 7, i;
      var up = outBack(clamp((a - 0.15) / 0.5), 1.3);
      ctx.save();
      ctx.beginPath(); ctx.rect(-M, -h, w + 2 * M, h + y0); ctx.clip();
      if (up > 0) {
        ctx.fillStyle = c.b;
        ctx.beginPath(); ctx.arc(w / 2, y0 + R * (1 - up), R, 0, Math.PI * 2); ctx.fill();
      }
      ctx.strokeStyle = c.a; ctx.lineWidth = 50; ctx.lineCap = 'butt';
      for (i = 0; i < n; i++) {
        var g = outCubic(clamp((a - 0.5 - Math.abs(i - 3) * 0.05) / 0.3)), ang = Math.PI + (i + 0.5) * Math.PI / n;
        if (g <= 0 || R2 - R < 90) continue;
        var r0 = R + 52, r1 = lerp(r0, R2, g);
        ctx.beginPath(); ctx.moveTo(w / 2 + Math.cos(ang) * r0, y0 + Math.sin(ang) * r0);
        ctx.lineTo(w / 2 + Math.cos(ang) * r1, y0 + Math.sin(ang) * r1); ctx.stroke();
      }
      ctx.restore();
      ctx.fillStyle = c.a;
      ctx.fillRect(0, y0, w * inOutCubic(clamp(a / 0.4)), band);
    }

  };
  // a personality's reason; the local hero's names its country, in the film's language
  function whyText(p) { return String(p.why || '').replace('{country}', p.country ? country(p.country) : ''); }
  function emblem(ctx, trait, x, y, w, h, f, at, t) {
    var a = ph(t, at, 0.95);
    if (a <= 0 || h <= 0) return;
    ctx.save();
    ctx.translate(x, y);
    (EMBLEM[trait] || EMBLEM.steady)(ctx, w, h, {a: f.fg, b: css(second(f)), bg: f.bg}, a, t, y);
    ctx.restore();
  }

  // The app's personality: its emblem arrives, the name lands as large as the frame takes, then why.
  function persona(ctx, t, s) {
    var f = s.f, d = s.data;
    chrome(ctx, f);
    label(ctx, d.label, f, 0.1, t);
    var name = fitLines(ctx, d.name, 900, -0.05, CW, 2, 270, 90), nl = name.size * 0.93;
    var why = wrapFit(ctx, whyText(d), 700, 56, -0.01, CW, 4, 40), wl = why.size * 1.22;
    var also = d.also && d.also.length ? wrapFit(ctx, d.also.join(' · '), 600, 32, 0, CW, 2, 26) : null;
    var bottom = H - 180 - (also ? also.lines.length * also.size * 1.36 + 56 : 0);
    var ny = bottom - (name.lines.length * nl + 40 + why.lines.length * wl);
    var eh = Math.min(640, ny - 76 - 330), ey = 330 + (ny - 76 - 330 - eh) / 2;       // between the label and the name
    emblem(ctx, d.trait, M, ey, CW, eh, f, 0.2, t);
    name.lines.forEach(function (line, i) {
      var y = ny + name.size * 0.8 + i * nl, at = 0.95 + i * 0.18;
      if (i === name.lines.length - 1) slam(ctx, line, M - name.size * 0.03, y, {at: at, size: name.size, track: -0.05, color: f.fg, from: 1.35}, t);
      else chars(ctx, line, M - name.size * 0.03, y, {at: at, size: name.size, track: -0.05, color: f.fg}, t);
    });
    var wy = ny + name.lines.length * nl + 40 + why.size * 0.8;
    riseLines(ctx, why.lines, M, wy, wl, {at: 1.6, size: why.size, weight: 700, track: -0.01, color: f.fg}, t);
    if (also) {
      var ay = H - 180 - (also.lines.length - 1) * also.size * 1.36;
      bar(ctx, M, ay - also.size - 30, CW, 4, f.fg, 2.0, 0.4, t);
      riseLines(ctx, also.lines, M, ay, also.size * 1.36, {at: 2.1, size: also.size, weight: 600, color: f.fg}, t);
    }
  }

  // The poster: what people save and post, and the story's last scene. One flat field in the colour the person
  // picks, a strict grid: a kicker and the icon, the title, the personality on a band of the text colour, two
  // numbered lists, up to four numbers between hairlines, and the invitation. Nothing is under 28 px.
  var MAKE_AT = 4.4, STILL_AT = 4.3;                // (story) when "Make yours." takes over, and the frame saved
  function poster(ctx, t, s) {
    var f = s.f, P = D.poster || {}, story = D.film === 'story', T = story ? 0.15 : 0, i;
    var ky = story ? 130 : 100, is = story ? 220 : 170, it = story ? 178 : 138, tw = CW - is - 36;
    var title = story ? null : fitLines(ctx, P.title || D.intro.app, 900, -0.05, tw, 1, 124, 92);
    if (!title || !title.ok) title = fitLines(ctx, P.title || D.intro.app, 900, -0.05, tw, 2, story ? 190 : 116, 60);
    var tl = title.size * 0.94, ty = it + title.size * 0.78;
    var head = Math.max(it + is, ty + (title.lines.length - 1) * tl + title.size * 0.22);
    var foot = H - (story ? 84 : 58), floor = foot - (story ? 70 : 58);

    var band = null, pe = P.persona;
    if (pe) {
      var name = fitLines(ctx, pe.name, 900, -0.045, CW, 1, story ? 200 : 136, 84);
      if (!name.ok) name = fitLines(ctx, pe.name, 900, -0.045, CW, 2, story ? 150 : 104, 56);
      var why = wrapFit(ctx, whyText(pe), 600, story ? 40 : 32, 0, CW, 2, 28);
      band = {name: name, why: why.lines.length <= 2 ? why : null, pad: story ? 50 : 36};
    }
    function bandH() {
      return band.pad + 28 + 20 + band.name.lines.length * band.name.size * 0.92 +
        (band.why ? 14 + band.why.lines.length * band.why.size * 1.3 : 0) + band.pad * 0.9;
    }
    var cols = [];
    if (P.countries && P.countries.codes.length) cols.push({label: P.countries.label, items: P.countries.codes.slice(0, 3).map(country)});
    if (P.sources && P.sources.items.length) cols.push({label: P.sources.label, items: P.sources.items.slice(0, 3)});
    var rs = story ? 50 : 40, rl = rs * 1.34, rows = 0;
    cols.forEach(function (c) { rows = Math.max(rows, c.items.length); });
    var stats = (P.stats || []).slice(0, 4), colW = CW / 2, vs = story ? 120 : 92, labels, cell;
    function cells() {
      var most = 1;
      labels = stats.map(function (st) {
        var l = wrapFit(ctx, st.text, 600, 30, 0, stats.length > 1 ? colW - 40 : CW, 2, 28);
        most = Math.max(most, Math.min(2, l.lines.length));
        return l;
      });
      cell = (story ? 34 : 24) + vs * 0.74 + 20 + most * 38 + (story ? 16 : 8);
    }
    cells();
    function need() {
      var hs = [band ? bandH() : 0, cols.length ? 28 + 24 + rows * rl : 0, stats.length ? Math.ceil(stats.length / 2) * cell : 0];
      var n = 0, sum = 0;
      hs.forEach(function (x) { if (x) { n++; sum += x; } });
      return {n: n, sum: sum, over: sum + n * (story ? 40 : 26) > floor - head};
    }
    if (band && band.why && need().over) band.why = null;            // compact: the why goes first,
    if (cols.length && need().over) cols = [];                         // then the lists,
    if (stats.length > 2 && need().over) { stats = stats.slice(0, 2); cells(); }      // then the second row
    var fitted = need(), gap = fitted.n ? Math.min(story ? 120 : 84, (floor - head - fitted.sum) / fitted.n) : 0;

    rise(ctx, D.folio.right.toUpperCase(), M, ky, {at: T + 0.8, size: 28, weight: 700, track: 0.12, color: f.fg, mono: true}, t);
    title.lines.forEach(function (line, k) {
      chars(ctx, line, M - title.size * 0.03, ty + k * tl, {at: T + 0.85 + k * 0.1, size: title.size, track: -0.05, color: f.fg, stagger: 0.03}, t);
    });
    var y = head;
    if (band) {
      y += gap;
      var bh = bandH(), bw = inOutCubic(ph(t, T + 1.05, 0.45)), by = y + band.pad + 26;
      ctx.fillStyle = f.fg;
      ctx.fillRect(0, y, W * bw, bh);
      rise(ctx, pe.label.toUpperCase(), M, by, {at: T + 1.2, size: 28, weight: 700, track: 0.12, color: f.bg, mono: true}, t);
      band.name.lines.forEach(function (line, k) {
        slam(ctx, line, M - band.name.size * 0.03, by + 20 + band.name.size * 0.8 + k * band.name.size * 0.92,
             {at: T + 1.3 + k * 0.1, size: band.name.size, track: -0.045, color: f.bg, from: 1.25}, t);
      });
      if (band.why) {
        riseLines(ctx, band.why.lines, M, by + 20 + band.name.lines.length * band.name.size * 0.92 + 14 + band.why.size * 0.9,
                  band.why.size * 1.3, {at: T + 1.45, size: band.why.size, weight: 600, color: f.bg}, t);
      }
      y += bh;
    }
    if (cols.length) {
      y += gap;
      cols.forEach(function (c, k) {
        var x = M + k * (colW + 0) + (k ? 20 : 0), w = colW - 20, at = T + 1.5 + k * 0.1;
        rise(ctx, c.label.toUpperCase(), x, y + 26, {at: at, size: fit(ctx, c.label.toUpperCase(), 700, 0.1, w, 28), weight: 700,
                                                    track: 0.1, color: f.fg, mono: true}, t);
        c.items.forEach(function (item, r) {
          var ly = y + 28 + 24 + r * rl + rs * 0.82;
          rise(ctx, String(r + 1), x, ly, {at: at + 0.08 + r * 0.06, size: rs, weight: 900, color: f.quiet}, t);
          rise(ctx, item, x + rs * 0.9, ly, {at: at + 0.1 + r * 0.06, size: Math.max(28, fit(ctx, item, 800, -0.02, w - rs * 0.9, rs)),
                                            weight: 800, track: -0.02, color: f.fg}, t);
        });
      });
      y += 28 + 24 + rows * rl;
    }
    if (stats.length) {                             // the numbers sit on the footer: spare room goes above them
      var lines = Math.ceil(stats.length / 2), g0 = Math.max(y + gap, floor - lines * cell);
      for (i = 0; i <= lines; i++) bar(ctx, M, g0 + i * cell - 2, CW, 3, f.fg, T + 1.65 + i * 0.08, 0.4, t);
      if (stats.length > 1) {
        var down = inOutCubic(ph(t, T + 1.7, 0.4));
        ctx.fillStyle = f.fg;
        ctx.fillRect(M + colW - 1.5, g0, 3, lines * cell * down);
      }
      stats.forEach(function (st, k) {
        var x = M + (k % 2) * colW + (k % 2 ? 36 : 0), top = g0 + Math.floor(k / 2) * cell, at = T + 1.8 + k * 0.08;
        var size = fitValue(ctx, st.value, 900, -0.04, colW - 40 - (st.star ? vs * 0.7 : 0), vs);
        var base = top + (story ? 34 : 24) + vs * 0.74;
        var w = value(ctx, st.value, x - size * 0.03, base, size, {at: at, count: 0.45, color: f.fg, track: -0.04}, t);
        if (st.star) {
          var sp = outBack(ph(t, at + 0.35, 0.35), 2.4);
          if (sp > 0) { starPath(ctx, x + w + size * 0.36, base - size * 0.37, size * 0.3 * sp); ctx.fillStyle = f.fg; ctx.fill(); }
        }
        riseLines(ctx, labels[k].lines.slice(0, 2), x, base + 20 + 30, 38, {at: at + 0.12, size: labels[k].size, weight: 600, color: f.fg, stagger: 0.04}, t);
      });
    }
    var make = (P.make || '') + ' →', rsz = Math.max(28, fit(ctx, D.repo, 600, 0, CW * 0.62, 30));
    rise(ctx, make, M, foot, {at: T + 2.1, size: fit(ctx, make, 900, -0.02, CW * 0.36, 38), weight: 900, track: -0.02, color: f.fg}, t);
    rise(ctx, D.repo, W - M, foot, {at: T + 2.18, size: rsz, weight: 600, color: f.fg, align: 'right'}, t);
    // the icon is the hero: it lands in the middle of the field, then takes its corner
    var pop = outBack(ph(t, T, 0.45), 2.4), mv = inOutQuart(ph(t, T + 0.5, 0.5));
    icon(ctx, lerp(W / 2, W - M - is / 2, mv), lerp(H * 0.44, it + is / 2, mv), lerp(story ? 600 : 520, is, mv) * lerp(0.6, 1, pop),
         (1 - pop) * 0.16, f);
  }
  // The story's last word, over the poster: a field of the other neutral rises with the invitation and the link.
  function makeYours(ctx, t, pf) {
    var o = D.outro, b = pf === F.ink ? F.cream : F.ink, up = inOutQuart(ph(t, 0, 0.4));
    if (up <= 0) return;
    ctx.save();
    ctx.beginPath(); ctx.rect(0, H * (1 - up), W, H); ctx.clip();
    ctx.fillStyle = b.bg; ctx.fillRect(0, 0, W, H);
    var is = 230 * outBack(ph(t, 0.2, 0.4), 2);
    icon(ctx, M + 115, 425, is, 0, b);
    var hs = 340, y = 610;
    o.head.forEach(function (line) { hs = Math.min(hs, fit(ctx, line, 900, -0.055, CW, 340)); });
    o.head.forEach(function (line, i) {
      y += hs * (i ? 0.9 : 0.8);
      chars(ctx, line, M - hs * 0.03, y, {at: 0.25 + i * 0.12, size: hs, track: -0.055, color: b.fg, stagger: 0.03}, t);
    });
    var ask = o.ask_label + ' ', as = fit(ctx, ask + o.ask, 700, 0, CW, 44);
    setFont(ctx, 600, as, 0);
    var aw = measure(ctx, ask);
    y += 130;
    rise(ctx, ask, M, y, {at: 0.7, size: as, weight: 600, color: b.quiet}, t);
    rise(ctx, o.ask, M + aw, y, {at: 0.75, size: as, weight: 800, color: b.fg}, t);
    bar(ctx, M, y + 56, CW, 8, b.fg, 0.8, 0.35, t);
    var rz = fit(ctx, D.repo, 800, -0.01, CW, 56);
    rise(ctx, D.repo, M, y + 56 + 44 + rz, {at: 0.9, size: rz, weight: 800, track: -0.01, color: b.pop}, t);
    var sub = wrap(ctx, o.sub, 600, 30, 0, CW);
    riseLines(ctx, sub, M, H - 130 - (sub.length - 1) * 42, 42, {at: 1.0, size: 30, weight: 600, color: b.quiet}, t);
    ctx.restore();
  }
  function finale(ctx, t, s) {
    poster(ctx, t, s);
    makeYours(ctx, t - MAKE_AT, s.f);
  }

  // ------------------------------------------------------------------ transitions
  // Each one builds the shape the next field has reached at p (0..1); the shape is filled, then clips the scene.
  function ease(p) { return inOutQuart(p); }
  var ENTER = {
    burst: function (o) {                           // a squircle (the icon's shape) grows from a point
      return function (ctx, p) { squircle(ctx, o.x, o.y, lerp(o.size, squircleCover(o.x, o.y), ease(p))); };
    },
    iris: function (o) {
      return function (ctx, p) {
        var r = Math.sqrt(Math.pow(Math.max(o.x, W - o.x), 2) + Math.pow(Math.max(o.y, H - o.y), 2)) + 4;
        ctx.beginPath(); ctx.arc(o.x, o.y, r * ease(p), 0, Math.PI * 2);
      };
    },
    up: function () { return function (ctx, p) { var h = H * ease(p); ctx.beginPath(); ctx.rect(0, H - h, W, h + 1); }; },
    left: function () { return function (ctx, p) { var w = W * ease(p); ctx.beginPath(); ctx.rect(W - w, 0, w + 1, H); }; },
    blinds: function () {                           // six bands, one after the other, from the left
      return function (ctx, p) {
        var n = 6, h = H / n;
        ctx.beginPath();
        for (var i = 0; i < n; i++) ctx.rect(0, i * h, W * ease(clamp(p * 1.5 - i * 0.1)), h + 1);
      };
    },
    columns: function () {                          // six columns rise, one after the other
      return function (ctx, p) {
        var n = 6, w = W / n;
        ctx.beginPath();
        for (var i = 0; i < n; i++) { var h = H * ease(clamp(p * 1.5 - i * 0.1)); ctx.rect(i * w, H - h, w + 1, h + 1); }
      };
    },
    diagonal: function () {
      return function (ctx, p) {
        var d = (W + H) * ease(p);
        ctx.beginPath(); ctx.moveTo(0, H); ctx.lineTo(0, H - d); ctx.lineTo(d, H); ctx.closePath();
      };
    }
  };

  // ------------------------------------------------------------------ timeline
  var S = [], DUR = 0;
  function buildTimeline() {
    var facts = {};
    (D.facts || []).forEach(function (x) { facts[x.key] = x; });
    var make = {
      card: function () { return {draw: poster, f: F.a, hits: [1.3]}; },
      open: function () { return {draw: open, f: F.cream, hits: [1.05]}; },
      takeoff: function () { return {draw: takeoff, data: facts.takeoff, enter: ENTER.columns(), hits: [1.0, 1.35]}; },
      month: function () { return {draw: month, enter: ENTER.up(), lead: true, hits: [1.3]}; },
      peak: function () { return {draw: peak, data: facts.peak, enter: ENTER.left(), lead: true, hits: [0.6]}; },
      headline: function () {
        var h = D.headline, first = S.length === 1;
        return {draw: h.hook && h.name ? referrer : headline, data: h, hits: [h.hook && h.name ? 1.5 : 0.6],
                enter: first ? ENTER.burst(OPEN_ICON) : ENTER.blinds()};
      },
      world: function () { return {draw: world, data: facts.world, rank: facts.rank, enter: ENTER.diagonal(), hits: [0.3]}; },
      rank: function () { return {draw: rank, data: facts.rank, enter: ENTER.diagonal(), hits: [1.4]}; },
      rating: function () { return {draw: rating, data: facts.rating, enter: ENTER.up(), hits: [0.9]}; },
      day_one: function () { return {draw: dayOne, data: facts.day_one, enter: ENTER.iris(DAY_ONE), hits: [0.6]}; },
      persona: function () { return {draw: persona, data: facts.persona, enter: ENTER.columns(), lead: true, hits: [1.13]}; },
      finale: function () {
        return {draw: finale, f: F.a, enter: ENTER.burst({x: W / 2, y: H * 0.44, size: 0}), hits: [1.45, MAKE_AT + 0.3],
                still: STILL_AT * PACE};
      }
    };
    // fields in turn, never the same twice in a row; the finale opens on the first colour
    var cycle = [F.a, F.b, F.cream, F.ink], at = 0, prev = F.cream;
    D.scenes.forEach(function (sc, i) {
      var s = make[sc.name]();
      s.name = sc.name; s.dur = sc.dur; s.start = DUR; DUR += sc.dur;
      if (!s.enter) s.enter = ENTER.up();
      if (!s.f) {
        var last = i === D.scenes.length - 2;
        for (var tries = 0; tries < 4; tries++) {
          var c = cycle[at % 4]; at++;
          if (c !== prev && !(last && c === F.a)) { s.f = c; break; }
        }
        s.f = s.f || F.b;
      }
      s.bg = s.f.bg;
      s.band = s.f.fg;
      prev = s.f;
      S.push(s);
    });
  }

  function sceneAt(t) {
    for (var i = S.length - 1; i > 0; i--) if (t >= S[i].start) return i;
    return 0;
  }
  function paint(ctx, s, lt) {
    ctx.globalAlpha = 1;
    ctx.fillStyle = s.bg;
    ctx.fillRect(0, 0, W, H);
    s.draw(ctx, lt / PACE, s);
  }
  function draw(ctx, t) {
    t = Math.max(0, Math.min(DUR - 1e-6, t));
    var i = sceneAt(t), s = S[i], lt = t - s.start, p = i > 0 ? ph(lt, 0, TR) : 1;
    ctx.save();
    ctx.textBaseline = 'alphabetic';
    if (p < 1) {
      paint(ctx, S[i - 1], S[i - 1].dur + lt);      // the scene before holds under the new colour
      if (s.lead) {                                // a band of the other neutral runs ahead of the field
        s.enter(ctx, Math.min(1, p + 0.09));
        ctx.fillStyle = s.band; ctx.fill();
      }
      s.enter(ctx, p);
      ctx.clip();
    }
    paint(ctx, s, lt);
    ctx.restore();
  }
  // the frame of a scene that is saved as its image: its last one, or (finale) the poster before the invitation
  function posterTime(i) { return S[i].start + (S[i].still || S[i].dur - 0.04); }

  // ------------------------------------------------------------------ music
  // A small original loop at 120 BPM, made here with WebAudio (no file): soft keys on four chords, a round
  // bass, a quiet kick, rim and hat. It follows the film: sparse over the open, full from the first number,
  // a soft whoosh on every colour change, a bell on every reveal (rising through the film), and a last chord
  // that rings out. Rendered once, offline, so the story and the MP4 play the very same track.
  var RATE = 44100, EIGHTH = 0.25;
  var CHORDS = [                                   // F major 7, D minor 7, B flat major 7, C suspended
    {bass: 87.31, notes: [174.61, 220.00, 261.63, 329.63]},
    {bass: 73.42, notes: [146.83, 174.61, 220.00, 261.63]},
    {bass: 58.27, notes: [116.54, 146.83, 174.61, 220.00]},
    {bass: 65.41, notes: [130.81, 174.61, 196.00, 233.08]}
  ];
  var BELLS = [523.25, 587.33, 698.46, 783.99, 880.00, 1046.50, 1174.66, 1396.91];
  function compose(ctx) {
    var master = ctx.createGain(), warm = ctx.createBiquadFilter(), squeeze = ctx.createDynamicsCompressor();
    master.gain.value = 0.85;
    warm.type = 'lowpass'; warm.frequency.value = 9000;
    squeeze.threshold.value = -16; squeeze.ratio.value = 3; squeeze.attack.value = 0.01; squeeze.release.value = 0.2;
    master.connect(warm); warm.connect(squeeze); squeeze.connect(ctx.destination);
    var seed = 20261, noise = ctx.createBuffer(1, RATE, RATE), nd = noise.getChannelData(0);
    for (var i = 0; i < nd.length; i++) { seed = (seed * 1103515245 + 12345) & 0x7fffffff; nd[i] = seed / 0x3fffffff - 1; }

    function tone(type, freq, at, peak, attack, decay, to) {
      var o = ctx.createOscillator(), g = ctx.createGain();
      o.type = type; o.frequency.setValueAtTime(freq, at);
      g.gain.setValueAtTime(0.0001, at);
      g.gain.linearRampToValueAtTime(peak, at + attack);
      g.gain.exponentialRampToValueAtTime(0.0001, at + attack + decay);
      o.connect(g); g.connect(to || master);
      o.start(at); o.stop(at + attack + decay + 0.05);
      return o;
    }
    function hiss(at, peak, decay, type, freq, q) {
      var s = ctx.createBufferSource(), f = ctx.createBiquadFilter(), g = ctx.createGain();
      s.buffer = noise; s.loop = true;
      f.type = type; f.frequency.setValueAtTime(freq, at); f.Q.value = q || 0.7;
      g.gain.setValueAtTime(peak, at);
      g.gain.exponentialRampToValueAtTime(0.0001, at + decay);
      s.connect(f); f.connect(g); g.connect(master);
      s.start(at, (at * 0.37) % 0.9); s.stop(at + decay + 0.05);
      return f;
    }
    var keys = ctx.createBiquadFilter();
    keys.type = 'lowpass'; keys.frequency.value = 1500; keys.connect(master);
    function stab(at, chord, vel, decay) {
      chord.notes.forEach(function (n, k) {
        tone('triangle', n, at + k * 0.006, vel * 0.16, 0.012, decay, keys);
        tone('sine', n * 1.003, at + k * 0.006, vel * 0.12, 0.012, decay * 1.2, keys);
      });
    }
    function bass(at, freq, dur) {
      tone('sine', freq, at, 0.34, 0.015, dur);
      tone('triangle', freq * 2, at, 0.05, 0.015, dur * 0.6, keys);
    }
    function kick(at) { tone('sine', 110, at, 0.6, 0.004, 0.26).frequency.exponentialRampToValueAtTime(42, at + 0.11); }
    function rim(at) { hiss(at, 0.14, 0.09, 'bandpass', 1900, 1.2); }
    function hat(at, vel) { hiss(at, vel, 0.04, 'highpass', 7500); }
    function bell(at, freq, vel) {
      tone('sine', freq, at, vel, 0.004, 1.3);
      tone('sine', freq * 2, at, vel * 0.28, 0.004, 0.7);
      tone('triangle', freq / 2, at, vel * 0.3, 0.004, 0.5, keys);
    }
    function whoosh(at) {                           // filtered noise that swells and opens with the colour change
      var s = ctx.createBufferSource(), f = ctx.createBiquadFilter(), g = ctx.createGain();
      s.buffer = noise; s.loop = true;
      f.type = 'bandpass'; f.Q.value = 0.9;
      f.frequency.setValueAtTime(500, at);
      f.frequency.exponentialRampToValueAtTime(3200, at + 0.42);
      g.gain.setValueAtTime(0.0001, at);
      g.gain.exponentialRampToValueAtTime(0.07, at + 0.3);
      g.gain.exponentialRampToValueAtTime(0.0001, at + 0.5);
      s.connect(f); f.connect(g); g.connect(master);
      s.start(at, 0.2); s.stop(at + 0.55);
    }

    var end = DUR - 1.0;                            // the last second is the last chord ringing
    function level(t) {                             // 1: keys and hat; 3: the full kit
      var s = S[sceneAt(t)];
      return s.name === 'open' || (s.name === 'card' && t < 1.0) ? 1 : 3;
    }
    for (var e = 0; e * EIGHTH < end - 0.01; e++) {
      var beat = e * EIGHTH, pos = e % 8, at = beat + (pos % 2 ? 0.022 : 0), lv = level(beat);
      var chord = CHORDS[Math.floor(beat / 2) % 4];
      if (pos === 0) stab(at, chord, 0.5, 0.9);
      if (pos === 3) stab(at, chord, 0.34, 0.6);
      if (pos % 2 === 0) hat(at, pos % 4 === 0 ? 0.03 : 0.045);
      if (lv < 3) continue;
      if (pos === 6) stab(at, chord, 0.24, 0.5);
      if (pos % 2 === 1) hat(at, 0.022);
      if (pos === 0) bass(at, chord.bass, 0.7);
      if (pos === 3 || pos === 5) bass(at, chord.bass * (pos === 5 ? 1.5 : 1), 0.3);
      if (pos === 0 || pos === 5) kick(at);
      if (pos === 2 || pos === 6) rim(at);
    }
    var hit = 0;
    S.forEach(function (s, i) {
      if (i > 0) whoosh(s.start);
      (s.hits || []).forEach(function (h) {
        if (s.start + h * PACE < end) bell(s.start + h * PACE, BELLS[Math.min(hit++, BELLS.length - 1)], 0.15);
      });
    });
    var last = CHORDS[0];
    stab(end, last, 0.7, 1.6);
    bass(end, last.bass, 1.2);
    bell(end, BELLS[5], 0.12);
    master.gain.setValueAtTime(0.85, DUR - 0.25);
    master.gain.linearRampToValueAtTime(0.0001, DUR - 0.01);
  }
  // The whole track as an AudioBuffer (a promise; null when the browser has no offline audio).
  var TRACK = null;
  function music() {
    if (TRACK) return TRACK;
    var Offline = window.OfflineAudioContext || window.webkitOfflineAudioContext;
    TRACK = new Promise(function (resolve) {
      if (!Offline) { resolve(null); return; }
      try {
        var ctx = new Offline(2, Math.ceil(DUR * RATE), RATE);
        compose(ctx);
        ctx.oncomplete = function (ev) { resolve(ev.renderedBuffer); };
        var p = ctx.startRendering();
        if (p && p.then) p.then(resolve, function () { resolve(null); });
      } catch (e) { resolve(null); }
    });
    return TRACK;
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
  // The share slide: the poster as a preview, in the field colour the person picks; the pick also colours the
  // image they save and the finale of the video they save.
  var swatches = $('swatches'), preview = $('preview');
  function showFinal() {
    if (!preview) return;
    var last = S[S.length - 1], seen = [];
    preview.getContext('2d').drawImage(stillCanvas(S.length - 1), 0, 0);
    if (swatches && !swatches.childNodes.length) {
      [F.a, F.b, F.ink, F.cream].forEach(function (f) {
        if (seen.indexOf(f.bg) >= 0) return;
        seen.push(f.bg);
        var b = document.createElement('button');
        b.style.background = f.bg;
        b.setAttribute('aria-label', D.ui.colour);
        b.setAttribute('aria-pressed', String(f === last.f));
        b.addEventListener('click', function () {
          last.f = f; last.bg = f.bg; last.band = f.fg;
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

  // The film starts once the icon is decoded (its colours make the palette); without one, at once.
  function start(img) {
    ICON = img || null;
    buildPalette(ICON ? iconColours(ICON) : null);
    var root = document.documentElement.style;            // the cover (HTML) takes the film's colours
    root.setProperty('--cream', F.cream.bg); root.setProperty('--ink', F.ink.bg);
    root.setProperty('--a', F.a.bg); root.setProperty('--b', F.b.bg);
    var coverIcon = $('cover-icon');
    if (coverIcon && ICON) { coverIcon.src = D.icon; coverIcon.hidden = false; }
    var finalIcon = $('final-icon');
    if (finalIcon && ICON) { finalIcon.src = D.icon; finalIcon.hidden = false; }
    makeMini();
    buildTimeline();
    if (!reduce) music();                                  // render the track while the cover shows
    window.wrapped = {
      ready: true,
      duration: DUR,
      scenes: S.map(function (s) { return s.name; }),
      starts: S.map(function (s) { return s.start; }),
      palette: [F.cream.bg, F.ink.bg, F.a.bg, F.b.bg],
      audio: null,                                 // after video(): 'aac', or 'none' when the MP4 is silent
      posters: function () { return S.map(function (s, i) { return stillCanvas(i).toDataURL('image/png'); }); },
      frame: function (t) { var c = document.createElement('canvas'); c.width = W; c.height = H; draw(c.getContext('2d'), t); return c.toDataURL('image/png'); },
      video: async function () { var data = await base64(await encode()); window.wrapped.audio = AUDIO; return data; }
    };
    requestAnimationFrame(tick);
  }
  if (D.icon) {
    var img = new Image();
    img.onload = function () { start(img); };
    img.onerror = function () { start(null); };
    img.src = D.icon;
  } else {
    start(null);
  }
})();
