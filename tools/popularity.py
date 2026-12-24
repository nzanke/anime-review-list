"""作品ごとの登録数（Filmarks の Mark! 数、MyAnimeList の Members 数）を集める（GitHub Actions で動かす）。

使い方：python3 tools/popularity.py [--test | --recent | --missing]
  Filmarks   ：季節ごとの一覧（/list-anime/release_year/年/月）とアニメ映画の一覧（/list/genre/61）
  MyAnimeList：季節ごとの一覧（/anime/season/年/季節）。1ページに全作品の登録数が載っている
  一覧にない作品だけ、作品ページを1件ずつ読む（1回の上限 FILL 件）
  どちらも2秒に1回の間隔で読む。作品との結び付きは catalog/filmarks・catalog/mal・catalog/ext の番号を使う
出力：catalog/pop/{movie,tv}/<年>.json と catalog/pop.json（検索ページ用） … {作品ID: [Filmarks, MyAnimeList]}（ない側は 0）
--test  ：2季節・映画1ページ・作品ページ2件だけ読み、保存しない
--recent：今年と去年の作品だけ取り直す（ほかの年は前の数のまま）
--missing：番号はあるのにまだ数のない作品だけ、作品ページを読む（結び付けを足したあとに使う）
同じ MyAnimeList の番号が複数の作品に付いていて data/mal-decisions.json で確かめていないときは、いちばん古い作品だけに数を出す（総集編の特番などに本編の数が出ないように）
読めなかったページの作品は、前に取った数を残す。
"""
import glob, html, json, os, re, sys, time, urllib.error, urllib.request

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
P = lambda *a: os.path.join(ROOT, *a)
UA = 'Mozilla/5.0 (compatible; anime-review-list/1.0; +https://nzanke.github.io/anime-review-list/)'
FM, MAL = 'https://filmarks.com', 'https://myanimelist.net'
TEST, RECENT, MISSING = '--test' in sys.argv, '--recent' in sys.argv, '--missing' in sys.argv
FILL = 2 if TEST else 1500
last, fails = {}, []


def get(base, path):
    for i in range(3):
        w = 2.0 - (time.time() - last.get(base, 0))
        if w > 0:
            time.sleep(w)
        last[base] = time.time()
        try:
            req = urllib.request.Request(base + path, headers={'User-Agent': UA, 'Accept-Language': 'ja'})
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return ''
            err = e.code
        except Exception as e:
            err = type(e).__name__
        time.sleep(10 * (i + 1))
    fails.append(base + path)
    print('読めませんでした', base + path, err, flush=True)
    if len(fails) >= 15:
        sys.exit('読めないページが続いたので、保存せずに止めました')
    return ''


def fm_marks(h):
    out = {}
    for m in re.finditer(r'data-mark="([^"]+)"', h):
        try:
            d = json.loads(html.unescape(m.group(1)))
        except ValueError:
            continue
        n = d.get('count')
        if n is None:
            continue
        if d.get('anime_season_id'):
            out['a%s/%s' % (d['anime_series_id'], d['anime_season_id'])] = int(n)
        elif d.get('movie_id'):
            out['m%s' % d['movie_id']] = int(n)
    return out


def fm_list(path, one=False):
    h = get(FM, path)
    out = fm_marks(h)
    lp = max([int(x) for x in re.findall(r'[?&]page=(\d+)', h)] or [1])
    for p in range(2, (1 if one else lp) + 1):
        out.update(fm_marks(get(FM, f'{path}?page={p}')))
        if p % 20 == 0:
            print('  ', path, p, '/', lp, flush=True)
    return out


def mal_season(y, s):
    out = {}
    for blk in get(MAL, f'/anime/season/{y}/{s}').split('js-seasonal-anime')[1:]:
        a = re.search(r'/anime/(\d+)/', blk)
        n = re.search(r'class="js-members">(\d+)<', blk)
        if a and n:
            out[int(a.group(1))] = int(n.group(1))
    return out


def load(p, d):
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else d


def main():
    this = int(time.strftime('%Y'))
    works = []   # (作品ID, 種類, 年, Filmarks の番号, MAL の番号)
    for kind in ('movie', 'tv'):
        for f in sorted(glob.glob(P('catalog', kind, '*.json'))):
            y = os.path.basename(f)[:-5]
            F, M, X = (load(P('catalog', d, kind, y + '.json'), {}) for d in ('filmarks', 'mal', 'ext'))
            for w in load(f, []):
                x = X.get(w[0], {})
                fc = F.get(w[0]) or re.sub(r'^movies/', 'm', re.sub(r'^animes/', 'a', x.get('f') or ''))
                works.append((w[0], kind, y, fc, int(M[w[0]] if w[0] in M else x.get('m') or 0)))
    old = load(P('catalog', 'pop.json'), {})
    ys = [] if MISSING else [2016] if TEST else [this - 1, this] if RECENT else range(1957, this + 1)
    my = [] if MISSING else [1988] if TEST else [this - 1, this] if RECENT else sorted({int(w[2]) for w in works})
    fm, mal = {}, {}
    for y in ys:
        for m in ((1,) if TEST else (1, 4, 7, 10)):
            fm.update(fm_list(f'/list-anime/release_year/{y}/{m}', TEST))
    print('Filmarks テレビ', len(fm), flush=True)
    if not MISSING:
        fm.update(fm_list('/list/genre/61', TEST))
    print('Filmarks 計', len(fm), flush=True)
    for y in my:
        for s in (('spring',) if TEST else ('winter', 'spring', 'summer', 'fall')):
            mal.update(mal_season(y, s))
    print('MyAnimeList', len(mal), flush=True)
    first = {}   # MyAnimeList の番号 → いちばん古い作品
    date = {t[0]: t[2] for t in load(P('catalog', 'search-titles.json'), [])}
    dec = load(P('data', 'mal-decisions.json'), {})   # 番号を確かめた作品（章・クール分けは同じ番号でも全部に数を出す）
    mine = lambda i, mc: i in dec or first[mc] == i
    for w in sorted(works, key=lambda w: date.get(w[0], w[2])):
        if w[4]:
            first.setdefault(w[4], w[0])
    # 一覧になかった作品は1件ずつ
    todo = [w for w in works if not (RECENT and int(w[2]) < this - 1)]
    has = lambda w, j: MISSING and old.get(w[0], [0, 0])[j]
    ff = sorted({w[3] for w in todo if w[3] and w[3] not in fm and not has(w, 0)})
    mm = sorted({w[4] for w in todo if w[4] and w[4] not in mal and not has(w, 1) and mine(w[0], w[4])})
    print('一覧にない Filmarks', len(ff), 'MyAnimeList', len(mm), flush=True)
    for c in ff[:FILL]:
        got = fm_marks(get(FM, '/' + ('animes/' if c[0] == 'a' else 'movies/') + c[1:]))
        if c in got:
            fm[c] = got[c]
    for c in mm[:FILL]:
        m = re.search(r'Members:</span>\s*([\d,]+)', get(MAL, f'/anime/{c}'))
        if m:
            mal[c] = int(m.group(1).replace(',', ''))
    if TEST:
        t = {w[0]: w[1] for w in load(P('catalog', 'search-titles.json'), [])}
        hit = [w for w in works if w[3] in fm or w[4] in mal]
        for w in hit[:12] + hit[-12:]:
            print(t.get(w[0]), w[2], fm.get(w[3], '-'), mal.get(w[4], '-'))
        print('1件ずつ：Filmarks', [(c, fm.get(c)) for c in ff[:FILL]], 'MAL', [(c, mal.get(c)) for c in mm[:FILL]])
        return
    # 数が急に少なくなったら（ページの作りが変わったなど）保存しない
    if not RECENT and not MISSING and (len(fm) < 5000 or len(mal) < 5000):
        sys.exit('集まった数が少なすぎるので保存しませんでした')
    pop, by = {}, {}
    for i, kind, y, fc, mc in works:
        o = old.get(i, [0, 0])
        v = [fm.get(fc, o[0]) if fc else 0, mal.get(mc, o[1]) if mc and mine(i, mc) else 0]
        if v[0] or v[1]:
            pop[i] = v
            by.setdefault((kind, y), {})[i] = v
    dump = lambda d, p: json.dump(d, open(p, 'w', encoding='utf-8'), separators=(',', ':'))
    for (kind, y), d in by.items():
        os.makedirs(P('catalog', 'pop', kind), exist_ok=True)
        dump(d, P('catalog', 'pop', kind, y + '.json'))
    dump(pop, P('catalog', 'pop.json'))
    print('登録数の入った作品', len(pop), '（Filmarks', sum(1 for v in pop.values() if v[0]), '・MyAnimeList', sum(1 for v in pop.values() if v[1]), '）／台帳', len(works))


main()
