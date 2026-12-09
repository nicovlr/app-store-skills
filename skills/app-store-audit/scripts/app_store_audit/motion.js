/* App Store Wrapped, in motion.
   One timeline, drawn frame by frame on a canvas: the page plays it, and the same frames become the PNGs
   and the MP4 (WebCodecs H.264, written into an MP4 file below). No library, no network. */
(function () {
  'use strict';

  var D = JSON.parse(document.getElementById('wrapped-data').textContent);
  var W = D.width, H = D.height, FPS = 30;
  var FONT = '"SF Pro Display", system-ui, -apple-system, "Helvetica Neue", Helvetica, Arial, sans-serif';
  var PAPER = '#F5F5F7', INK = '#111111', MUTED = '#6E6E73', ACCENT = D.accent;
  var M = 80, CW = W - 2 * M;

  // ------------------------------------------------------------------ easing
  function clamp(x) { return x < 0 ? 0 : x > 1 ? 1 : x; }
  function outExpo(x) { return x >= 1 ? 1 : 1 - Math.pow(2, -10 * x); }
  function outQuart(x) { return 1 - Math.pow(1 - x, 4); }
  function inQuart(x) { return x * x * x * x; }
  function inOutQuart(x) { return x < 0.5 ? 8 * x * x * x * x : 1 - Math.pow(-2 * x + 2, 4) / 2; }
  function inOutCubic(x) { return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; }
  function outBack(x) { var c = 1.3; return 1 + (c + 1) * Math.pow(x - 1, 3) + c * Math.pow(x - 1, 2); }
  function phase(t, at, dur) { return clamp((t - at) / dur); }

  // ------------------------------------------------------------------ type
  function setFont(ctx, weight, size, track) {
    ctx.font = weight + ' ' + size + 'px ' + FONT;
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

  // A line of text that rises into place through its own mask, and leaves upward the same way.
  // o: {at, dur, out, weight, size, track, color, align}
  function rise(ctx, s, x, y, o, t) {
    var a = phase(t, o.at, o.dur || 0.9), b = o.out == null ? 0 : phase(t, o.out, 0.5);
    if (!s || a <= 0 || b >= 1) return;
    var size = o.size, h = size * 1.4, top = y - size * 1.04;
    var dy = (1 - outExpo(a)) * h - inQuart(b) * h;
    ctx.save();
    ctx.beginPath(); ctx.rect(0, top, W, h); ctx.clip();
    setFont(ctx, o.weight || 700, size, o.track || 0);
    ctx.fillStyle = o.color || INK;
    ctx.textAlign = o.align || 'left';
    ctx.fillText(s, x, y + dy);
    ctx.restore();
  }
  function riseLines(ctx, lines, x, y, lh, o, t) {
    lines.forEach(function (s, i) {
      rise(ctx, s, x, y + i * lh, {
        at: o.at + i * (o.stagger || 0.07), dur: o.dur, out: o.out == null ? null : o.out + i * 0.035,
        weight: o.weight, size: o.size, track: o.track, color: o.color, align: o.align
      }, t);
    });
  }

  // A number that counts up while it rises; digits sit in fixed cells so the line never wobbles.
  function numText(v, c) {
    var d = c.decimals || 0, s = (Math.round(v * Math.pow(10, d)) / Math.pow(10, d)).toFixed(d);
    if (c.group) s = s.replace(/\B(?=(\d{3})+(?!\d))/g, c.group);
    if (c.point && c.point !== '.') s = s.replace('.', c.point);
    return s;
  }
  function cellsWidth(ctx, s, cell) {
    var w = 0;
    for (var i = 0; i < s.length; i++) w += /\d/.test(s[i]) ? cell : measure(ctx, s[i]);
    return w;
  }
  // the % sign: raised and half size next to big numbers, nearly full size and on the line next to small ones
  function suffixSize(size) { return size >= 160 ? size * 0.5 : size >= 100 ? size * 0.56 : size * 0.8; }
  function suffixRise(size) { return size >= 100 ? (size - suffixSize(size)) * 0.7 : 0; }
  function valueLayout(ctx, v, size, weight, track) {
    setFont(ctx, weight, size, track);
    if (v.num == null) return {w: measure(ctx, v.text || ''), cell: 0};
    var cell = 0;
    for (var d = 0; d < 10; d++) cell = Math.max(cell, measure(ctx, String(d)));
    var pre = v.prefix ? measure(ctx, v.prefix) : 0, digits = cellsWidth(ctx, numText(v.num, v), cell);
    setFont(ctx, weight, suffixSize(size), 0);
    var suf = v.suffix ? size * 0.05 + measure(ctx, v.suffix) : 0;
    return {w: pre + digits + suf, cell: cell, pre: pre, digits: digits};
  }
  // Draws a value ({num, prefix, suffix, decimals, group} or {text}); returns its width.
  function value(ctx, v, x, y, size, o, t) {
    var weight = o.weight || 800, track = o.track == null ? -0.035 : o.track;
    var L = valueLayout(ctx, v, size, weight, track);
    if (v.num == null) {
      rise(ctx, v.text, x, y, {at: o.at, dur: o.dur, out: o.out, weight: weight, size: size, track: track,
                               color: o.color, align: o.align}, t);
      return L.w;
    }
    var a = phase(t, o.at, 0.9), b = o.out == null ? 0 : phase(t, o.out, 0.5);
    if (a <= 0 || b >= 1) return L.w;
    var count = outQuart(phase(t, o.at, o.count || 1.6));
    var h = size * 1.4, top = y - size * 1.04, dy = (1 - outExpo(a)) * h - inQuart(b) * h;
    var left = o.align === 'right' ? x - L.w : x;
    ctx.save();
    ctx.beginPath(); ctx.rect(0, top, W, h); ctx.clip();
    ctx.fillStyle = o.color || INK;
    setFont(ctx, weight, size, track);
    ctx.textAlign = 'left';
    if (v.prefix) ctx.fillText(v.prefix, left, y + dy);
    var s = numText(v.num * count, v), right = left + L.pre + L.digits;
    for (var i = s.length - 1; i >= 0; i--) {
      var cw = /\d/.test(s[i]) ? L.cell : measure(ctx, s[i]);
      right -= cw;
      ctx.textAlign = 'center';
      ctx.fillText(s[i], right + cw / 2, y + dy);
    }
    if (v.suffix) {                       // a raised, smaller suffix that lines up with the cap height
      setFont(ctx, weight, suffixSize(size), 0);
      ctx.textAlign = 'left';
      ctx.fillText(v.suffix, left + L.pre + L.digits + size * 0.05, y + dy - suffixRise(size));
    }
    ctx.restore();
    return L.w;
  }

  // A rule that draws itself from the left and leaves to the right.
  function rule(ctx, x, y, w, o, t) {
    var a = phase(t, o.at, o.dur || 0.8), b = o.out == null ? 0 : phase(t, o.out, 0.5);
    if (a <= 0 || b >= 1) return;
    var x0 = x + w * inOutCubic(b), x1 = x + w * inOutCubic(a);
    ctx.fillStyle = o.color || INK;
    ctx.globalAlpha = o.alpha == null ? 1 : o.alpha;
    ctx.fillRect(x0, y, Math.max(0, x1 - x0), o.thick || 2);
    ctx.globalAlpha = 1;
  }
  function fadeOut(t, out) { return out == null ? 1 : 1 - inQuart(phase(t, out, 0.45)); }

  // ------------------------------------------------------------------ charts
  // Monotone cubic through the points (no overshoot: the curve never shows a value the data does not have).
  function monotone(px) {
    var n = px.length, d = [], m = [];
    for (var i = 0; i < n - 1; i++) d.push((px[i + 1][1] - px[i][1]) / ((px[i + 1][0] - px[i][0]) || 1));
    m[0] = d[0]; m[n - 1] = d[n - 2];
    for (i = 1; i < n - 1; i++) m[i] = d[i - 1] * d[i] <= 0 ? 0 : (d[i - 1] + d[i]) / 2;
    for (i = 0; i < n - 1; i++) {
      if (d[i] === 0) { m[i] = 0; m[i + 1] = 0; continue; }
      var a = m[i] / d[i], b = m[i + 1] / d[i], s = a * a + b * b;
      if (s > 9) { var k = 3 / Math.sqrt(s); m[i] = k * a * d[i]; m[i + 1] = k * b * d[i]; }
    }
    return m;
  }
  function yAt(px, m, x) {
    for (var i = 0; i < px.length - 1; i++) {
      if (x <= px[i + 1][0]) {
        var h = px[i + 1][0] - px[i][0], s = h ? (x - px[i][0]) / h : 0, s2 = s * s, s3 = s2 * s;
        return (2 * s3 - 3 * s2 + 1) * px[i][1] + (s3 - 2 * s2 + s) * h * m[i] +
               (-2 * s3 + 3 * s2) * px[i + 1][1] + (s3 - s2) * h * m[i + 1];
      }
    }
    return px[px.length - 1][1];
  }
  function tracePath(ctx, px, m) {
    ctx.moveTo(px[0][0], px[0][1]);
    for (var i = 0; i < px.length - 1; i++) {
      var h = px[i + 1][0] - px[i][0];
      ctx.bezierCurveTo(px[i][0] + h / 3, px[i][1] + m[i] * h / 3,
                        px[i + 1][0] - h / 3, px[i + 1][1] - m[i + 1] * h / 3, px[i + 1][0], px[i + 1][1]);
    }
  }
  // Downloads curve drawn left to right. box {x, y, w, h}; points [[x 0..1, value 0..100]].
  function curve(ctx, points, box, o, t) {
    var a = phase(t, o.at, o.dur || 2), alpha = fadeOut(t, o.out);
    if (points.length < 2 || a <= 0 || alpha <= 0) return null;
    var px = points.map(function (p) { return [box.x + p[0] * box.w, box.y + box.h - p[1] / 100 * box.h]; });
    var m = monotone(px), x0 = px[0][0], x1 = px[px.length - 1][0], xe = x0 + (x1 - x0) * inOutCubic(a);
    var base = box.y + box.h;
    ctx.save();
    ctx.globalAlpha = alpha;
    ctx.beginPath(); ctx.rect(0, 0, xe, H); ctx.clip();
    ctx.beginPath(); tracePath(ctx, px, m); ctx.lineTo(x1, base); ctx.lineTo(x0, base); ctx.closePath();
    ctx.fillStyle = o.fill; ctx.fill();
    ctx.beginPath(); tracePath(ctx, px, m);
    ctx.lineWidth = o.stroke || 6; ctx.lineJoin = 'round'; ctx.lineCap = 'round';
    ctx.strokeStyle = o.color; ctx.stroke();
    ctx.restore();
    if (o.dot !== false) {
      var ye = yAt(px, m, Math.min(xe, x1)), r = (o.stroke || 6) + 4;
      ctx.globalAlpha = alpha;
      ctx.fillStyle = o.color;
      ctx.beginPath(); ctx.arc(xe, ye, r, 0, Math.PI * 2); ctx.fill();
      ctx.globalAlpha = 1;
    }
    return (xe - box.x) / box.w;
  }
  // 100 dots, n of them filled one after the other.
  function dots(ctx, n, x, y, gap, r, o, t) {
    var alpha = fadeOut(t, o.out), ring = phase(t, o.at, 0.5);
    if (ring <= 0 || alpha <= 0) return;
    ctx.save();
    ctx.globalAlpha = alpha;
    for (var i = 0; i < 100; i++) {
      var cx = x + (i % 10) * gap + r, cy = y + Math.floor(i / 10) * gap + r;
      ctx.globalAlpha = alpha * ring * 0.22;
      ctx.fillStyle = o.empty;
      ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI * 2); ctx.fill();
      if (i < n) {
        var s = phase(t, o.at + 0.35 + i * 0.022, 0.4);
        if (s > 0) {
          ctx.globalAlpha = alpha;
          ctx.fillStyle = o.fill;
          ctx.beginPath(); ctx.arc(cx, cy, Math.max(0, r * outBack(s)), 0, Math.PI * 2); ctx.fill();
        }
      }
    }
    ctx.restore();
  }

  // ------------------------------------------------------------------ scenes
  function palette(i) {
    var paper = i % 2 === 0;
    return paper ? {bg: PAPER, fg: INK, hi: ACCENT, sub: MUTED, soft: hexAlpha(ACCENT, 0.13), track: 'rgba(17,17,17,.12)'}
                 : {bg: ACCENT, fg: INK, hi: INK, sub: 'rgba(17,17,17,.72)', soft: 'rgba(17,17,17,.10)',
                    track: 'rgba(17,17,17,.16)'};
  }
  function hexAlpha(hex, a) {
    var n = parseInt(hex.slice(1), 16);
    return 'rgba(' + (n >> 16 & 255) + ',' + (n >> 8 & 255) + ',' + (n & 255) + ',' + a + ')';
  }

  function intro(ctx, t, s) {
    var c = s.c, d = D.intro, out = s.dur - OUT;
    var big = fit(ctx, d.top, 800, -0.035, CW, 132);
    big = Math.min(big, fit(ctx, d.title, 800, -0.035, CW, 132));
    rise(ctx, d.top, M, 410, {at: 0.25, size: big, weight: 800, track: -0.035, out: out}, t);
    rise(ctx, d.title, M, 410 + big * 1.0, {at: 0.36, size: big, weight: 800, track: -0.035, color: c.hi,
                                            out: out + 0.04}, t);
    var y = 410 + big * 1.0 + 190;
    var name = fit(ctx, d.app, 700, -0.02, CW * 0.7, 64);
    rise(ctx, d.app, M, y, {at: 0.7, size: name, weight: 700, track: -0.02, out: out + 0.08}, t);
    setFont(ctx, 700, name, -0.02);
    var nx = M + measure(ctx, d.app) + 28;
    rule(ctx, nx, y - name * 0.34, W - M - nx, {at: 0.95, dur: 0.9, out: out + 0.08}, t);
    var lines = wrap(ctx, d.dates, 500, 34, 0, CW);
    riseLines(ctx, lines, M, y + 70, 46, {at: 1.05, size: 34, weight: 500, color: c.sub, out: out + 0.1}, t);
    // the period, very large, one character after the other
    var gs = fit(ctx, d.big, 800, -0.045, CW, 470), gy = H - 300;
    setFont(ctx, 800, gs, -0.045);
    for (var i = 0; i < d.big.length; i++) {
      var gx = M + measure(ctx, d.big.slice(0, i));
      rise(ctx, d.big[i], gx, gy, {at: 1.25 + i * 0.075, dur: 1.15, size: gs, weight: 800, track: -0.045,
                                   color: c.fg, out: out + 0.12 + i * 0.03}, t);
    }
  }

  function headline(ctx, t, s) {
    var c = s.c, h = D.headline, out = s.dur - OUT;
    var size = 440, L = valueLayout(ctx, h.value, size, 800, -0.035);
    if (L.w > CW) size = Math.floor(size * CW / L.w);
    var lines = wrap(ctx, h.text, 700, 68, -0.015, CW);
    var block = size * 0.75 + 110 + lines.length * 82 + (h.name ? 360 : 0);
    var y = Math.max(300 + size * 0.75, (H - block) / 2 + size * 0.75 - 40);
    value(ctx, h.value, M - size * 0.03, y, size, {at: 0.4, out: out, color: c.fg}, t);
    y += 130;
    riseLines(ctx, lines, M, y, 82, {at: 0.95, size: 68, weight: 700, track: -0.015, out: out + 0.05}, t);
    y += (lines.length - 1) * 82;
    if (h.name) {
      rule(ctx, M, y + 92, CW, {at: 1.7, out: out + 0.1}, t);
      rise(ctx, h.label, M, y + 160, {at: 1.9, size: 32, weight: 600, color: c.sub, out: out + 0.12}, t);
      var ns = fit(ctx, h.name, 800, -0.03, CW, 128);
      rise(ctx, h.name, M, y + 170 + ns * 0.95, {at: 2.05, size: ns, weight: 800, track: -0.03, out: out + 0.15}, t);
    }
  }

  function growth(ctx, t, s) {
    var c = s.c, g = D.growth, out = s.dur - OUT;
    var title = wrap(ctx, g.title, 800, 76, -0.03, CW);
    riseLines(ctx, title, M, 330, 84, {at: 0.25, size: 76, weight: 800, track: -0.03, out: out}, t);
    var y = 330 + (title.length - 1) * 84 + 62;
    var label = wrap(ctx, g.label, 500, 30, 0, CW);
    riseLines(ctx, label, M, y, 40, {at: 0.4, size: 30, weight: 500, color: c.sub, out: out + 0.04}, t);
    var box = {x: M, y: y + (label.length - 1) * 40 + 110, w: CW, h: 600};
    var base = box.y + box.h;
    if (g.best) {                                   // the best month, as a band behind the curve
      var k = inOutQuart(phase(t, 2.55, 0.6)), a = fadeOut(t, out);
      if (k > 0 && a > 0) {
        ctx.globalAlpha = a;
        ctx.fillStyle = c.soft;
        var bx = box.x + g.best.x0 * box.w, bw = (g.best.x1 - g.best.x0) * box.w;
        ctx.fillRect(bx, base - box.h * k, bw, box.h * k);
        ctx.globalAlpha = 1;
      }
    }
    rule(ctx, box.x, base, box.w, {at: 0.5, out: out + 0.05, alpha: 0.3, color: c.fg}, t);
    var reach = curve(ctx, g.points, box, {at: 0.7, dur: 1.9, out: out, color: c.hi, fill: c.soft, stroke: 6}, t);
    if (t >= 0.7 + 1.9) reach = 2;                 // the curve is drawn: every tick is in
    var a2 = fadeOut(t, out + 0.05);
    setFont(ctx, 500, 26, 0.02);
    ctx.fillStyle = c.sub;
    g.ticks.forEach(function (tk) {
      var on = reach == null ? 0 : clamp((reach - tk.x) * 12 + 0.2);
      if (!on) return;
      ctx.globalAlpha = on * a2;
      ctx.textAlign = tk.x > 0.97 ? 'right' : tk.x < 0.03 ? 'left' : 'center';
      ctx.fillText(tk.label, box.x + tk.x * box.w, base + 46);
      ctx.fillRect(box.x + tk.x * box.w - 1, base, 2, 12);
    });
    ctx.globalAlpha = 1;
    y = base + 190;
    var block = g.best || g.stat;
    if (g.best) {
      rise(ctx, g.best.label, M, y, {at: 2.7, size: 32, weight: 600, color: c.sub, out: out + 0.1}, t);
      var ns = fit(ctx, g.best.name, 800, -0.035, CW, 132);
      rise(ctx, g.best.name, M, y + ns * 1.02, {at: 2.8, size: ns, weight: 800, track: -0.035, out: out + 0.12}, t);
      y += ns * 1.02 + 92;
    }
    if (block) {
      var vw = value(ctx, block.value, M, y, 72, {at: 3.0, out: out + 0.14, color: c.hi, count: 1.2}, t);
      var tl = wrap(ctx, block.text, 500, 38, 0, CW - vw - 24);
      if (tl.length === 1) {
        rise(ctx, tl[0], M + vw + 22, y, {at: 3.1, size: 38, weight: 500, out: out + 0.16}, t);
      } else {
        tl = wrap(ctx, block.text, 500, 38, 0, CW);
        riseLines(ctx, tl, M, y + 66, 50, {at: 3.1, size: 38, weight: 500, out: out + 0.16}, t);
      }
    }
  }

  function sources(ctx, t, s) {
    var c = s.c, src = D.sources, ret = D.retention, out = s.dur - OUT, y = 330;
    if (src) {
      var title = wrap(ctx, src.title, 800, 72, -0.03, CW);
      riseLines(ctx, title, M, y, 80, {at: 0.25, size: 72, weight: 800, track: -0.03, out: out}, t);
      y += (title.length - 1) * 80 + 58;
      rise(ctx, src.window, M, y, {at: 0.4, size: 30, weight: 500, color: c.sub, out: out + 0.04}, t);
      y += 100;
      src.items.forEach(function (it, i) {
        var at = 0.6 + i * 0.12, a = fadeOut(t, out + 0.06 + i * 0.03);
        rise(ctx, it.label, M, y, {at: at, size: 34, weight: 600, out: out + 0.06 + i * 0.03}, t);
        value(ctx, it.value, W - M, y + 4, 52, {at: at, out: out + 0.06 + i * 0.03, align: 'right', count: 1.3}, t);
        var g = phase(t, at + 0.1, 1.1);
        if (g > 0 && a > 0) {
          ctx.globalAlpha = a;
          ctx.fillStyle = c.track; ctx.fillRect(M, y + 30, CW, 2);
          ctx.fillStyle = i === 0 ? c.hi : c.fg;
          ctx.fillRect(M, y + 24, Math.max(4, CW * it.share * outExpo(g)), 14);
          ctx.globalAlpha = 1;
        }
        y += 112;
      });
      y += 70;
    }
    if (ret) {
      var at0 = src ? 1.5 : 0.3;
      var rt = wrap(ctx, ret.title, 800, 64, -0.03, CW);
      riseLines(ctx, rt, M, y, 72, {at: at0, size: 64, weight: 800, track: -0.03, out: out + 0.08}, t);
      y += (rt.length - 1) * 72 + 170;
      var col = (CW - 40) / 2, nl = ret.note ? wrap(ctx, ret.note, 500, 24, 0, CW) : [];
      var lines = Math.max.apply(null, ret.items.map(function (it) { return wrap(ctx, it.text, 500, 32, 0, col).length; }));
      var room = (H - 200 - nl.length * 32 - 40) - (y + 56 + lines * 42 + 10);
      var gap = Math.max(18, Math.min(36, (col - 10) / 10, room / 10));
      ret.items.forEach(function (it, i) {
        var x = M + i * (col + 40), at = at0 + 0.25 + i * 0.15;
        value(ctx, it.value, x - 4, y, 130, {at: at, out: out + 0.1, color: c.fg, count: 1.3}, t);
        var tl = wrap(ctx, it.text, 500, 32, 0, col);
        riseLines(ctx, tl, x, y + 56, 42, {at: at + 0.1, size: 32, weight: 500, out: out + 0.12}, t);
        dots(ctx, it.dots, x, y + 56 + tl.length * 42 + 10, gap, gap * 0.36,
             {at: at + 0.3, out: out + 0.12, fill: i === 0 ? c.hi : c.fg, empty: c.fg}, t);
      });
      if (ret.note) {
        riseLines(ctx, nl, M, H - 200 - (nl.length - 1) * 32, 32,
                  {at: at0 + 1.2, size: 24, weight: 500, color: c.sub, out: out + 0.14}, t);
      }
    }
  }

  function outro(ctx, t, s) {
    var c = s.c, o = D.outro, out = null;
    var size = 210;
    o.head.forEach(function (line) { size = Math.min(size, fit(ctx, line, 900, -0.05, CW, 210)); });
    var y = 420 + size * 0.75;
    o.head.forEach(function (line, i) {
      var last = i === o.head.length - 1 && /[.!]$/.test(line);
      var body = last ? line.slice(0, -1) : line;
      rise(ctx, body, M, y, {at: 0.3 + i * 0.09, size: size, weight: 900, track: -0.05, out: out}, t);
      if (last) {                                   // the final full stop in the accent colour
        setFont(ctx, 900, size, -0.05);
        rise(ctx, line.slice(-1), M + measure(ctx, body), y,
             {at: 0.55 + i * 0.09, size: size, weight: 900, track: -0.05, color: c.hi, out: out}, t);
      }
      y += size * 0.94;
    });
    y += 90;
    rise(ctx, o.ask_label, M, y, {at: 0.9, size: 34, weight: 600, color: c.sub}, t);
    var ask = wrap(ctx, o.ask, 800, 60, -0.02, CW);
    riseLines(ctx, ask, M, y + 82, 70, {at: 1.0, size: 60, weight: 800, track: -0.02}, t);
    y += 82 + (ask.length - 1) * 70 + 110;
    rule(ctx, M, y - 60, CW, {at: 1.4}, t);
    rise(ctx, o.name, M, y + 30, {at: 1.55, size: 64, weight: 800, track: -0.03}, t);
    var rs = fit(ctx, D.repo, 600, 0, CW, 36);
    rise(ctx, D.repo, M, y + 92, {at: 1.65, size: rs, weight: 600}, t);
    setFont(ctx, 600, rs, 0);
    rule(ctx, M, y + 104, measure(ctx, D.repo), {at: 1.95, dur: 0.7, color: c.hi, thick: 4}, t);
    var sub = wrap(ctx, o.sub, 500, 30, 0, CW);
    riseLines(ctx, sub, M, y + 190, 42, {at: 1.8, size: 30, weight: 500, color: c.sub}, t);
    var foot = wrap(ctx, D.footer, 500, 24, 0, CW);
    riseLines(ctx, foot, M, H - 150, 32, {at: 2.0, size: 24, weight: 500, color: c.sub}, t);
  }

  // The 1080x1350 card: one scene that settles, then holds.
  var FIELD = 0;
  function card(ctx, t, s) {
    var h = D.headline, k = inOutQuart(phase(t, 0, 0.75));
    FIELD = h ? 650 : 600;
    ctx.fillStyle = ACCENT;
    ctx.fillRect(0, 0, W, FIELD * k);
    var y;
    if (h) {
      var size = 300, L = valueLayout(ctx, h.value, size, 800, -0.035);
      if (L.w > CW) size = Math.floor(size * CW / L.w);
      var ts = 46, lines = wrap(ctx, h.text, 700, ts, -0.01, CW);
      if (lines.length > 2) { ts = 38; lines = wrap(ctx, h.text, 700, ts, -0.01, CW).slice(0, 3); }
      y = 190 + size * 0.73;
      value(ctx, h.value, M - size * 0.03, y, size, {at: 0.45, color: INK}, t);
      y += 84;
      riseLines(ctx, lines, M, y, ts * 1.2, {at: 0.8, size: ts, weight: 700, track: -0.01}, t);
      if (h.name) {
        var lab = h.label + (D.lang === 'fr' ? '\u00a0: ' : ': ');
        setFont(ctx, 600, 30, 0);
        var lw = measure(ctx, lab);
        rise(ctx, lab, M, FIELD - 52, {at: 1.2, size: 30, weight: 600, color: 'rgba(17,17,17,.72)'}, t);
        rise(ctx, h.name, M + lw, FIELD - 52, {at: 1.3, size: 30, weight: 800}, t);
      }
    } else {
      var ts = fit(ctx, D.intro.title, 800, -0.04, CW, 200);
      rise(ctx, D.intro.title, M, FIELD - 150, {at: 0.45, size: ts, weight: 800, track: -0.04}, t);
      rise(ctx, D.intro.dates, M, FIELD - 70, {at: 0.7, size: 30, weight: 500, color: 'rgba(17,17,17,.72)'}, t);
    }
    // stats, one per row between hairlines
    y = FIELD + 24;
    D.stats.forEach(function (st, i) {
      var at = 1.35 + i * 0.13;
      rule(ctx, M, y, CW, {at: at, alpha: 0.18}, t);
      var lines = wrap(ctx, st.label, 500, 32, 0, CW - 330).slice(0, 2);
      value(ctx, st.value, M - 2, y + 82, 76, {at: at + 0.05, color: i === 0 && !h ? ACCENT : INK, count: 1.3}, t);
      var ly = lines.length === 1 ? y + 72 : y + 54;
      riseLines(ctx, lines, M + 330, ly, 40, {at: at + 0.12, size: 32, weight: 500}, t);
      y += 112;
    });
    rule(ctx, M, y, CW, {at: 1.8, alpha: 0.18}, t);
    // where new users come from, as one bar
    var cs = D.card_sources;
    if (cs) {
      y += 62;
      rise(ctx, cs.caption, M, y, {at: 2.0, size: 24, weight: 600, color: MUTED, track: 0.01}, t);
      y += 28;
      var x = M, shades = [ACCENT, INK, 'rgba(17,17,17,.5)', 'rgba(17,17,17,.26)', 'rgba(17,17,17,.13)'];
      cs.items.forEach(function (it, i) {
        var g = outExpo(phase(t, 2.15 + i * 0.12, 0.8)), w = CW * it.share;
        if (g > 0) { ctx.fillStyle = shades[Math.min(i, 4)]; ctx.fillRect(x, y, Math.max(2, (w - 3) * g), 26); }
        x += w;
      });
      y += 66;
      cs.items.slice(0, 4).forEach(function (it, i) {
        var cx = M + (i % 2) * (CW / 2 + 20), cy = y + Math.floor(i / 2) * 44, a = phase(t, 2.5 + i * 0.08, 0.5);
        if (a <= 0) return;
        ctx.globalAlpha = a;
        ctx.fillStyle = shades[Math.min(i, 4)];
        ctx.fillRect(cx, cy - 18, 18, 18);
        ctx.globalAlpha = 1;
        rise(ctx, it.label, cx + 32, cy, {at: 2.5 + i * 0.08, size: 26, weight: 500}, t);
        rise(ctx, it.text, cx + CW / 2 - 20, cy, {at: 2.5 + i * 0.08, size: 26, weight: 700, align: 'right'}, t);
      });
    }
    setFont(ctx, 500, 22, 0);
    var fw = measure(ctx, D.footer);
    setFont(ctx, 700, 22, 0);
    var oneLine = fw + measure(ctx, D.repo) + 40 <= CW;
    rise(ctx, D.footer, M, oneLine ? H - 64 : H - 96, {at: 2.8, size: 22, weight: 500, color: MUTED}, t);
    rise(ctx, D.repo, oneLine ? W - M : M, H - 64, {at: 2.9, size: 22, weight: 700, align: oneLine ? 'right' : 'left'}, t);
  }

  // ------------------------------------------------------------------ timeline
  var S = [], WIPE = 0.75, OUT = 0.4;     // seconds: colour change, and how long before the end things leave
  if (D.film === 'card') {
    S.push({name: 'card', dur: 6.5, draw: card, wipe: false});
  } else {
    S.push({name: 'intro', dur: 4.3, draw: intro});
    if (D.headline) S.push({name: 'headline', dur: 5.1, draw: headline});
    if (D.growth) S.push({name: 'growth', dur: 5.9, draw: growth});
    if (D.sources || D.retention) S.push({name: 'sources', dur: 6.6, draw: sources});
    S.push({name: 'outro', dur: 5.2, draw: outro});
  }
  var DUR = 0;
  S.forEach(function (s, i) { s.start = DUR; s.c = palette(D.film === 'card' ? 0 : i); DUR += s.dur; });

  function sceneAt(t) {
    for (var i = S.length - 1; i > 0; i--) if (t >= S[i].start) return i;
    return 0;
  }
  function folio(ctx, i, t) {
    var lt = t - S[i].start, a = clamp(t / 0.6);
    ctx.globalAlpha = a;
    setFont(ctx, 700, 24, 0.12);
    ctx.fillStyle = INK;
    ctx.textAlign = 'left'; ctx.fillText(D.folio.left.toUpperCase(), M, 96);
    ctx.textAlign = 'right'; ctx.fillText(D.folio.right.toUpperCase(), W - M, 96);
    ctx.globalAlpha = 1;
    if (D.film === 'card') return;
    if (S[i].name !== 'outro') {
      ctx.globalAlpha = a;
      setFont(ctx, 600, 24, 0.02);
      ctx.textAlign = 'left'; ctx.fillText(D.repo, M, H - 84);
      ctx.globalAlpha = 1;
    }
    var pad = function (n) { return (n < 10 ? '0' : '') + n + ' / ' + (S.length < 10 ? '0' : '') + S.length; };
    if (i > 0 && lt < 0.6) {
      rise(ctx, pad(i), W - M, H - 84, {at: -1, out: 0, size: 24, weight: 600, track: 0.04, align: 'right'}, lt);
      rise(ctx, pad(i + 1), W - M, H - 84, {at: 0.1, dur: 0.6, size: 24, weight: 600, track: 0.04, align: 'right'}, lt);
    } else {
      rise(ctx, pad(i + 1), W - M, H - 84, {at: -1, size: 24, weight: 600, track: 0.04, align: 'right'}, 1);
    }
  }
  function draw(ctx, t) {
    t = Math.max(0, Math.min(DUR - 1e-6, t));
    var i = sceneAt(t), s = S[i], lt = t - s.start;
    ctx.save();
    var k = i > 0 ? inOutQuart(phase(lt, 0, WIPE)) : 1;
    if (k < 1) {                                   // the last scene keeps leaving under the new colour
      var prev = S[i - 1];
      ctx.fillStyle = prev.c.bg; ctx.fillRect(0, 0, W, H);
      prev.draw(ctx, prev.dur + lt, prev);
    }
    ctx.fillStyle = s.c.bg;                        // the new colour comes up from the bottom
    ctx.fillRect(0, H * (1 - k), W, H * k + 1);
    ctx.save();
    if (k < 1) { ctx.beginPath(); ctx.rect(0, H * (1 - k), W, H * k + 1); ctx.clip(); }
    s.draw(ctx, lt, s);
    ctx.restore();
    folio(ctx, i, t);
    ctx.restore();
  }
  function posterTime(i) {
    var s = S[i];
    return D.film === 'card' || s.name === 'outro' ? s.start + s.dur - 0.05 : s.start + s.dur - OUT - 0.05;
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
  function mp4(samples, avcC, w, h, fps) {
    var n = samples.length, scale = fps * 1000, delta = 1000, ms = Math.round(n * 1000 / fps);
    var matrix = [].concat(u32(0x10000), u32(0), u32(0), u32(0), u32(0x10000), u32(0), u32(0), u32(0), u32(0x40000000));
    var keys = [], sizes = [], i;
    for (i = 0; i < n; i++) { sizes = sizes.concat(u32(samples[i].data.length)); if (samples[i].key) keys = keys.concat(u32(i + 1)); }
    var ftyp = box('ftyp', ascii('isom'), u32(0x200), ascii('isom'), ascii('iso2'), ascii('avc1'), ascii('mp41'));
    function moov(offset) {
      var stbl = box('stbl',
        full('stsd', 0, 0, u32(1), box('avc1', zeros(6), u16(1), zeros(16), u16(w), u16(h), u32(0x480000),
             u32(0x480000), u32(0), u16(1), zeros(32), u16(0x18), u16(0xffff), box('avcC', avcC))),
        full('stts', 0, 0, u32(1), u32(n), u32(delta)),
        full('stss', 0, 0, u32(keys.length / 4), keys),
        full('stsc', 0, 0, u32(1), u32(1), u32(n), u32(1)),
        full('stsz', 0, 0, u32(0), u32(n), sizes),
        full('stco', 0, 0, u32(1), u32(offset)));
      var minf = box('minf', full('vmhd', 0, 1, zeros(8)),
                     box('dinf', full('dref', 0, 0, u32(1), full('url ', 0, 1))), stbl);
      var mdia = box('mdia', full('mdhd', 0, 0, u32(0), u32(0), u32(scale), u32(n * delta), u16(0x55c4), u16(0)),
                     full('hdlr', 0, 0, u32(0), ascii('vide'), zeros(12), ascii('VideoHandler'), [0]), minf);
      var tkhd = full('tkhd', 0, 3, u32(0), u32(0), u32(1), u32(0), u32(ms), zeros(8), zeros(8), matrix,
                      u32(w * 65536), u32(h * 65536));
      var mvhd = full('mvhd', 0, 0, u32(0), u32(0), u32(1000), u32(ms), u32(0x10000), u16(0x100), zeros(10),
                      matrix, zeros(24), u32(2));
      return box('moov', mvhd, box('trak', tkhd, mdia));
    }
    var size = 0;
    for (i = 0; i < n; i++) size += samples[i].data.length;
    var head = moov(0), mv = moov(ftyp.length + head.length + 8);
    return new Blob([ftyp, mv, new Uint8Array(u32(size + 8).concat(ascii('mdat')))].concat(
      samples.map(function (s) { return s.data; })), {type: 'video/mp4'});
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
    return mp4(samples, avcC, W, H, FPS);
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

  // ------------------------------------------------------------------ page
  var view = document.getElementById('film'), vctx = view.getContext('2d');
  var bars = document.querySelectorAll('.bars i');
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var now = reduce ? posterTime(0) : 0, origin = null, playing = !reduce;
  function seek(t, play) { now = Math.max(0, Math.min(DUR, t)); origin = null; playing = play && !reduce; }
  function go(step) {
    var i = Math.max(0, Math.min(S.length - 1, sceneAt(now) + step));
    seek(reduce ? posterTime(i) : S[i].start, true);
  }
  function tick(ts) {
    if (playing) {
      if (origin === null) origin = ts - now * 1000;
      now = (ts - origin) / 1000;
      if (now >= DUR) { now = DUR; playing = false; }
    }
    draw(vctx, now);
    var i = sceneAt(now);
    for (var b = 0; b < bars.length; b++) {
      bars[b].style.width = (b < i ? 100 : b > i ? 0 : 100 * clamp((now - S[i].start) / S[i].dur)) + '%';
    }
    requestAnimationFrame(tick);
  }
  view.addEventListener('click', function (e) {
    if (D.film === 'card') { seek(0, true); return; }
    var r = view.getBoundingClientRect();
    go(e.clientX - r.left < r.width / 3 ? -1 : 1);
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'ArrowRight') go(1);
    if (e.key === 'ArrowLeft') go(-1);
    if (e.key === ' ') { e.preventDefault(); if (now >= DUR) seek(0, true); else { playing = !playing; origin = null; } }
  });
  function download(blob, name) {
    var a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = name;
    document.body.appendChild(a); a.click(); a.remove();
  }
  var replay = document.getElementById('replay'), saveVideo = document.getElementById('video'),
      savePng = document.getElementById('png');
  if (replay) replay.addEventListener('click', function () { seek(0, true); });
  if (savePng) savePng.addEventListener('click', function () {
    S.forEach(function (s, i) {
      setTimeout(function () {
        stillCanvas(i).toBlob(function (b) { download(b, D.file + (S.length > 1 ? '-' + (i + 1) : '') + '.png'); }, 'image/png');
      }, i * 350);
    });
  });
  if (saveVideo) saveVideo.addEventListener('click', async function () {
    var label = saveVideo.textContent;
    saveVideo.disabled = true;
    try {
      var blob = await encode(function (p) { saveVideo.textContent = D.ui.encoding + ' ' + Math.round(p * 100) + ' %'; });
      download(blob, D.file + '.mp4');
    } catch (e) {
      alert(e.message);
    }
    saveVideo.textContent = label;
    saveVideo.disabled = false;
  });

  window.wrapped = {
    ready: true,
    duration: DUR,
    scenes: S.map(function (s) { return s.name; }),
    posters: function () { return S.map(function (s, i) { return stillCanvas(i).toDataURL('image/png'); }); },
    frame: function (t) { var c = document.createElement('canvas'); c.width = W; c.height = H; draw(c.getContext('2d'), t); return c.toDataURL('image/png'); },
    video: async function () { return base64(await encode()); }
  };
  requestAnimationFrame(tick);
})();
