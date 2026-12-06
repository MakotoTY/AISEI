// Headless port of extract/01–03 (browser console scripts) of the original pipeline.
// Same pdf.js version (3.11.174) and the same coordinate rules, so the CSVs are byte-identical
// (checked against sha256_no_bom in sources.json).
// Usage: node extract_pdf.cjs <joyo_2010|mext_onkun_2017|bunka_freq_v1_3> <in.pdf> <out.csv>
const fs = require('fs');
const path = require('path');
const pdfjsLib = require('pdfjs-dist/legacy/build/pdf.js');

const CMAPS = path.join(path.dirname(require.resolve('pdfjs-dist/package.json')), 'cmaps') + path.sep;

async function loadPdfItems(file) {
  const doc = await pdfjsLib.getDocument({ data: new Uint8Array(fs.readFileSync(file)), cMapUrl: CMAPS, cMapPacked: true, verbosity: 0 }).promise;
  const pages = [];
  for (let p = 1; p <= doc.numPages; p++) {
    const tc = await (await doc.getPage(p)).getTextContent();
    pages.push(tc.items.filter(i => i.str.trim()).map(i => ({ s: i.str, x: Math.round(i.transform[4]), y: Math.round(i.transform[5]), h: Math.round(i.height) })));
  }
  return pages;
}

function toCSV(rows) {
  const q = v => { v = String(v ?? ''); return /[",\r\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; };
  return '﻿' + rows.map(r => r.map(q).join(',')).join('\r\n') + '\r\n';
}

// 常用漢字表（平成22年内閣告示第2号）. Expect 2,136 kanji, 4,388 readings.
function joyo(pages) {
  const ents = [];
  pages.forEach((items, pi) => {
    for (const it of items) {
      if (it.h >= 16 && it.x < 112 && [...it.s].length === 1 && /\p{Script=Han}/u.test(it.s)) { ents.push({ k: it.s, old: '', r: [], p: pi }); continue; }
      const cur = ents[ents.length - 1]; if (!cur || cur.p !== pi) continue;
      if (it.h >= 16 && it.x < 170 && /^（.+）$/.test(it.s)) cur.old = it.s.slice(1, -1);
      else if (it.h < 14 && it.x >= 168 && it.x < 235 && /^[\p{Script=Hiragana}\p{Script=Katakana}ー]+$/u.test(it.s))
        cur.r.push((it.x >= 180 ? '※' : '') + it.s);
    }
  });
  const isOn = r => /[゠-ヿ]/.test(r.replace('※', '')[0]);
  const rows = [['No.', '漢字', '旧字体', '音読み', '訓読み']];
  ents.forEach((e, i) => rows.push([i + 1, e.k, e.old, e.r.filter(isOn).join('、'), e.r.filter(r => !isOn(r)).join('、')]));
  const nr = ents.reduce((a, e) => a + e.r.length, 0);
  return { rows, check: { kanji: ents.length, readings: nr }, expect: { kanji: 2136, readings: 4388 } };
}

// 音訓の小・中・高等学校段階別割り振り表（平成29年3月）. Pages 2–50, three columns per page.
// Quirk: the heading 𠮟 is not extractable and its readings attach to 七; split them back.
function mext(pages) {
  const ents = [];
  for (let pi = 1; pi <= 49; pi++) {
    for (const o of [0, 240, 480]) {
      const its = pages[pi].filter(i => i.x >= 60 + o && i.x < 300 + o && i.y < 495);
      const ys = [...new Set(its.map(i => i.y))].sort((a, b) => b - a);
      const rows = [];
      for (const y of ys) { const g = its.filter(i => i.y === y); if (rows.length && Math.abs(rows[rows.length - 1].y - y) <= 3) rows[rows.length - 1].items.push(...g); else rows.push({ y, items: g }); }
      let cur = ents.length ? ents[ents.length - 1] : null;
      for (const r of rows) {
        const kan = r.items.find(i => i.x < 90 + o && /^\p{Script=Han}$/u.test(i.s));
        if (kan) { const g = r.items.find(i => i.x >= 90 + o && i.x < 112 + o && /^[1-6]$/.test(i.s)); cur = { k: kan.s, g: g ? +g.s : 0, r: [] }; ents.push(cur); }
        const rd = r.items.find(i => i.x >= 112 + o && i.x < 180 + o && /^[\p{Script=Hiragana}\p{Script=Katakana}ー]+$/u.test(i.s));
        const ci = r.items.find(i => i.x >= 180 + o && /○/.test(i.s));
        if (rd && cur) cur.r.push({ rd: rd.s, sp: rd.x >= 125 + o, st: !ci ? '?' : (ci.x < 213 + o ? '小' : ci.x < 253 + o ? '中' : '高') });
      }
    }
  }
  const seven = ents.find(e => e.k === '七');
  if (ents.length === 2135 && seven && seven.r.some(x => x.rd === 'シツ')) {
    ents.splice(ents.indexOf(seven) + 1, 0, { k: '𠮟', g: 0, r: seven.r.filter(x => ['シツ', 'しかる'].includes(x.rd)) });
    seven.r = seven.r.filter(x => !['シツ', 'しかる'].includes(x.rd));
  }
  const rows = [['漢字', '学年(2017年告示の学年別漢字配当表、0=小学校で配当なし)', '音訓', '学校段階', '特別な音訓(一字下げ)']];
  ents.forEach(e => e.r.forEach(x => rows.push([e.k, e.g, x.rd, x.st, x.sp ? '○' : ''])));
  return { rows, check: { kanji: ents.length, readings: rows.length - 1, unknown_stage: rows.filter(r => r[3] === '?').length },
           expect: { kanji: 2136, readings: 4388, unknown_stage: 0 } };
}

// 漢字出現頻度表 順位対照表（Ver.1.3）. Ranking table from page 4.
function bunka(pages) {
  const out = [['凸版(3)書籍順位', '漢字', '種類(当時)', '表外漢字字体表No.', '新聞(朝日)順位', '新聞(読売)順位', 'ウェブデータA順位', '凸版(3)第2部順位', '新聞常用漢字等']];
  for (const items of pages.slice(3)) {
    const its = items.filter(i => i.y < 730);
    const ys = [...new Set(its.map(i => i.y))].sort((a, b) => b - a);
    const groups = [];
    for (const y of ys) { const g = its.filter(i => i.y === y); if (groups.length && Math.abs(groups[groups.length - 1].y - y) <= 2) groups[groups.length - 1].items.push(...g); else groups.push({ y, items: g }); }
    for (const g of groups) {
      const rk = g.items.find(i => i.x < 92 && /^\d+$/.test(i.s)); if (!rk) continue;
      const col = (a, b) => { const it = g.items.find(i => i.x >= a && i.x < b); return it ? it.s : ''; };
      out.push([+rk.s, col(90, 125), col(125, 150), col(150, 190), col(190, 222), col(222, 254), col(254, 286), col(286, 318), col(318, 350)]);
    }
  }
  return { rows: out, check: { rows: out.length - 1 }, expect: { rows: 3506 } };
}

const TABLES = { joyo_2010: joyo, mext_onkun_2017: mext, bunka_freq_v1_3: bunka };

(async () => {
  const [id, pdf, csv] = process.argv.slice(2);
  if (!TABLES[id] || !pdf || !csv) { console.error('usage: node extract_pdf.cjs <' + Object.keys(TABLES).join('|') + '> <in.pdf> <out.csv>'); process.exit(2); }
  const { rows, check, expect } = TABLES[id](await loadPdfItems(pdf));
  fs.writeFileSync(csv, toCSV(rows));
  const ok = Object.keys(expect).every(k => check[k] === expect[k]);
  console.error(`${id}: ${JSON.stringify(check)} expected ${JSON.stringify(expect)} ${ok ? 'OK' : 'NG'}`);
  process.exit(ok ? 0 : 1);
})();
