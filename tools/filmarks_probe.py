"""Filmarks の一覧ページが読めるか、どんな形かを確かめる試し（GitHub Actions で動かす）。"""
import re, sys, urllib.request
UA = 'Mozilla/5.0 (compatible; anime-review-list/1.0; +https://nzanke.github.io/anime-review-list/)'
def get(u):
    try:
        req = urllib.request.Request(u, headers={'User-Agent': UA, 'Accept-Language': 'ja'})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        return e.code, ''
    except Exception as e:
        return str(e)[:80], ''
for u in sys.argv[1:]:
    st, h = get(u)
    print('==', u, '状態', st, '大きさ', len(h))
    if u.endswith('robots.txt'):
        print(h[:1500]); continue
    an = sorted(set(re.findall(r'href="(/animes/\d+/\d+)"', h)))
    mv = sorted(set(re.findall(r'href="(/movies/\d+)"', h)))
    print('  アニメの作品リンク', len(an), an[:5], ' 映画の作品リンク', len(mv), mv[:5])
    print('  次のページ', sorted(set(re.findall(r'href="([^"]*[?&]page=\d+)"', h)))[:6])
    g = sorted(set(re.findall(r'href="(/list/genre/\d+[^"]*)"[^>]*>\s*([^<]{0,20})<', h)))
    print('  ジャンルのうちアニメ', [x for x in g if 'アニメ' in x[1]])
    print('  年の絞り込みらしいリンク', sorted(set(re.findall(r'href="(/list/[^"]*(?:year|19\d\d|20\d\d)[^"]*)"', h)))[:15])
    print('  製作年の表示', re.findall(r'(\d{4})年製作の映画', h)[:8])
    print('  件数の表示', re.findall(r'([\d,]+)\s*件', h)[:5], ' 最後のページ', max([int(x) for x in re.findall(r'[?&]page=(\d+)', h)] or [0]))
    print('  題名と製作年', re.findall(r'<h3 class="p-content-cassette__title">([^<]+)</h3>\s*(?:<[^>]+>\s*)*?<span[^>]*>\((\d{4})年製作の映画\)', h)[:6])
    for m in re.findall(r'<h3 class="p-content-cassette__title">([^<]+)</h3>', h)[:5]: print('  題名', m)
