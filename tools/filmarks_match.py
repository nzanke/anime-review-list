"""Filmarks の一覧（data/filmarks-list.json）を台帳の作品と、題名と年で結び付ける。

使い方：python3 tools/filmarks_match.py
出力：
  catalog/filmarks/{movie,tv}/<年>.json … {作品ID: "a1436/4249"（テレビ。/animes/1436/4249）または "m107190"（映画。/movies/107190）}
  data/filmarks-unsure.json             … 迷う作品（候補つき）。確認ページで依頼者が選ぶ
  data/filmarks-picks.json              … 題名の違いが大きく自動で結び付かない作品を、Claude が照らして決めたもの
  data/filmarks-decisions.json          … 依頼者の判断 {作品ID: "a…"/"m…" または "none"}。最優先で使い、消さない
結び付けの決まり：
  題名の末尾の「（第1期）」は外し、「第一章」は「第1章」にしてから比べる
  候補が1つで題名がほぼ同じ（8割5分以上が一致、年が前後1年以内）なら確か
  確か … 題名（全角半角・カタカナひらがな・記号の違いは無視）が一致し、年が前後1年以内で、候補が1つに絞れる
  2回目 … 「第1期」「Season 1」などの書き方と放送の季節（映画は年）を使い、候補が互いに1つのものを結び付ける
  3回目 … 題名が違っても、公開日が同じで共通部分のあるもの、公開日がなければ題名がほぼ同じで製作年が同じもの（data/filmarks-dates.json。filmarks_dates.py が集める）
  迷う … 題名がほぼ同じ（文字の9割以上が一致）か、題名は一致しても候補が複数あるもの
"""
import datetime, difflib, glob, json, os, re, sys, unicodedata

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
P = lambda *a: os.path.join(ROOT, *a)


def norm(s):
    s = unicodedata.normalize('NFKC', s or '').lower()
    s = re.sub(r'[ァ-ヶ]', lambda m: chr(ord(m.group()) - 0x60), s)
    s = re.sub(r'^(劇場版|映画|劇場アニメ)', '', re.sub(r'\s', '', s))
    return re.sub(r'[・･.,、。!?「」『』【】\[\]()（）〈〉《》〜~\-–—―:：;；\'"’”/／♥☆★♪・]', '', s)


def code(url):
    m = re.search(r'/animes/(\d+/\d+)', url)
    if m:
        return 'a' + m.group(1)
    m = re.search(r'/movies/(\d+)', url)
    return 'm' + m.group(1) if m else ''


KAN = '一二三四五六七八九'


# 英語題とカタカナ題のゆれ（2回目の照合だけで使う）
ALIAS = [(r'dragon\s*ball', 'ドラゴンボール'), (r'one\s*piece\s*ワンピース|one\s*piece', 'ワンピース')]


def plain(t):
    """題名のゆれをそろえる：かっこ書き（読みがな・別表記）を外し、英語題とカタカナ題をそろえる"""
    t = unicodedata.normalize('NFKC', t or '')
    for a, b in ALIAS:
        t = re.sub(a, b, t, flags=re.I)
    u = re.sub(r'\([^()]*\)', '', t).strip()
    return u if len(norm(u)) >= 2 else t


def split_season(t):
    """題名から期の書き方を外し、(外した題名, 何期か。書いてなければ None) を返す"""
    t = unicodedata.normalize('NFKC', t or '')
    t = re.sub(r'第([一二三四五六七八九])(期|シリーズ|シーズン)', lambda m: '第%d%s' % (KAN.index(m.group(1)) + 1, m.group(2)), t)
    t = re.sub(r'\(第\d+作\)|第\d+作$', '', t)
    n = None
    for w, k in (('ファースト', 1), ('セカンド', 2), ('サード', 3)):
        if re.search(w + r'\s*(シーズン|シリーズ)', t):
            n = k; t = re.sub(w + r'\s*(シーズン|シリーズ)', '', t)
    pat = r'第\s*(\d)\s*(?:期|シリーズ|シーズン)|(?:Season|シーズン)\s*(\d)|(\d)(?:st|nd|rd|th)\s*(?:season|シーズン)'
    m = re.search(pat, t, re.I)
    if m:
        n = int(m.group(1) or m.group(2) or m.group(3)); t = re.sub(pat, '', t, flags=re.I)
    return norm(t), n


def quarter(date):
    """放送開始日 → Filmarks の季節（年, 1/4/7/10）。3・6・9・12月の後半の開始は次の季節にも入れる"""
    p = date.split('-')
    if len(p) < 2:
        return set()
    y, m, d = int(p[0]), int(p[1]), int(p[2]) if len(p) > 2 else 15
    qs = {(y, (m - 1) // 3 * 3 + 1)}
    if m % 3 == 0 and d >= 15:
        qs.add((y + (m == 12), m % 12 + 1))
    return qs


def second_pass(rows, fl, dec, found, unsure):
    """1回目で決まらなかった作品を、期の書き方と放送の季節（映画は年）で結び付ける。候補が互いに1つのときだけ"""
    used = set(found.values())
    pool = {}
    for k, t, u, y, q in fl:
        c = code(u)
        if c in used:
            continue
        b, n = split_season(t)
        b = split_season(plain(t))[0] if k == 'movie' else b
        key = (k, int(q[:4]), int(q[5:])) if k == 'tv' and q else (k, int(y)) if k == 'movie' and str(y).isdigit() else None
        if key and b:
            pool.setdefault(key, []).append((b, n, c, t))
    nums = lambda s: re.findall(r'\d+', re.sub(r'[ⅰ-ⅹ]', '', s))
    pick, back, names = {}, {}, {}
    for wid, title, date, *_ in rows:
        if wid in found or wid in dec:
            continue
        movie = wid.startswith('f')
        b, n = split_season(title)
        b = split_season(plain(title))[0] if movie else b
        if len(b) < 2:
            continue
        keys = [('movie', int(date[:4]))] if movie else [('tv',) + q for q in quarter(date)]
        best = {}
        for key in keys:
            for b2, n2, c, t2 in pool.get(key, []):
                if (n or 1) != (n2 or 1) and not (n is None and b != b2) and not (n2 is None and b != b2):
                    continue
                if n and n2 and n != n2:
                    continue
                lo, hi = sorted((b, b2), key=len)
                if b == b2:
                    sc = 3
                elif not movie and len(lo) >= 4 and hi.startswith(lo):
                    sc = 2
                elif difflib.SequenceMatcher(None, b, b2).ratio() >= 0.85 and nums(b) == nums(b2):
                    sc = 1
                else:
                    continue
                best[c] = max(sc, best.get(c, 0)); names[c] = t2
        if best:
            top = max(best.values())
            cs = [c for c in best if best[c] == top]
            if len(cs) == 1:
                pick[wid] = (cs[0], top); back.setdefault(cs[0], []).append((top, wid))
    done = {}
    for c, ws in back.items():
        top = max(ws)[0]
        w = [x for s, x in ws if s == top]
        if len(w) == 1:
            found[w[0]] = c; done[w[0]] = (names[c], top)
    unsure[:] = [x for x in unsure if x['id'] not in done]
    return done


def common(a, b):
    """題名どうしの、続けて一致するいちばん長い部分の長さと、短いほうの題名に占める割合"""
    k = difflib.SequenceMatcher(None, a, b, False).find_longest_match(0, len(a), 0, len(b)).size
    return k, k / max(1, min(len(a), len(b)))


def bare(t):
    t = unicodedata.normalize('NFKC', t or '')
    t = re.sub(r'\([^()]*(期|作|クール|シリーズ)[^()]*\)', '', t)
    return norm(re.sub(r'劇場版|映画|the\s*movie', '', plain(t), flags=re.I))


def date_cands(found=None):
    """番号のない作品 → [(似ている度合い, 番号, 題名)]。題名に共通部分があり、年（テレビは季節）の合うもの"""
    J = lambda *a: json.load(open(P(*a), encoding='utf-8')) if os.path.exists(P(*a)) else {}
    if found is None:
        found = {k: v for f in glob.glob(P('catalog', 'filmarks', '*', '*.json')) for k, v in json.load(open(f, encoding='utf-8')).items()}
    dec, srch, used = {**J('data', 'filmarks-picks.json'), **J('data', 'filmarks-decisions.json')}, J('data', 'filmarks-search.json'), set(found.values())
    tv, mv = {}, {}
    for k, t, u, y, q in J('data', 'filmarks-list.json'):
        c = code(u)
        if c not in used:
            x = (bare(t), c, t)
            if k == 'tv' and q:
                tv.setdefault((int(q[:4]), int(q[5:])), []).append(x)
            elif k == 'movie':
                mv.setdefault(int(y) if str(y).isdigit() else 0, []).append(x)
    out = {}
    for wid, title, date, *_ in J('catalog', 'search-titles.json'):
        if wid in found or wid in dec or len(date) < 10:
            continue
        a, y = bare(title), int(date[:4])
        pool = [x for d in (0, y - 1, y, y + 1) for x in mv.get(d, [])] if wid[0] == 'f' else [x for q in quarter(date) for x in tv.get(q, [])]
        pool += [(bare(t), c, t) for t, c, cy, _ in srch.get(wid, []) if c not in used and (cy is None or abs(cy - y) <= 1 or bare(t) == a)]   # 検索結果の年は再上映の年のことがある
        got = {}
        for b, c, t in pool:
            k, r = common(a, b)
            if k >= 4 or (k >= 2 and r >= .5):
                got[c] = (round(r * 0.5 + difflib.SequenceMatcher(None, a, b).ratio() * 0.5, 3), c, t)
        if got:
            out[wid] = sorted(got.values(), key=lambda x: -x[0])[:6]
    return out


def same_day(a, b, near):
    """公開日が同じか。near（テレビ）なら前後1日まで同じとみなす（深夜番組は日付の数え方がずれるため）"""
    if not a or a == b:
        return a == b
    try:
        return near and abs((datetime.date.fromisoformat(a) - datetime.date.fromisoformat(b)).days) <= 1
    except ValueError:
        return False


def third_pass(rows, found):
    """3回目：公開日が同じで題名に共通部分があり、候補が互いに1つに決まるものを結び付ける"""
    f = P('data', 'filmarks-dates.json')
    days = json.load(open(f, encoding='utf-8')) if os.path.exists(f) else {}
    date = {r[0]: r[2] for r in rows}
    pick, back = {}, {}
    for w, cs in date_cands(found).items():
        # 公開日が載っていないページは、題名がほぼ同じで製作年も同じ（前後1年まで）なら結び付ける
        def year_ok(x):
            d = (days.get(x[1]) or ['', 0, 0]) + [0]
            return (w[0] == 'f') == (x[1][0] == 'm') and not d[0] and d[2] and x[0] >= 0.95 and abs(d[2] - int(date[w][:4])) <= 1
        hit = [x for x in cs if year_ok(x) or same_day(days.get(x[1], [''])[0], date[w], w[0] == 'w' and x[0] >= 0.5)]
        if hit and (len(hit) == 1 or hit[0][0] - hit[1][0] >= 0.15):
            pick[w] = hit[0]; back.setdefault(hit[0][1], []).append((hit[0][0], w))
    done = {}
    for c, ws in back.items():
        ws.sort(reverse=True)
        if len(ws) == 1 or ws[0][0] - ws[1][0] >= 0.15:
            w = ws[0][1]; found[w] = c; done[w] = (pick[w][2], pick[w][0])
    return done


def main():
    fl = json.load(open(P('data', 'filmarks-list.json'), encoding='utf-8'))
    rows = json.load(open(P('catalog', 'search-titles.json'), encoding='utf-8'))
    dec = json.load(open(P('data', 'filmarks-decisions.json'), encoding='utf-8')) if os.path.exists(P('data', 'filmarks-decisions.json')) else {}
    picks = json.load(open(P('data', 'filmarks-picks.json'), encoding='utf-8'))
    dec = {**picks, **dec}   # 依頼者の判断があればそちらが先
    by = {'tv': {}, 'movie': {}}
    for k, t, u, y, *_ in fl:
        by[k].setdefault(norm(t), []).append((t, u, int(y) if str(y).isdigit() else None))
    keys = {k: list(v) for k, v in by.items()}
    found, unsure = {}, []
    for wid, title, date, *_ in rows:
        kind = 'movie' if wid.startswith('f') else 'tv'
        y = int(date[:4])
        if wid in dec:
            if dec[wid] != 'none':
                found[wid] = dec[wid]
            continue
        # 「（第1期）」「（第1クール）」は Filmarks では付かないことが多い。漢数字の章は数字に
        t2 = re.sub(r'\s*[（(]第[1一]期[）)]$', '', title)
        t2 = re.sub(r'第([一二三四五六七八九])章', lambda m: '第%d章' % ('一二三四五六七八九'.index(m.group(1)) + 1), t2)
        n = norm(t2)
        near = lambda c: c[2] is None or abs(c[2] - y) <= 1
        exact = [c for c in by[kind].get(n, []) if near(c)]
        if len(exact) == 1:
            found[wid] = code(exact[0][1]); continue
        if len(exact) > 1:
            same = [c for c in exact if c[2] == y]
            if len(same) == 1:
                found[wid] = code(same[0][1]); continue
            unsure.append({'id': wid, 'title': title, 'date': date, 'cands': [{'t': c[0], 'u': c[1], 'y': c[2]} for c in exact[:4]]}); continue
        # 題名がほぼ同じもの（年が前後1年以内）
        cands = []
        for k2 in difflib.get_close_matches(n, keys[kind], n=6, cutoff=0.9):
            cands += [c for c in by[kind][k2] if near(c)]
        # 候補が1つで、題名の文字の8割5分以上が一致すれば確か
        if len(cands) == 1 and difflib.SequenceMatcher(None, n, norm(cands[0][0])).ratio() >= 0.85:
            found[wid] = code(cands[0][1]); continue
        if cands:
            unsure.append({'id': wid, 'title': title, 'date': date, 'cands': [{'t': c[0], 'u': c[1], 'y': c[2]} for c in cands[:4]]})
    done = second_pass(rows, fl, dec, found, unsure)
    done3 = third_pass(rows, found)
    unsure[:] = [x for x in unsure if x['id'] not in done3]
    if '--show3' in sys.argv:
        t = {r[0]: r for r in rows}
        for w, (n, sc) in sorted(done3.items(), key=lambda z: z[1][1]):
            print(sc, w, t[w][2], t[w][1], '→', n, found[w])
    if '--show' in sys.argv:
        t = {r[0]: r for r in rows}
        for w, (n, sc) in done.items():
            print(sc, t[w][2], t[w][1], '→', n)
    # 年ごとに書き出す
    if os.path.isdir(P('catalog', 'filmarks')):
        import shutil; shutil.rmtree(P('catalog', 'filmarks'))
    years = {r[0]: r[2][:4] for r in rows}
    out = {}
    for wid, c in found.items():
        kind = 'movie' if wid.startswith('f') else 'tv'
        out.setdefault((kind, years[wid]), {})[wid] = c
    for (kind, y), d in out.items():
        os.makedirs(P('catalog', 'filmarks', kind), exist_ok=True)
        json.dump(dict(sorted(d.items())), open(P('catalog', 'filmarks', kind, y + '.json'), 'w', encoding='utf-8'), separators=(',', ':'))
    json.dump(unsure, open(P('data', 'filmarks-unsure.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    tv = sum(1 for w in found if not w.startswith('f')); mv = len(found) - tv
    print('結び付いた', len(found), '（テレビ', tv, '・映画', mv, '）　迷う', len(unsure), '　台帳', len(rows))


if __name__ == '__main__':
    main()
