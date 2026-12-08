"""Wikidata の作品番号（data/wikidata-ids.json）を台帳の作品に結び付け、年ごとに書き出す。

使い方：python3 tools/build_ext.py
出力：catalog/ext/{movie,tv}/<年>.json … {作品ID: {a: allcinema, e: 映画.com, f: Filmarks（"movies/…"）, m: MyAnimeList}}
結び付け：台帳の日本語版ウィキペディア記事名（節つき「記事#節」はシリーズ記事の一部なので使わない）
"""
import glob, json, os, shutil
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
P = lambda *a: os.path.join(ROOT, *a)
KEY = {'P2465': 'a', 'P7222': 'e', 'P13904': 'f', 'P4086': 'm'}
W = json.load(open(P('data', 'wikidata-ids.json'), encoding='utf-8'))
if os.path.isdir(P('catalog', 'ext')):
    shutil.rmtree(P('catalog', 'ext'))
n = 0
for k in ['movie', 'tv']:
    for f in sorted(glob.glob(P('catalog', k, '*.json'))):
        out = {}
        for r in json.load(open(f, encoding='utf-8')):
            wk = r[6] if len(r) > 6 and r[6] else r[1]
            if '#' in wk or wk not in W:
                continue
            out[r[0]] = {KEY[p]: v for p, v in W[wk].items() if p in KEY}
        if out:
            os.makedirs(P('catalog', 'ext', k), exist_ok=True)
            json.dump(out, open(P('catalog', 'ext', k, os.path.basename(f)), 'w', encoding='utf-8'), separators=(',', ':'))
            n += len(out)
print('結び付いた作品', n)
