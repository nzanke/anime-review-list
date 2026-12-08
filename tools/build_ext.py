"""Wikidata の作品番号（data/wikidata-ids.json）を台帳の作品に結び付け、年ごとに書き出す。

使い方：python3 tools/build_ext.py
出力：catalog/ext/{movie,tv}/<年>.json … {作品ID: {a: allcinema, e: 映画.com, f: Filmarks（"movies/…"）, m: MyAnimeList, k: KINENOTE, kf: Keyframe の住所, al: AniList, tz: アニメ大全, ah: アニメハック, sy: しょぼいカレンダー, ma: メディア芸術データベース}}
結び付け：台帳の日本語版ウィキペディア記事名（節つき「記事#節」はシリーズ記事の一部なので使わない）
"""
import glob, json, os, shutil
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
P = lambda *a: os.path.join(ROOT, *a)
KEY = {'P2465': 'a', 'P7222': 'e', 'P13904': 'f', 'P4086': 'm', 'P2508': 'k', 'P11039': 'tz', 'P14825': 'ah', 'P11648': 'sy', 'P7886': 'ma', 'P5646': 'ad', 'P1985': 'ann', 'P11495': 'kt', 'P11349': 'ap', 'P12489': 'lc', 'P12427': 'nm', 'P12477': 'as', 'P5845': 'acl', 'P7017': 'acd', 'P345': 'im', 'P4947': 'tm', 'P4983': 'tt', 'P4835': 'tv', 'P12196': 'tvm', 'P8013': 'trs', 'P12492': 'trm', 'P6127': 'lb', 'P1258': 'rt', 'P5732': 'bg', 'P4529': 'dbn', 'P6367': 'bh', 'P2529': 'cs', 'P12096': 'kb', 'P2603': 'kp', 'P480': 'fa', 'P1265': 'alc', 'P3138': 'of', 'P5032': 'fw'}
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from filmarks_match import norm
W = json.load(open(P('data', 'wikidata-ids.json'), encoding='utf-8'))
# 記事名で結び付かない作品は、Wikidata の日本語の題名（全角半角などの違いは無視）と公開年（前後1年）が一致し、候補が1つのときだけ
LB = {}
if os.path.exists(P('data', 'wikidata-labels.json')):
    for l, y, ids in json.load(open(P('data', 'wikidata-labels.json'), encoding='utf-8')):
        LB.setdefault(norm(l), []).append((y, ids))
nl = 0
AM = json.load(open(P('data', 'anilist-match.json'), encoding='utf-8'))
RJ = json.load(open(P('data', 'anilist-romaji.json'), encoding='utf-8')) if os.path.exists(P('data', 'anilist-romaji.json')) else {}
if os.path.isdir(P('catalog', 'ext')):
    shutil.rmtree(P('catalog', 'ext'))
n = 0
for k in ['movie', 'tv']:
    for f in sorted(glob.glob(P('catalog', k, '*.json'))):
        out = {}
        for r in json.load(open(f, encoding='utf-8')):
            wk = r[6] if len(r) > 6 and r[6] else r[1]
            if '#' not in wk and wk in W:
                out[r[0]] = {KEY[p]: v for p, v in W[wk].items() if p in KEY}
                continue
            y = int(r[2][:4]) if len(r) > 2 and str(r[2])[:4].isdigit() else int(os.path.basename(f)[:4])
            c = [ids for yy, ids in LB.get(norm(r[1]), []) if yy is not None and abs(yy - y) <= 1]
            # 同じ作品が項目ごとに別々に並ぶことがあるので、番号がぶつからなければ一つにまとめる
            m, ok = {}, True
            for ids in c:
                for p, v in ids.items():
                    if p in m and m[p] != v:
                        ok = False
                    m[p] = v
            if c and ok:
                out[r[0]] = {KEY[p]: v for p, v in m.items() if p in KEY}; nl += 1
        # Keyframe Staff List：2000年以降の作品に、AniList のローマ字題名から住所を組み立てる（小文字にして空白を「-」）。ページがあるかは確かめていない
        for r in json.load(open(f, encoding='utf-8')):
            aid = AM.get(r[0])
            if aid:
                out.setdefault(r[0], {})['al'] = aid   # AniList の作品ページ
            if int(os.path.basename(f)[:4]) >= 2000 and aid and str(aid) in RJ:
                out.setdefault(r[0], {})['kf'] = RJ[str(aid)].lower().replace(' ', '-')
        if out:
            os.makedirs(P('catalog', 'ext', k), exist_ok=True)
            json.dump(out, open(P('catalog', 'ext', k, os.path.basename(f)), 'w', encoding='utf-8'), separators=(',', ':'))
            n += len(out)
print('結び付いた作品', n, '（うち題名と年で', nl, '）')
