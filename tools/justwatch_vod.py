"""JustWatch（日本）から作品ごとの配信先を集め、catalog/vod/{k}/{y}.json に書く。

作品名で JustWatch を検索し、次の順で同じ作品かを確かめる：
  1. IMDb・TMDb の番号（catalog/ext の im・tm・tt）が一致する
  2. 題名（空白・記号を除いて）が同じで、年が±1以内\n  どちらも映画は映画、テレビはテレビの項目だけを見る
どちらにも当たらない作品は書かない（取り違えを避ける）。

使い方：
  python3 tools/justwatch_vod.py --limit 10          # 先頭から10作品だけ試す
  python3 tools/justwatch_vod.py --kind movie --years 2020-2026
  python3 tools/justwatch_vod.py                     # 全作品
"""
import argparse, glob, json, os, re, sys, time, unicodedata, urllib.request

API = 'https://apis.justwatch.com/graphql'
Q = ('query S($q:String!,$c:Country!,$l:Language!){popularTitles(country:$c,first:8,filter:{searchQuery:$q}){edges{node{'
     'id objectType content(country:$c,language:$l){title originalTitle originalReleaseYear fullPath externalIds{imdbId tmdbId}} '
     'offers(country:$c,platform:WEB){monetizationType standardWebURL package{clearName shortName}}}}}}')
ORDER = {'FLATRATE': 0, 'FREE': 1, 'ADS': 1, 'RENT': 2, 'BUY': 3}   # 見放題・無料・レンタル・購入


def norm(s):
    s = unicodedata.normalize('NFKC', s or '').lower()
    s = re.sub(r'[（(].*?[）)]', '', s)
    return re.sub(r'[\s・:：!！?？「」『』〜~\-‐–—.,、。☆★♪]', '', s)


def ask(title, tries=3):
    body = json.dumps({'operationName': 'S', 'variables': {'q': title, 'c': 'JP', 'l': 'ja'}, 'query': Q}).encode()
    for i in range(tries):
        try:
            req = urllib.request.Request(API, body, {'Content-Type': 'application/json', 'User-Agent': 'Mozilla/5.0 (anime-review-list)'})
            with urllib.request.urlopen(req, timeout=30) as r:
                return [e['node'] for e in json.load(r)['data']['popularTitles']['edges']]
        except Exception as e:
            print('  再試行', i + 1, e, file=sys.stderr)
            time.sleep(5 * (i + 1))
    return None


def pick(nodes, k, y, title, x):
    want = 'MOVIE' if k == 'movie' else 'SHOW'
    nodes = [n for n in nodes if n.get('objectType') == want]   # 映画は映画、テレビはテレビだけ
    ids = {x.get('im')} - {None}
    tmdb = {str(x[c]) for c in (('tm', 'tvm') if k == 'movie' else ('tt', 'tv')) if x.get(c)}
    for n in nodes:   # 1. 番号が一致
        ex = (n.get('content') or {}).get('externalIds') or {}
        if (ex.get('imdbId') and ex['imdbId'] in ids) or (ex.get('tmdbId') and str(ex['tmdbId']) in tmdb):
            return n, 'id'
    # 2. 題名と年（番号はシリーズ全体の記事のものが混じるので、番号が合わなくてもこちらで確かめる）
    t = norm(title)
    for n in nodes:
        c = n.get('content') or {}
        if norm(c.get('title')) == t or norm(c.get('originalTitle')) == t:
            ry = c.get('originalReleaseYear')
            if ry and abs(ry - int(y)) <= 1:
                return n, 'title'
    return None, ''


def offers(n):
    seen, out = set(), []
    for o in n.get('offers') or []:
        p = o['package']
        key = (p['shortName'], o['monetizationType'])
        if key in seen or o['monetizationType'] not in ORDER:
            continue
        seen.add(key)
        out.append([p['clearName'], p['shortName'], o['monetizationType'], o['standardWebURL']])
    out.sort(key=lambda a: (ORDER[a[2]], a[0]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--kind', choices=['tv', 'movie'])
    ap.add_argument('--years')
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--sleep', type=float, default=1.0)
    a = ap.parse_args()
    y0, y1 = (map(int, a.years.split('-')) if a.years else (0, 9999))
    done = 0
    stat = {'id': 0, 'title': 0, 'none': 0, 'err': 0}
    for k in ([a.kind] if a.kind else ['tv', 'movie']):
        for f in sorted(glob.glob(f'catalog/{k}/*.json')):
            y = os.path.basename(f)[:4]
            if not y.isdigit() or not (y0 <= int(y) <= y1):
                continue
            ext = {}
            if os.path.exists(f'catalog/ext/{k}/{y}.json'):
                ext = json.load(open(f'catalog/ext/{k}/{y}.json'))
            outp = f'catalog/vod/{k}/{y}.json'
            out = json.load(open(outp)) if os.path.exists(outp) else {}
            for w in json.load(open(f)):
                if a.limit and done >= a.limit:
                    break
                wid, title = w[0], w[1]
                nodes = ask(title)
                time.sleep(a.sleep)
                done += 1
                if nodes is None:
                    stat['err'] += 1
                    continue
                n, how = pick(nodes, k, y, title, ext.get(wid, {}))
                if not n:
                    stat['none'] += 1
                    out.pop(wid, None)
                    print(f'{k}/{y} {title} → 見つからず')
                    continue
                stat[how] += 1
                o = offers(n)
                out[wid] = {'p': n['content']['fullPath'], 'm': how, 'o': o}
                print(f'{k}/{y} {title} → {n["content"]["title"]}（{how}）', ' / '.join(f'{x[0]}:{x[2]}' for x in o[:8]))
            if out:
                os.makedirs(os.path.dirname(outp), exist_ok=True)
                json.dump(out, open(outp, 'w'), ensure_ascii=False, separators=(',', ':'))
            if a.limit and done >= a.limit:
                break
    print('集計', stat, '日付', time.strftime('%Y-%m-%d'))


if __name__ == '__main__':
    main()
