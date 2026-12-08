"""AniList から、台帳の作品（2000年以降、AniList の番号がわかっているもの）のローマ字題名を取ってくる。
Keyframe Staff List の作品ページの住所（keyframe-staff-list.com/staff/<ローマ字題名を小文字にして空白を「-」>）を作るのに使う。

使い方：python3 tools/anilist_romaji.py [--test]   （--test は50作品だけ）
出力：data/anilist-romaji.json {AniList番号: ローマ字題名}（既にある分は取り直さない）
"""
import glob, json, os, sys, time, urllib.request
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
P = lambda *a: os.path.join(ROOT, *a)
UA = 'anime-review-list/1.0 (+https://nzanke.github.io/anime-review-list/)'
m = json.load(open(P('data', 'anilist-match.json')))
yr = {}
for k in ['movie', 'tv']:
    for f in glob.glob(P('catalog', k, '*.json')):
        y = int(os.path.basename(f)[:4])
        for r in json.load(open(f)):
            yr[r[0]] = y
out_path = P('data', 'anilist-romaji.json')
out = json.load(open(out_path)) if os.path.exists(out_path) else {}
ids = sorted({v for w, v in m.items() if yr.get(w, 0) >= 2000 and str(v) not in out})
if '--test' in sys.argv:
    ids = ids[:50]
print('取る作品', len(ids), flush=True)
Q = 'query($ids:[Int]){Page(perPage:50){media(id_in:$ids,type:ANIME){id title{romaji}}}}'
fail = 0
for i in range(0, len(ids), 50):
    chunk = ids[i:i + 50]
    body = json.dumps({'query': Q, 'variables': {'ids': chunk}}).encode()
    for t in range(4):
        try:
            req = urllib.request.Request('https://graphql.anilist.co', data=body, headers={'Content-Type': 'application/json', 'Accept': 'application/json', 'User-Agent': UA})
            d = json.load(urllib.request.urlopen(req, timeout=60))
            for x in d['data']['Page']['media']:
                out[str(x['id'])] = x['title']['romaji']
            fail = 0
            break
        except Exception as e:
            print('再試行', t, e, flush=True); time.sleep(30 * (t + 1))
    else:
        fail += 1
        if fail >= 3: raise SystemExit('続けて失敗したので止めます')
    if i // 50 % 10 == 0:
        print(i + len(chunk), '/', len(ids), flush=True)
        json.dump(out, open(out_path, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    time.sleep(2.5)   # 1分に30回までの決まりを守る
json.dump(out, open(out_path, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print('ローマ字題名', len(out))
