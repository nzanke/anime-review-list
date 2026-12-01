"""インタビュー検索（nzanke/anime-world）で集めた記事を、作品ごとの小さなファイルに振り分ける。

使い方：python3 tools/import_links.py [articles.json の場所またはURL] [tag_edits.json の場所またはURL]
  省略すると GitHub 上の anime-world の最新を読む（GitHub Actions で毎日動かす）。
出力：
  links/<作品ID>.json … その作品の記事 [{u:URL, t:題名, s:サイト名, d:日付, a:筆者, k:"i"（インタビュー）/"r"（レビュー）}]
  links/count.json     … {"w": {作品ID: [インタビュー数, レビュー数]}, "y": {"tv/2023": [インタビュー数, レビュー数]}}
結び付ける作品は、インタビュー検索でタグとして見せている作品だけ：
  記事の w の先頭 wt 件（題名に作品名が出てくる作品）。依頼者が手で直したタグ（content/tag_edits.json）があればそちらを使う。
ページ側では、手で入れた資料・レビューのあとに足して見せる。年表（編集）で削除した記事は data/ の xl に記録され、戻ってこない。
"""
import glob, json, os, shutil, sys, urllib.request

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
P = lambda *a: os.path.join(ROOT, *a)
SRC = 'https://raw.githubusercontent.com/nzanke/anime-world/main/'


def read(where):
    if where.startswith('http'):
        req = urllib.request.Request(where, headers={'User-Agent': 'anime-review-list/1.0'})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    return json.load(open(where, encoding='utf-8'))


def main():
    arts = read(sys.argv[1] if len(sys.argv) > 1 else SRC + 'data/articles.json')
    try:
        edits = read(sys.argv[2] if len(sys.argv) > 2 else SRC + 'content/tag_edits.json')
    except Exception:
        edits = {}
    where = {}   # 作品ID → (種類, 年)
    for f in glob.glob(P('catalog', '*', '[0-9]*.json')):
        k, y = f.split(os.sep)[-2], os.path.basename(f)[:4]
        if k in ('movie', 'tv'):
            for w in json.load(open(f, encoding='utf-8')):
                where[w[0]] = (k, y)

    per = {}
    for x in arts:
        ov = edits.get(x.get('u'))
        ws = ov['w'] if ov and 'w' in ov else x.get('w', [])[:x.get('wt') or 0]
        e = {'u': x['u'], 't': x.get('t') or x['u'], 's': x.get('s', ''), 'k': 'r' if x.get('k') == 'レビュー' else 'i'}
        if x.get('d'): e['d'] = x['d']
        if x.get('a'): e['a'] = x['a']
        for w in dict.fromkeys(ws):
            if w in where:
                per.setdefault(w, {})[x['u']] = e   # 同じURLは1件に

    if os.path.isdir(P('links')):
        shutil.rmtree(P('links'))
    os.makedirs(P('links'))
    count = {'w': {}, 'y': {}}
    for w, d in per.items():
        items = sorted(d.values(), key=lambda e: e.get('d') or '9999')
        json.dump(items, open(P('links', w + '.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        c = [sum(1 for e in items if e['k'] == 'i'), sum(1 for e in items if e['k'] == 'r')]
        count['w'][w] = c
        ky = '/'.join(where[w])
        count['y'][ky] = [a + b for a, b in zip(count['y'].get(ky, [0, 0]), c)]
    count['w'] = dict(sorted(count['w'].items()))
    json.dump(count, open(P('links', 'count.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('記事', len(arts), '件 → 作品', len(per), '件に', sum(len(d) for d in per.values()), '件を振り分け')


main()
