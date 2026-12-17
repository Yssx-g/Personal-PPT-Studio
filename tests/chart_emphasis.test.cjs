'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const {compile} = require('../engine/compile.cjs');
const svg = require('../engine/svg.cjs');
const writePresentation = require('../engine/pptx.cjs');
const theme = require('../themes/academic.json');

function make(options = {}) {
  const block = {id: 'a', type: 'chart', labels: ['甲', '乙', '丙', '丁'],
    values: [65, 100, 75, 80], max: 100, unit: '%', ...options};
  return compile({title: '示例', slides: [{id: 's', title: '图表', notes: '', blocks: [block]}]},
    {slides: [{id: 's', regions: [{id: 'a', box: [100, 100, 1000, 500]}]}]}, theme, __dirname);
}

test('legacy charts use the entire width and a single accent', () => {
  const xml = svg(make().slides[0], theme.font);
  assert.match(xml, /x2="1100"/);
  assert.equal(xml.split('fill="' + theme.accent + '"').length - 1, 4);
  assert.doesNotMatch(xml, /stroke-dasharray/);
});

test('chart emphasis rejects invalid indices and references', () => {
  for (const highlight of [[], [-1], [1.5], [4], [1, 1]]) assert.throws(() => make({highlight}));
  for (const reference of [-1, 0, 101]) assert.throws(() => make({reference}));
});

test('native chart and SVG agree on emphasized bars, reference and literal units', async t => {
  const scene = make({highlight: [1, 3], reference: 80});
  const xml = svg(scene.slides[0], theme.font);
  const colors = [theme.muted, theme.accent, theme.muted, theme.accent];
  assert.deepEqual([...xml.matchAll(/<rect [^>]*fill="([^"]+)"/g)].slice(1).map(m => m[1]), colors);
  assert.equal(xml.match(/>80%<\/tspan>/g).length, 2);
  // 75% label crosses the guide, so the line must break around it.
  const guides = [...xml.matchAll(/<line [^>]*y1="([^"]+)"[^>]*stroke-dasharray/g)];
  assert.equal(guides.length, 2);
  const expectedY = 600 - 2.2 * theme.sizes.caption - 0.8 * (500 - 3.85 * theme.sizes.caption);
  assert.ok(guides.every(m => Math.abs(Number(m[1]) - expectedY) < 0.001));

  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'chart-test-'));
  t.after(() => fs.rmSync(dir, {recursive: true, force: true}));
  const file = path.join(dir, 'test.pptx');
  await writePresentation(scene, file);
  const read = entry => execFileSync('python3', ['-c',
    'import sys,zipfile;sys.stdout.buffer.write(zipfile.ZipFile(sys.argv[1]).read(sys.argv[2]))',
    file, entry], {encoding: 'utf8'});
  const chart = read('ppt/charts/chart1.xml');
  assert.match(chart, /<c:barChart>/);
  assert.match(chart, /<c:manualLayout>/);
  assert.equal(chart.match(/<c:ser>/g).length, 1);
  assert.deepEqual([...chart.matchAll(/<c:dPt>.*?<a:srgbClr val="([^"]+)"/g)].map(m => '#' + m[1]), colors);
  const slide = read('ppt/slides/slide1.xml');
  assert.match(slide, /<a:t>80%<\/a:t>/);
  assert.equal(slide.split('y="' + Math.round(expectedY * 9525) + '"').length - 1, 2);
});

test('budget guide clears adjacent decimal labels after native font substitution', () => {
  const scene = make({labels:['Q20','Q40','Q60','Q75','Q85','Q95'],
    values:[105.5,173.5,231.6,304,409.1,726.2], max:800, reference:250,
    highlight:[2], unit:' kB'});
  const e = scene.slides[0].elements.find(item => item.type === 'chart');
  const {segments, plotW} = svg.chartLayout({...e, h:334}, theme.font);
  assert.ok(segments.length >= 2);
  const center = e.x + 1.5 * plotW / e.values.length;
  for (const [x, width] of segments)
    assert.ok(x + width <= center - 2.3 * e.size || x >= center + 2.3 * e.size);
});
