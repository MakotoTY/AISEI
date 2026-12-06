#!/usr/bin/env python3
"""出力 kanji_levels.csv を、手元にある参照用の級別漢字リスト（市販教材など）と照合する。

参照用リストは配布しない前提。各ファイルは「漢字」列を持つCSV（他の列は無視）。

使い方
  python3 validate.py --levels out/kanji_levels.csv --bench N3=path/n3.csv --bench N2=path/n2.csv --bench N1=path/n1.csv
"""
import argparse, collections, csv, json

LEVELS = ['N5', 'N4', 'N3', 'N2', 'N1']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--levels', required=True)
    ap.add_argument('--bench', action='append', required=True, help='LEVEL=path（複数指定）')
    ap.add_argument('--kanji-column', default='漢字')
    a = ap.parse_args()
    out = {}
    with open(a.levels, encoding='utf-8-sig') as fh:
        for r in csv.DictReader(fh):
            out[r['kanji']] = r
    bench = {}
    for spec in a.bench:
        lv, path = spec.split('=', 1)
        with open(path, encoding='utf-8-sig') as fh:
            for r in csv.DictReader(fh):
                bench.setdefault(r[a.kanji_column].strip(), lv)
    res = {'bench_size': len(bench), 'by_level': {}}
    tot = collections.Counter()
    for lv in sorted(set(bench.values()), key=LEVELS.index):
        ks = [k for k, v in bench.items() if v == lv]
        c = collections.Counter()
        for k in ks:
            r = out.get(k)
            c['n'] += 1
            if not r:
                c['not_in_output'] += 1
                continue
            c['exact'] += r['level'] == lv
            c['primary_or_sub'] += lv in (r['level'], r['level_sub'])
            c['adjacent_or_better'] += abs(LEVELS.index(r['level']) - LEVELS.index(lv)) <= 1
        tot.update(c)
        res['by_level'][lv] = {k: c[k] for k in ('n', 'exact', 'primary_or_sub', 'adjacent_or_better', 'not_in_output')}
    n = tot['n']
    res['overall'] = {
        'coverage': round((n - tot['not_in_output']) / n, 4),
        'exact': round(tot['exact'] / n, 4),
        'primary_or_sub': round(tot['primary_or_sub'] / n, 4),
        'adjacent_or_better': round(tot['adjacent_or_better'] / n, 4),
    }
    inr = n - tot['not_in_output']
    res['within_output'] = {'exact': round(tot['exact'] / inr, 4), 'primary_or_sub': round(tot['primary_or_sub'] / inr, 4)}
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
