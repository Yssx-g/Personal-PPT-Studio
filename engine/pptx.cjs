'use strict';
const {chartNumbers} = require('./numbers.cjs');

const PptxGenJS = require('pptxgenjs');
const {chartLayout} = require('./svg.cjs');
const sharp = require('sharp');

// Scene coordinates are CSS pixels. PowerPoint geometry is in inches, type in pt.
const inch = px => px / 96;
const pt = px => px * 0.75;
const rgb = color => color.replace(/^#/, '');
const box = ({x, y, w, h, id}) => ({
  x: inch(x), y: inch(y), w: inch(w), h: inch(h), objectName: id
});

async function placeImage(slide, element) {
  const {src, x, y, w, h, id} = element;
  const {width, height, format} = await sharp(src).metadata();
  if (!['jpeg', 'png'].includes(format) || !width || !height)
    throw new Error('Unsupported image: ' + src);
  const scale = Math.min(w / width, h / height);
  const iw = width * scale, ih = height * scale;
  slide.addImage({
    path: src, altText: element.alt || id,
    ...box({id, x: x + (w - iw) / 2, y: y + (h - ih) / 2, w: iw, h: ih})
  });
}

function placeTable(slide, e, font) {
  const rows = e.rows.map((row, index) => row.map((value, column) => ({
    text: String(value),
    options: {
      align: column ? "center" : "left", bold: index === 0, fill: {color: rgb(index ? e.fill : e.accent)},
      color: rgb(index ? e.color : e.headerColor)
    }
  })));
  slide.addTable(rows, {
    ...box(e), autoPage: false, fontFace: font, fontSize: pt(e.size),
    lang: 'zh-CN', align: 'left', valign: 'middle', margin: [0, 0.12, 0, 0.12],
    rowH: inch(e.h) / rows.length,
    border: {type: 'solid', pt: 0.5, color: rgb(e.accent)}
  });
}

function placeChart(deck, slide, e, font) {
  const size = pt(e.size);
  const ink = rgb(e.color);
  // Treat units (including %) as literals, never scale the source data.
  const format = chartNumbers(e).format + (e.unit ? '"' + e.unit.replace(/"/g, '""') + '"' : '');
  const {colors, base, plotH, plotW, ry, segments} = chartLayout(e, font);
  slide.addChart(deck.ChartType.bar, [{
    name: e.unit || '数值', labels: [...e.labels], values: [...e.values]
  }], {
    ...box(e), barDir: 'col', barGrouping: 'clustered',
    showLegend: false, showTitle: false, showValue: true,
    ...(segments && {layout: {x: 0, y: (base - plotH - e.y) / e.h, w: plotW / e.w, h: plotH / e.h}}),
    chartColors: e.highlight ? colors.map(rgb) : [rgb(e.accent)], gapSizePct: 150,
    catAxisLabelFontFace: font, catAxisLabelFontSize: size, catAxisLabelColor: ink,
    catAxisLineShow: true, catAxisLineColor: ink, catAxisMajorTickMark: 'none',
    valAxisLineShow: false, valAxisLabelPos: 'none', valAxisMajorTickMark: 'none',
    valAxisMinVal: 0, valAxisMaxVal: e.max,
    catAxisLabelRotate: 0, catAxisLabelPos: 'low',
    catAxisLabelFrequency: 1, valAxisLabelFontFace: font,
    valGridLine: {style: 'none'}, catGridLine: {style: 'none'},
    dataLabelPosition: 'outEnd', dataLabelFormatCode: format, dataLabelColor: ink,
    dataLabelFontFace: font, dataLabelFontSize: size, dataLabelFontBold: true,
    lang: 'zh-CN'
  });
  if (segments) {
    // Separate editable annotations keep the workbook's single source series intact.
    segments.forEach(([x, w], i) => slide.addShape(deck.ShapeType.line, {
      ...box({id: e.id + '-reference-' + i, x, y: ry, w, h: 0}),
      line: {color: ink, width: pt(2), dashType: 'dash'}
    }));
    slide.addText(String(e.reference) + e.unit, {
      ...box({id: e.id + '-reference-label', x: e.x + plotW, y: ry - e.size * 0.8,
        w: e.referenceWidth, h: e.size * 1.6}),
      fontFace: font, fontSize: size, color: ink, bold: true, lang: 'zh-CN',
      margin: 0, align: 'right', valign: 'middle', wrap: false
    });
  }
}

module.exports = async function writePresentation(scene, outputPath) {
  const deck = new PptxGenJS();
  const {font} = scene;
  deck.layout = 'LAYOUT_WIDE';
  deck.title = scene.title;
  deck.author = 'Personal PPT Studio';
  deck.theme = {headFontFace: font, bodyFontFace: font, lang: 'zh-CN'};
  for (const page of scene.slides) {
    const slide = deck.addSlide();
    slide.background = {color: rgb(page.bg)};
    if (page.notes) slide.addNotes(page.notes);
    for (const e of page.elements) {
      switch (e.type) {
        case 'text':
          slide.addText(e.text, {
            ...box(e), objectName: e.role && e.role !== 'Body' ? e.role : e.id,
            fontFace: font, lang: 'zh-CN', fontSize: pt(e.size), bold: !!e.bold,
            color: rgb(e.color), align: e.align || 'left', valign: 'top',
            margin: 0, paraSpaceBefore: 0, paraSpaceAfter: 0, wrap: false,
            lineSpacing: pt(e.size * 1.4), breakLine: false
          });
          break;
        case 'rect':
          slide.addShape(deck.ShapeType.rect, {
            ...box(e), fill: {color: rgb(e.fill)}, line: {transparency: 100}
          });
          break;
        case 'line':
          slide.addShape(deck.ShapeType.line, {
            ...box(e), line: {color: rgb(e.color), width: pt(e.stroke)}
          });
          break;
        case 'image': await placeImage(slide, e); break;
        case 'table': placeTable(slide, e, font); break;
        case 'chart': placeChart(deck, slide, e, font); break;
        default: throw new Error('Unsupported PPTX element: ' + e.type);
      }
    }
  }
  await deck.writeFile({fileName: outputPath, compression: true});
};
