// SPDX-License-Identifier: GPL-3.0-or-later
// WCAG 2.x contrast audit, evaluated in the page by tests/test_ui.py.
// For every visible text node: colour (or SVG fill) against the effective background
// (ancestor backgrounds composited with their alpha; for SVG text, the topmost <rect> under its centre).
// Returns the nodes below 4.5:1 (3:1 for large text: >= 24px, or bold >= 18.66px), WCAG 2.1 SC 1.4.3.
() => {
  const parse = s => { const c = s.match(/color\(srgb ([^)]+)\)/); if (c) { const p = c[1].split(/[ \/]+/).filter(Boolean).map(Number); return [p[0] * 255, p[1] * 255, p[2] * 255, p.length > 3 ? p[3] : 1]; } const m = s.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,\/]+/).filter(Boolean).map(Number); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; };
  const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  const blend = (top, bot) => { const a = top[3]; return [top[0] * a + bot[0] * (1 - a), top[1] * a + bot[1] * (1 - a), top[2] * a + bot[2] * (1 - a), 1]; };
  const bgOf = el => { const stack = []; for (let e = el; e; e = e.parentElement) { if (e instanceof SVGElement && e.tagName !== 'svg') continue; const cs = getComputedStyle(e); const c = parse(cs.backgroundColor); if (c && c[3] > 0) { stack.push(c); if (c[3] >= 1) break; } } let b = [255, 255, 255, 1]; if (!stack.length || stack[stack.length - 1][3] < 1) b = parse(getComputedStyle(document.body).backgroundColor) || b; for (let i = stack.length - 1; i >= 0; i--) b = blend(stack[i], b); return b; };
  const out = [];
  const seen = new Set();
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n;
  while ((n = walker.nextNode())) {
    if (!n.textContent.trim()) continue;
    const el = n.parentElement; if (!el || seen.has(el)) continue; seen.add(el);
    const r = el.getBoundingClientRect(); if (!r.width || !r.height) continue;
    const cs = getComputedStyle(el);
    if (cs.visibility === 'hidden' || +cs.opacity === 0) continue;
    if (el.closest('[hidden]') || el.closest('option')) continue;
    if (el.closest('button:disabled')) continue;
    let fg = el instanceof SVGElement ? parse(cs.fill) : parse(cs.color);
    if (!fg) continue;
    let bg = bgOf(el);
    let sib = null;
    if (el instanceof SVGElement) {
      const t = el.getBoundingClientRect(), cx = t.x + t.width / 2, cy = t.y + t.height / 2;
      for (const r of el.ownerSVGElement.querySelectorAll('rect')) { if (r.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_PRECEDING) continue; const b = r.getBoundingClientRect(); if (cx > b.x && cx < b.right && cy > b.y && cy < b.bottom) sib = r; }
    }
    if (sib) { const f = parse(getComputedStyle(sib).fill); if (f && f[3] > 0) bg = blend(f, bg); }
    fg = blend(fg, bg);
    const L1 = lum(fg), L2 = lum(bg); const ratio = (Math.max(L1, L2) + .05) / (Math.min(L1, L2) + .05);
    const size = parseFloat(cs.fontSize), bold = +cs.fontWeight >= 700;
    const large = size >= 24 || (bold && size >= 18.66);
    const need = large ? 3 : 4.5;
    if (ratio < need) out.push({ text: n.textContent.trim().slice(0, 40), sel: el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + (el.getAttribute('class') ? '.' + el.getAttribute('class').split(' ').join('.') : ''), ratio: +ratio.toFixed(2), need, fg: cs.color + '/' + cs.fill, size });
  }
  return out;
}
