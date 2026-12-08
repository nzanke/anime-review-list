"""Filmarks の一覧ページから、アニメの題名と作品ページの URL を集める（GitHub Actions で動かす）。

使い方：python3 tools/filmarks_list.py [--test]
  テレビ：/list-anime/release_year/<年>/<月>（月は1・4・7・10。1957〜今年）を、次のページまで読む
  映画　：/list/genre/61（アニメのジャンル）を最後のページまで読む
  2秒に1回の間隔で読む（相手に負担をかけないため）。robots.txt で禁止されているURLは読まない。
出力：data/filmarks-list.json … [[種類("tv"/"movie"), 題名, URL, 年(わかれば), 季節(テレビ)], …]
--test：テレビ2季節分と映画2ページ分だけ読み、結果を表示して保存しない
"""
import html, json, os, re, sys, time, urllib.request

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
UA = 'Mozilla/5.0 (compatible; anime-review-list/1.0; +https://nzanke.github.io/anime-review-list/)'
BASE = 'https://filmarks.com'
last = [0.0]


def get(path):
    for i in range(4):
        w = 2.0 - (time.time() - last[0])
        if w > 0:
            time.sleep(w)
        last[0] = time.time()
        try:
            req = urllib.request.Request(BASE + path, headers={'User-Agent': UA, 'Accept-Language': 'ja'})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return ''
            time.sleep(10 * (i + 1))
        except Exception:
            time.sleep(10 * (i + 1))
    print('読めませんでした', path, flush=True)
    return ''


def items(h, kind):
    """一覧の1ページから（題名, URL, 年）を取り出す。作品ごとの区切り（p-content-cassette）で分けて読む"""
    out = []
    for blk in re.split(r'class="p-content-cassette"', h)[1:]:
        t = re.search(r'<h3 class="p-content-cassette__title">([^<]+)</h3>', blk)
        u = re.search(r'href="(/animes/\d+/\d+|/movies/\d+)"', blk)
        if not t or not u:
            continue
        y = re.search(r'(\d{4})年(?:製作|公開|放送|配信)', blk) or re.search(r'(\d{4})年', blk)
        out.append([kind, html.unescape(t.group(1)).strip(), BASE + u.group(1), y.group(1) if y else ''])
    return out


def pages(first, kind, extra):
    h = get(first)
    res = [x + extra for x in items(h, kind)]
    last_page = max([int(x) for x in re.findall(r'[?&]page=(\d+)', h)] or [1])
    return h, res, last_page


def main():
    test = '--test' in sys.argv
    res = []
    seasons = [(2023, 1), (1975, 4)] if test else [(y, m) for y in range(1957, int(time.strftime('%Y')) + 1) for m in (1, 4, 7, 10)]
    for y, m in seasons:
        path = f'/list-anime/release_year/{y}/{m}'
        h, got, lp = pages(path, 'tv', [f'{y}-{m:02d}'])
        res += got
        for p in range(2, (2 if test else lp) + 1):
            res += [x + [f'{y}-{m:02d}'] for x in items(get(f'{path}?page={p}'), 'tv')]
        if m == 1:
            print('テレビ', y, '年まで', len(res), '件', flush=True)
    h, got, lp = pages('/list/genre/61', 'movie', [''])
    res += got
    for p in range(2, (2 if test else lp) + 1):
        res += [x + [''] for x in items(get(f'/list/genre/61?page={p}'), 'movie')]
        if p % 20 == 0:
            print('映画', p, '/', lp, 'ページ', len(res), '件', flush=True)
    # 同じURLは1件に
    seen, uniq = set(), []
    for x in res:
        if x[2] not in seen:
            seen.add(x[2]); uniq.append(x)
    print('集めた', len(uniq), '件（テレビ', sum(1 for x in uniq if x[0] == 'tv'), '・映画', sum(1 for x in uniq if x[0] == 'movie'), '）', flush=True)
    if test:
        for x in uniq[:8] + [x for x in uniq if x[0] == 'movie'][:8]:
            print('例', x, flush=True)
        print('年が取れた割合（映画）', sum(1 for x in uniq if x[0] == 'movie' and x[3]), '/', sum(1 for x in uniq if x[0] == 'movie'), flush=True)
        return
    json.dump(uniq, open(os.path.join(ROOT, 'data', 'filmarks-list.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)


main()
