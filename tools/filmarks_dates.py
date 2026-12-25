"""題名の違う作品を、公開日で Filmarks に結び付けるための下調べ（GitHub Actions で動かす）。

使い方：python3 tools/filmarks_dates.py [ページ数] [--count]
  Filmarks の番号がまだない作品ごとに、題名に共通する部分があって年（テレビは放送の季節）の合うページを候補にし、
  候補の作品ページにある公開日（上映日・公開日）を読んで data/filmarks-dates.json にためる（読んだページは2度読まない）
  結び付けるのは filmarks_match.py の3回目：公開日が同じで題名に共通部分があり、候補が互いに1つに決まるものだけ
"""
import glob, html, json, os, re, sys, time, urllib.error, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from filmarks_match import P, date_cands

UA = 'Mozilla/5.0 (compatible; anime-review-list/1.0; +https://nzanke.github.io/anime-review-list/)'
OUT = P('data', 'filmarks-dates.json')
load = lambda p, d: json.load(open(p, encoding='utf-8')) if os.path.exists(p) else d


def page(c):
    """作品ページの [公開日, 登録数, 製作年]。日付がなければ空"""
    u = 'https://filmarks.com/' + ('animes/' if c[0] == 'a' else 'movies/') + c[1:]
    for i in range(3):
        time.sleep(2)
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=40) as r:
                h = r.read().decode('utf-8', 'replace')
            break
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return ['', 0, 0]
        except Exception:
            pass
        time.sleep(15 * (i + 1))
    else:
        return None
    n = 0
    for m in re.finditer(r'data-mark="([^"]+)"', h):
        d = json.loads(html.unescape(m.group(1)))
        if ('a%s/%s' % (d.get('anime_series_id'), d.get('anime_season_id')) if d.get('anime_season_id') else 'm%s' % d.get('movie_id')) == c:
            n = int(d.get('count') or 0); break
    t = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', h)))
    m = re.search(r'(?:上映日|公開日|放送日|配信日|放送開始日)\s*[：:]\s*(\d{4})年\s*(\d{1,2})月\s*(\d{1,2})日', t)
    y = re.search(r'（\s*(\d{4})年\s*製作', t)
    return ['%s-%02d-%02d' % (m[1], int(m[2]), int(m[3])) if m else '', n, int(y[1]) if y else 0]


def main():
    lim = next((int(a) for a in sys.argv[1:] if a.isdigit()), 0)
    done = load(OUT, {})
    cands = date_cands()
    # 題名のよく似た候補から順に読む
    order = sorted({(-s, c) for w, cs in cands.items() for s, c, t in cs if w[0] == 'f' or s >= 0.5})
    todo = list(dict.fromkeys(c for s, c in order if c not in done))
    print('候補のある作品', len(cands), '読むページ', len(todo), flush=True)
    if '--count' in sys.argv:
        return
    bad = 0
    end = time.time() + 170 * 60
    for i, c in enumerate(todo[:lim or None]):
        if time.time() > end or bad >= 5:
            print('途中で保存して終えます'); break
        r = page(c)
        bad = bad + 1 if r is None else 0
        if r is not None:
            done[c] = r
        if i % 100 == 99:
            print(i + 1, flush=True)
    json.dump(dict(sorted(done.items())), open(OUT, 'w', encoding='utf-8'), separators=(',', ':'))
    print('公開日を読んだページ', len(done), 'うち日付あり', sum(1 for v in done.values() if v[0]), '残り', sum(1 for c in todo if c not in done))


if __name__ == '__main__':
    main()
