#!/usr/bin/env python3
"""EDRDG の XML 配布ファイルから、パイプラインに必要な最小限の表を作る。

入力（https://www.edrdg.org/ から入手。CC BY-SA 4.0）
  kanjidic2.xml(.gz)   KANJIDIC2
  JMdict_e.xml(.gz) または JMdict.xml(.gz)
  JMnedict.xml(.gz)

出力
  kanjidic_min.csv  literal,jlpt_old,grade,freq,jis208_variants
      jlpt_old : 旧日本語能力試験の級（1〜4、空欄=なし）
      grade    : KANJIDIC2 の grade（9・10 = 人名用漢字）
      jis208_variants : JIS X 0208 にある異体字（空白区切り）
  char_counts.csv   char,jmdict_keb,jmnedict_keb
      各文字を含む見出し表記（<keb>）の数。名前らしさの判定に使う。

使い方
  python3 extract_edrdg.py --kanjidic kanjidic2.xml.gz --jmdict JMdict_e.xml.gz \
      --jmnedict JMnedict.xml.gz --out work/
"""
import argparse, collections, csv, gzip, os
import xml.etree.ElementTree as ET


def _open(path):
    return gzip.open(path, 'rb') if path.endswith('.gz') else open(path, 'rb')


def kanjidic(path, out):
    rows, code2lit, var_codes = [], {}, {}
    for _, el in ET.iterparse(_open(path), events=('end',)):
        if el.tag != 'character':
            continue
        lit = el.findtext('literal')
        misc = el.find('misc')
        jlpt = misc.findtext('jlpt') if misc is not None else None
        grade = misc.findtext('grade') if misc is not None else None
        freq = misc.findtext('freq') if misc is not None else None
        for cp in el.iter('cp_value'):
            if cp.get('cp_type') == 'jis208':
                code2lit[cp.text] = lit
        var_codes[lit] = [v.text for v in (misc.iter('variant') if misc is not None else [])
                          if v.get('var_type') == 'jis208']
        rows.append([lit, jlpt or '', grade or '', freq or ''])
        el.clear()
    with open(os.path.join(out, 'kanjidic_min.csv'), 'w', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['literal', 'jlpt_old', 'grade', 'freq', 'jis208_variants'])
        for lit, j, g, f in rows:
            vs = [code2lit[c] for c in var_codes.get(lit, []) if c in code2lit]
            w.writerow([lit, j, g, f, ' '.join(vs)])
    return len(rows)


def keb_counts(path):
    cnt = collections.Counter()
    for _, el in ET.iterparse(_open(path), events=('end',)):
        if el.tag == 'keb':
            for ch in set(el.text or ''):
                cnt[ch] += 1
        elif el.tag == 'entry':
            el.clear()
    return cnt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--kanjidic', required=True)
    ap.add_argument('--jmdict', required=True)
    ap.add_argument('--jmnedict', required=True)
    ap.add_argument('--out', default='work')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    n = kanjidic(a.kanjidic, a.out)
    v, m = keb_counts(a.jmdict), keb_counts(a.jmnedict)
    with open(os.path.join(a.out, 'char_counts.csv'), 'w', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['char', 'jmdict_keb', 'jmnedict_keb'])
        for ch in sorted(set(v) | set(m)):
            w.writerow([ch, v.get(ch, 0), m.get(ch, 0)])
    print(f'kanjidic_min.csv: {n} 字 / char_counts.csv: {len(set(v) | set(m))} 字')


if __name__ == '__main__':
    main()
