#!/usr/bin/env python3
"""公的資料とオープンデータから、JLPT相当（非公式推定）の漢字レベル表を作る。

入力（raw/ は公的資料から extract/ の手順で取り出した表、work/ は extract_edrdg.py の出力）
  raw/joyo_2010.csv          常用漢字表（平成22年内閣告示第2号）         No.,漢字,旧字体,音読み,訓読み
  raw/mext_onkun_2017.csv    音訓の小・中・高等学校段階別割り振り表（平成29年3月）
                             漢字,学年,音訓,学校段階,特別な音訓
  raw/bunka_freq_v1_3.csv    文化庁「漢字出現頻度表 順位対照表（Ver.1.3）」
                             凸版(3)書籍順位,漢字,種類(当時),表外漢字字体表No.,新聞(朝日)順位,新聞(読売)順位,ウェブデータA順位,…
  raw/hyogai_2000.csv        表外漢字字体表（平成12年 国語審議会答申）
                             No.,音訓,印刷標準字体1,印刷標準字体2,簡易慣用字体,2010年改定,許容字体
  work/kanjidic_min.csv      literal,jlpt_old,grade,freq,jis208_variants
  work/char_counts.csv       char,jmdict_keb,jmnedict_keb

出力
  out/kanji_levels.csv   1字1行。level（主級）と level_sub（サブ級、任意）ほか
  out/build_report.json  件数の確認結果・パラメータ・級ごとの字数

使い方
  python3 build_levels.py --raw raw --work work --out out [--n3-size 350 --n2-size 550 ...]
"""
import argparse, collections, csv, json, math, os, sys

LEVELS = ['N5', 'N4', 'N3', 'N2', 'N1']
# 常用漢字表（告示）の字形と、一般の文字コード上の字形の対応
NORM = {'𠮟': '叱', '頰': '頬', '剝': '剥', '塡': '填'}
# KANJIDIC2 に異体字の対応がない場合の補い
MANUAL_VARIANTS = {'噓': '嘘'}
STAGE = {'小': 0, '中': 1, '高': 2}
MISSING = 9999


def read_csv(path):
    with open(path, encoding='utf-8-sig', newline='') as fh:
        return list(csv.DictReader(fh))


def norm(k):
    return NORM.get(k, k)


def check(report, name, ok, detail):
    report['checks'].append({'check': name, 'ok': bool(ok), 'detail': detail})
    if not ok:
        print(f'[NG] {name}: {detail}', file=sys.stderr)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--raw', default='raw')
    ap.add_argument('--work', default='work')
    ap.add_argument('--out', default='out')
    ap.add_argument('--n3-size', type=int, default=350, help='N3 に割り当てる字数（常用漢字のうち旧3・4級を除いた範囲の先頭から）')
    ap.add_argument('--n2-size', type=int, default=550, help='N2 に割り当てる字数（N3 の次から）')
    ap.add_argument('--sub-min-votes', type=int, default=2, help='サブ級を付けるのに必要な特徴の数（5つ中）')
    ap.add_argument('--extra-top-k', type=int, default=300, help='常用外から N1 に加える字数（0 で加えない）')
    ap.add_argument('--name-threshold', type=float, default=0.8, help='名前らしさがこの値以上の常用外の字は除く')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    report = {'params': vars(a), 'checks': []}

    # ---- 1. 常用漢字表 -------------------------------------------------
    joyo = {}
    n_read = 0
    for r in read_csv(os.path.join(a.raw, 'joyo_2010.csv')):
        k = norm(r['漢字'])
        on = [x for x in r['音読み'].split('、') if x]
        kun = [x for x in r['訓読み'].split('、') if x]
        n_read += len(on) + len(kun)
        joyo[k] = {'old': r['旧字体'], 'on': on, 'kun': kun}
    check(report, '常用漢字表: 2,136字', len(joyo) == 2136, len(joyo))
    check(report, '常用漢字表: 音訓4,388', n_read == 4388, n_read)
    old_forms = {v['old'] for v in joyo.values() if v['old']}

    # ---- 2. 音訓の段階別割り振り表（学年・学校段階） --------------------
    grade, stages = {}, collections.defaultdict(list)
    for r in read_csv(os.path.join(a.raw, 'mext_onkun_2017.csv')):
        k = norm(r['漢字'])
        grade[k] = int(list(r.values())[1])
        stages[k].append(STAGE[r['学校段階']])
    gc = collections.Counter(grade.values())
    check(report, '割り振り表: 2,136字', set(grade) == set(joyo), len(grade))
    check(report, '割り振り表: 学年別字数 80/160/200/202/193/191',
          [gc[i] for i in range(1, 7)] == [80, 160, 200, 202, 193, 191], [gc[i] for i in range(1, 7)])
    check(report, '割り振り表: 音訓4,388', sum(map(len, stages.values())) == 4388, sum(map(len, stages.values())))

    # ---- 3. KANJIDIC2（旧JLPT級・人名用・異体字） ------------------------
    kd, variants = {}, collections.defaultdict(set)
    for r in read_csv(os.path.join(a.work, 'kanjidic_min.csv')):
        kd[r['literal']] = r
        for v in r['jis208_variants'].split():
            variants[r['literal']].add(v)
    for src, dst in MANUAL_VARIANTS.items():
        variants[src].add(dst)

    def kdget(k):
        for x in [k] + [s for s, d in NORM.items() if d == k]:
            if x in kd:
                return kd[x]
        return {'jlpt_old': '', 'grade': ''}

    old_lv = {k: (int(kdget(k)['jlpt_old']) if kdget(k)['jlpt_old'] else None) for k in joyo}
    jinmei = {k for k, r in kd.items() if r['grade'] in ('9', '10')}

    # ---- 4. 表外漢字字体表 -----------------------------------------------
    hy_groups = []  # (No., set of forms)
    strip = lambda s: s.strip('（）()')
    for r in read_csv(os.path.join(a.raw, 'hyogai_2000.csv')):
        forms = {strip(r[c]) for c in ('印刷標準字体1', '印刷標準字体2', '簡易慣用字体') if strip(r[c])}
        for f in list(forms):
            forms |= variants.get(f, set())
        hy_groups.append((int(r['No.']), forms, r['2010年改定'].startswith('2010')))
    check(report, '表外漢字字体表: 1,022字', len(hy_groups) == 1022, len(hy_groups))
    check(report, '表外漢字字体表: 2010年に常用漢字へ154字', sum(m for _, _, m in hy_groups) == 154, sum(m for _, _, m in hy_groups))
    group_of = {}
    for no, forms, moved in hy_groups:
        for f in forms:
            group_of.setdefault(f, no)

    # ---- 5. 文化庁 漢字出現頻度表 順位対照表 ----------------------------
    alias = collections.defaultdict(set)
    for no, forms, _ in hy_groups:
        for f in forms:
            alias[f] |= forms
    freq = {}
    toi = lambda s: int(s) if s.strip().isdigit() else None
    for r in read_csv(os.path.join(a.raw, 'bunka_freq_v1_3.csv')):
        k = r['漢字'].rstrip('＊*')
        rec = {'book': int(r['凸版(3)書籍順位']), 'asahi': toi(r['新聞(朝日)順位']),
               'yomiuri': toi(r['新聞(読売)順位']), 'web': toi(r['ウェブデータA順位'])}
        for f in {k, norm(k)} | alias.get(k, set()):
            freq.setdefault(f, rec)
    cov = sum(k in freq for k in joyo)
    check(report, '頻度表: 常用漢字のうち2,134字以上が載っている', cov >= 2134, cov)

    # ---- 6. N5・N4 と、N3〜N1 の対象 ------------------------------------
    level, sub, votes_str = {}, {}, {}
    for k in joyo:
        if old_lv[k] == 4:
            level[k] = 'N5'
        elif old_lv[k] == 3:
            level[k] = 'N4'
    C = sorted([k for k in joyo if k not in level], key=ord)

    def g17(k):
        return grade[k] if grade[k] else 7

    def news(k):
        r = freq.get(k)
        v = [x for x in ((r or {}).get('asahi'), (r or {}).get('yomiuri')) if x]
        return sum(v) / len(v) if v else MISSING

    features = {
        '学年(2017)': g17,
        '音訓の学校段階': lambda k: (g17(k), sum(s > 0 for s in stages[k]) / len(stages[k])),
        '文化庁・書籍': lambda k: freq[k]['book'] if k in freq else MISSING,
        '文化庁・新聞': news,
        '文化庁・ウェブ': lambda k: (freq[k]['web'] or MISSING) if k in freq else MISSING,
    }
    band = lambda k: 0 if old_lv[k] == 2 else 1   # 旧2級を先、旧1級・旧級なし（2010年追加）を後

    def cut(order):
        return {k: (2 if i < a.n3_size else 3 if i < a.n3_size + a.n2_size else 4) for i, k in enumerate(order)}

    implied, ranks = {}, {}
    for name, f in features.items():
        implied[name] = cut(sorted(C, key=lambda k: (band(k), f(k), ord(k))))
        ranks[name] = {k: i for i, k in enumerate(sorted(C, key=lambda k: (f(k), ord(k))))}
    comb = {k: sum(ranks[n][k] for n in features) / len(features) for k in C}
    primary = cut(sorted(C, key=lambda k: (band(k), comb[k], ord(k))))
    for k in C:
        p = primary[k]
        v = collections.Counter(implied[n][k] for n in features)
        level[k] = LEVELS[p]
        cands = [(cnt, -lv) for lv, cnt in v.items() if abs(lv - p) == 1 and cnt >= a.sub_min_votes]
        if cands:
            sub[k] = LEVELS[-max(cands)[1]]
        votes_str[k] = ' '.join(f'{LEVELS[lv]}:{v[lv]}' for lv in sorted(v))

    # ---- 7. 常用外の字（表外漢字字体表＋人名用漢字） ----------------------
    counts = {r['char']: (int(r['jmdict_keb']), int(r['jmnedict_keb']))
              for r in read_csv(os.path.join(a.work, 'char_counts.csv'))}
    tot_v = sum(v for v, _ in counts.values()) or 1
    tot_n = sum(n for _, n in counts.values()) or 1

    def namelike(k):
        v, n = counts.get(k, (0, 0))
        pv, pn = v / tot_v, n / tot_n
        return pn / (pv + pn) if pv + pn else 0.0

    current_hy = set().union(*[forms for _, forms, moved in hy_groups if not moved])
    pool = sorted(((current_hy | jinmei) - set(joyo) - old_forms), key=ord)
    pool = [k for k in pool if namelike(k) < a.name_threshold]
    rk = lambda k, s: (freq[k][s] or MISSING) if k in freq else MISSING
    pool.sort(key=lambda k: (math.log(rk(k, 'book')) + math.log(rk(k, 'web')), ord(k)))
    extra, seen = [], set()
    for k in pool:
        g = group_of.get(k, k)
        if g in seen:
            continue
        seen.add(g)
        members = [m for m in pool if group_of.get(m, m) == g]
        extra.append(max(members, key=lambda m: (counts.get(m, (0, 0))[0], m == k)))
        if len(extra) >= a.extra_top_k:
            break
    for k in extra:
        level[k] = 'N1'

    # ---- 8. 出力 ---------------------------------------------------------
    hy_onkun = {}
    for r in read_csv(os.path.join(a.raw, 'hyogai_2000.csv')):
        for no, forms, _ in hy_groups:
            if no == int(r['No.']):
                for f in forms:
                    hy_onkun.setdefault(f, r['音訓'])
    order = sorted(level, key=lambda k: (LEVELS.index(level[k]), k not in joyo,
                                         comb.get(k, 0), ord(k)))
    with open(os.path.join(a.out, 'kanji_levels.csv'), 'w', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['kanji', 'level', 'level_sub', 'scope', 'old_jlpt', 'grade_2017',
                    'bunka_book_rank', 'bunka_news_rank', 'bunka_web_rank', 'feature_votes',
                    'on', 'kun', 'special_readings'])
        for k in order:
            j = joyo.get(k)
            sp = [x.lstrip('※') for x in (j['on'] + j['kun'] if j else []) if x.startswith('※')]
            nr = news(k)
            w.writerow([k, level[k], sub.get(k, ''), '常用' if j else '常用外',
                        old_lv.get(k) or '', grade.get(k, '') if j else '',
                        freq[k]['book'] if k in freq else '', round(nr) if nr != MISSING else '',
                        (freq[k]['web'] or '') if k in freq else '', votes_str.get(k, ''),
                        '、'.join(x.lstrip('※') for x in j['on']) if j else hy_onkun.get(k, ''),
                        '、'.join(x.lstrip('※') for x in j['kun']) if j else '',
                        '、'.join(sp)])
    lc = collections.Counter(level.values())
    report['levels'] = {lv: lc[lv] for lv in LEVELS}
    report['with_sub'] = len(sub)
    report['extra_non_joyo'] = len(extra)
    report['all_checks_ok'] = all(c['ok'] for c in report['checks'])
    with open(os.path.join(a.out, 'build_report.json'), 'w', encoding='utf-8') as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print(json.dumps({k: report[k] for k in ('levels', 'with_sub', 'extra_non_joyo', 'all_checks_ok')}, ensure_ascii=False))
    sys.exit(0 if report['all_checks_ok'] else 1)


if __name__ == '__main__':
    main()
