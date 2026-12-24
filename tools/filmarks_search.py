"""Filmarks の一覧に載っていない作品を、Filmarks の検索で1件ずつ探す（GitHub Actions で動かす）。

使い方：python3 tools/filmarks_search.py [件数] [分]
  Filmarks の番号がまだない作品を、MyAnimeList の登録数が多い順に探す（検索ずみの作品は飛ばすので、何度かに分けて動かせる）
  件数：この回に探す作品の数（0＝全部）、分：この時間がたったら途中で保存して終える
出力：data/filmarks-search.json … {作品ID: [[題名, 番号, 年, 登録数], …]}。結び付けは filmarks_match.py が行う
"""
import glob, html, json, os, re, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request
import difflib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from filmarks_match import P, norm, plain, split_season

UA = 'Mozilla/5.0 (compatible; anime-review-list/1.0; +https://nzanke.github.io/anime-review-list/)'
OUT = P('data', 'filmarks-search.json')
last, bad = 0, 0


def search(kind, q):
    global last, bad
    u = f'https://filmarks.com/search/{kind}?q=' + urllib.parse.quote(q)
    for i in range(3):
        time.sleep(max(0, 2.0 - (time.time() - last)))
        last = time.time()
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA, 'Accept-Language': 'ja'}), timeout=40) as r:
                h = r.read().decode('utf-8', 'replace')
            bad = 0
            break
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return []
            err = e.code
        except Exception as e:
            err = type(e).__name__
        time.sleep(15 * (i + 1))
    else:
        bad += 1
        print('読めませんでした', q, err, flush=True)
        return None
    out = []
    for b in re.split(r'class="js-cassette"', h)[1:]:
        t = re.search(r'cassette__title">([^<]+)', b)
        m = re.search(r'data-mark="([^"]+)"', b)
        if not t or not m:
            continue
        d = json.loads(html.unescape(m.group(1)))
        c = 'a%s/%s' % (d['anime_series_id'], d['anime_season_id']) if d.get('anime_season_id') else 'm%s' % d['movie_id'] if d.get('movie_id') else None
        y = re.search(r'(\d{4})年', re.sub(r'<[^>]+>', ' ', b))
        if c:
            out.append([html.unescape(t.group(1)).strip(), c, int(y.group(1)) if y else None, int(d.get('count') or 0)])
    return out


def clean(t):
    """検索に使う題名：期・クールなどのかっこ書きと、頭の「映画」「劇場版」を外す"""
    t = unicodedata.normalize('NFKC', t)
    t = re.sub(r'\s*\([^()]*(期|作|クール|部|season|Season|話|再放送|シリーズ)[^()]*\)', '', t)
    t = re.sub(r'【[^】]*】', '', t)
    return re.sub(r'\s+', ' ', re.sub(r'^(映画|劇場版)\s*', '', t)).strip()


def near(title, cands):
    a = norm(plain(clean(title)))
    r = [0]
    for c in cands:
        b = norm(plain(clean(c[0])))
        r.append(1 if a and b and (a == b or (min(len(a), len(b)) >= 4 and (a in b or b in a))) else difflib.SequenceMatcher(None, a, b).ratio())
    return max(r)


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    limit = time.time() + 60 * float(sys.argv[2] if len(sys.argv) > 2 else 150)
    J = lambda p, d: json.load(open(p, encoding='utf-8')) if os.path.exists(p) else d
    pop, done = J(P('catalog', 'pop.json'), {}), J(OUT, {})
    dec = J(P('data', 'filmarks-decisions.json'), {})
    have = {k for f in glob.glob(P('catalog', 'filmarks', '*', '*.json')) for k in J(f, {})}
    rows = [r for r in J(P('catalog', 'search-titles.json'), []) if r[0] not in have and r[0] not in dec and r[0] not in done and not pop.get(r[0], [0, 0])[0]]
    rows.sort(key=lambda r: -pop.get(r[0], [0, 0])[1])
    print('探す作品', len(rows), flush=True)
    for i, r in enumerate(rows[:n or None]):
        if time.time() > limit or bad >= 5:
            print('途中で保存して終えます'); break
        q = clean(r[1]); kinds = ('movies', 'animes') if r[0][0] == 'f' else ('animes', 'movies')
        got, ok = [], True
        # 本来の種類 → もう一方の種類 → 題名の前半だけ、の順に、似た題名が見つかるまで
        head = re.split(r'[\s~〜～「『\-:/]', q)[0]
        tries = [(kinds[0], q), (kinds[1], q)] + ([(kinds[0], head)] if len(head) >= 4 and head != q else [])
        for k, s in tries:
            c = search(k, s)
            if c is None:
                ok = False; break
            got += [x for x in c if x not in got]
            if near(r[1], got) >= 0.75:
                break
        if not ok:
            continue
        a = norm(plain(q))
        got.sort(key=lambda c: -difflib.SequenceMatcher(None, a, norm(plain(clean(c[0])))).ratio())
        done[r[0]] = got[:8]
        if n and n <= 40:
            print(r[1], r[2], '→', got[:3], flush=True)
        elif i % 50 == 49:
            print(i + 1, '/', len(rows), flush=True)
            json.dump(done, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    json.dump(done, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('検索ずみ', len(done), '残り', sum(1 for r in rows if r[0] not in done))


if __name__ == '__main__':
    main()
