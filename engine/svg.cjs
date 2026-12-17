'use strict';
const {chartNumbers} = require('./numbers.cjs');

// Stateless SVG writer. All coordinates are CSS pixels, as in the scene IR.
const fs = require('node:fs');

const entities = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&apos;' };
function escapeXML(value) {
  return String(value)
    .replace(/[^\u0009\u000A\u000D\u0020-\uD7FF\uE000-\uFFFD\u{10000}-\u{10FFFF}]/gu, '\uFFFD')
    .replace(/[&<>"']/g, ch => entities[ch]);
}

function number(value) {
  if (!Number.isFinite(value)) throw new TypeError('Expected a finite SVG coordinate');
  return Number(value.toFixed(4));
}

function paint(value) {
  if (typeof value !== 'string' || !/^#[0-9a-f]{6}$/i.test(value)) {
    throw new TypeError('SVG paint must be a #RRGGBB color');
  }
  return value;
}

function rect(x, y, w, h, fill) {
  return `<rect x="${number(x)}" y="${number(y)}" width="${number(w)}" height="${number(h)}" fill="${paint(fill)}"/>`;
}

function line(x, y, w, h, color, stroke, dashed = false) {
  return `<line x1="${number(x)}" y1="${number(y)}" x2="${number(x + w)}" y2="${number(y + h)}" stroke="${paint(color)}" stroke-width="${number(stroke)}" opacity="1"${dashed ? ' stroke-dasharray="6 4"' : ''}/>`;
}

// A fixed alphabetic baseline avoids renderer-specific dominant-baseline behavior.
// Use separate tspans for pre-wrapped lines, preserving intentional blank lines.
function textBlock(value, x, y, w, size, color, bold, align) {
  const anchor = align === 'right' ? 'end' : align === 'center' ? 'middle' : 'start';
  const left = number(x + (anchor === 'end' ? w : anchor === 'middle' ? w / 2 : 0));
  const lines = String(value).split(/\r\n?|\n/);
  const spans = lines.map((s, i) =>
    `<tspan x="${left}" y="${number(y + (1.2 + i * 1.4) * size)}">${escapeXML(s)}</tspan>`);
  return `<text xml:space="preserve" text-anchor="${anchor}" font-size="${number(size)}" font-weight="${bold ? 700 : 400}" fill="${paint(color)}">${spans.join('')}</text>`;
}

function image(e) {
  const data = fs.readFileSync(e.src);
  let mime;
  if (data.subarray(0, 8).equals(Buffer.from('89504e470d0a1a0a', 'hex'))) mime = 'image/png';
  else if (data.subarray(0, 3).equals(Buffer.from('ffd8ff', 'hex'))) mime = 'image/jpeg';
  else throw new TypeError('SVG embeds only local PNG or JPEG images');
  return `<image x="${number(e.x)}" y="${number(e.y)}" width="${number(e.w)}" height="${number(e.h)}" preserveAspectRatio="xMidYMid meet" xlink:href="data:${mime};base64,${data.toString('base64')}"/>`;
}

function table(e) {
  const { rows, x, y, w, h, size, fill, color, accent, headerColor } = e;
  const columns = rows[0]?.length;
  if (!columns || rows.some(row => row.length !== columns)) throw new Error('Expected rectangular table');
  const rowH = h / rows.length;
  const colW = w / columns;
  const padding = Math.min(11.52, colW / 10);
  const items = [rect(x, y, w, h, fill), rect(x, y, w, rowH, accent)];
  rows.forEach((row, r) => {
    const top = y + r * rowH;
    items.push(line(x, top, w, 0, accent, 0.667));
    row.forEach((cell, c) => {
      const count = String(cell).split(/\r\n?|\n/).length;
      items.push(textBlock(cell, x + c * colW + padding, top + (rowH - count * 1.4 * size) / 2 - 0.1 * size,
        colW - 2 * padding, size, r === 0 ? headerColor : color, r === 0, c ? 'center' : 'left'));
    });
  });
  items.push(line(x, y + h, w, 0, accent, 0.667));
  for (let c = 0; c <= columns; c++) items.push(line(x + c * colW, y, 0, h, accent, 0.667));
  return items.join('\n');
}

// Both renderers use the same inner plot and leave gaps around value labels.
function chartLayout(e, font) {
  const {values, x, y, w, h, size, max, reference, accent, muted} = e;
  const colors = values.map((_, i) => !e.highlight || e.highlight.includes(i) ? accent : muted);
  const base = y + h - 2.2 * size;
  if (reference === undefined) {
    const plotH = Math.min(h - 2.2 * size, (h - 3.85 * size) * max / Math.max(1e-10, ...values));
    return {colors, base, plotH, plotW: w};
  }
  const plotW = w - e.referenceWidth;
  const plotH = h - 3.85 * size;
  const step = plotW / values.length;
  const ry = base - reference / max * plotH;
  const ctx = require('@napi-rs/canvas').createCanvas(1, 1).getContext('2d');
  ctx.font = 'bold ' + size + 'px "' + font + '"';
  const segments = [];
  let start = x;
  values.forEach((v, i) => {
    const distance = (reference - v) / max * plotH;
    if (distance <= 0 || distance > 1.7 * size) return;
    const center = x + (i + 0.5) * step;
    // Native chart labels may be wider than canvas glyphs after font substitution.
    const gap = Math.min(step / 2 - 1, ctx.measureText(chartNumbers(e).label(v) + e.unit).width / 2 + size * 0.65);
    if (center - gap > start) segments.push([start, center - gap - start]);
    start = center + gap;
  });
  if (x + plotW > start) segments.push([start, x + plotW - start]);
  return {colors, base, plotH, plotW, ry, segments};
}

function chart(e, font) {
  const { labels, values, x, size, color, max, unit = '' } = e;
  if (!values.length || labels.length !== values.length || !(max > 0) ||
      values.some(v => !Number.isFinite(v) || v < 0 || v > max)) {
    throw new Error('Expected matching labels and values between zero and a positive chart maximum');
  }
  // Native PPTX uses the category axis and labeled values instead of redundant y ticks.
  const {colors, base, plotH, plotW, ry, segments} = chartLayout(e, font);
  const step = plotW / values.length;
  if (plotH <= 0 || plotW <= 0) throw new Error('Too little space for SVG chart axes');
  const items = [line(x, base, plotW, 0, color, 1)];
  values.forEach((value, i) => {
    const cx = x + i * step;
    const barHeight = (value / max) * plotH;
    const barTop = base - barHeight;
    items.push(rect(cx + 0.3 * step, barTop, step * 0.4, barHeight, colors[i]));
    items.push(textBlock(chartNumbers(e).label(value) + unit, cx, barTop - 1.6 * size, step, size, color, true, 'center'));
    items.push(textBlock(labels[i], cx, base + 0.25 * size, step, size, color, false, 'center'));
  });
  if (segments) {
    for (const [left, width] of segments)
      items.push(line(left, ry, width, 0, color, 2, true));
    items.push(textBlock(String(e.reference) + unit, x + plotW, ry - 0.8 * size,
      e.referenceWidth, size, color, true, 'right'));
  }
  return items.join('\n');
}

function draw(e, font) {
  switch (e.type) {
    case 'rect': return rect(e.x, e.y, e.w, e.h, e.fill);
    case 'line': return line(e.x, e.y, e.w, e.h, e.color, e.stroke);
    case 'text': return textBlock(e.text, e.x, e.y, e.w, e.size, e.color, e.bold, e.align);
    case 'image': return image(e);
    case 'table': return table(e);
    case 'chart': return chart(e, font);
    default: throw new TypeError(`Unsupported SVG element: ${e.type}`);
  }
}

module.exports = function renderSVG(slide, font) {
  const items = [
    '<?xml version="1.0" encoding="UTF-8"?>',
    `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 1280 720" width="1280" height="720" font-family="${escapeXML(font)}">`,
    `<title>${escapeXML(slide.title)}</title>`,
    rect(0, 0, 1280, 720, slide.bg)
  ];
  for (const e of slide.elements) {
    items.push(`<g id="${escapeXML(e.id)}">${draw(e, font)}</g>`);
  }
  return items.concat('</svg>', '').join('\n');
};

module.exports.chartLayout = chartLayout;
