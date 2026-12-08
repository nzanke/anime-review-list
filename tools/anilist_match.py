"""台帳の作品を AniList と原題・公開年・形式で結び付け、表紙画像の名前を一覧にする（GitHub Actions で動かす）。
AniList の API はキー不要・非営利は無料。いまは1分30回の制限があるので、1回の問い合わせで10作品ずつまとめて調べる。

使い方：python3 tools/anilist_match.py [--only-new]
出力：
  catalog/thumbs.json        … 確かに結び付いた作品 {作品ID: 表紙画像の名前}（閲覧ページが使う）
  data/anilist-match.json    … 結び付けの記録 {作品ID: AniListの作品番号}
  data/anilist-unsure.json   … 迷う作品（候補つき）。確認ページで依頼者が選ぶ
  data/anilist-decisions.json… 依頼者の判断 {作品ID: AniListの作品番号 または "none"}。照合し直しても最優先で使い、消さない
"""
import difflib, json, os, re, subprocess, sys, time, unicodedata, urllib.request

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
P = lambda *a: os.path.join(ROOT, *a)
API = 'https://graphql.anilist.co'
BATCH = 10
FIELDS = 'id title{native romaji} format startDate{year month day} coverImage{large}'


def load(path, default):
    try:
        return json.load(open(path, encoding='utf-8'))
    except FileNotFoundError:
        return default


def save(path, data, compact=False):
    with open(path, 'w', encoding='utf-8') as f:
        if compact:
            json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
        else:
            json.dump(data, f, ensure_ascii=False, indent=1)


last = [0.0]
stat = {'req': 0, 'r429': 0, 'wait': 0.0}
fails = [0]   # 続けて拒否された回数。最初から拒否が続くときは早めに止める
def gql(query, variables, cost=1):
    for i in range(8):
        wait = 2.15 * cost - (time.time() - last[0])   # 1分30作品分に収める（まとめた作品数ぶん空ける）
        if wait > 0:
            time.sleep(wait)
        last[0] = time.time()
        req = urllib.request.Request(API, data=json.dumps({'query': query, 'variables': variables}).encode(),
                                     headers={'Content-Type': 'application/json', 'Accept': 'application/json',
                                              'User-Agent': 'anime-review-list/1.0 (+https://nzanke.github.io/anime-review-list/)'})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                stat['req'] += 1
                if stat['req'] <= 3 or stat['req'] % 20 == 0:
                    print('応答', stat['req'], '回目 残り', r.headers.get('X-RateLimit-Remaining'), '/', r.headers.get('X-RateLimit-Limit'), flush=True)
                fails[0] = 0
                return json.load(r).get('data') or {}
        except urllib.error.HTTPError as e:
            if e.code == 429:
                w = int(e.headers.get('Retry-After') or 60) + 1
                stat['r429'] += 1; stat['wait'] += w
                print('回数制限で待つ', w, '秒', flush=True)
                time.sleep(w); continue
            if e.code >= 500:
                time.sleep(10 * (i + 1)); continue
            body = e.read().decode('utf-8', 'replace')[:300]
            print('問い合わせの誤り', e.code, body, flush=True)
            fails[0] += 1
            if fails[0] >= 3:
                sys.exit('問い合わせが続けて拒否されたので止めます')
            return {}
        except Exception as e:
            time.sleep(5 * (i + 1))
    return {}


def norm(s):
    s = unicodedata.normalize('NFKC', s or '').lower()
    s = re.sub(r'[ァ-ヶ]', lambda m: chr(ord(m.group()) - 0x60), s)
    return re.sub(r'[\s・･.,、。!?「」『』【】\[\]()（）〈〉〜~\-–—―:：;；\'"’”/／♥☆★♪]', '', s)


def core(title):
    """検索に使う題名：劇場版・映画などの頭書きと、（第2期）などの補足を外す"""
    t = re.sub(r'^(劇場版|映画|劇場アニメ|アニメ映画)\s*', '', title)
    t = re.sub(r'[（(][^）)]*(期|シーズン|season|第\d+|シリーズ)[^）)]*[）)]\s*$', '', t, flags=re.I)
    return t.strip() or title


def short(title):
    """2回目の検索用：かっこ・記号を外し、空白や「〜」より前の部分だけにする"""
    t = core(title)
    t = re.sub(r'[「」『』【】\[\]〔〕]', ' ', t)
    t = re.split(r'\s|〜|～|~|－|-|―|:|：|／|/', t.strip())[0]
    t = t[:12] if len(t) > 12 else t
    t2 = re.sub(r'[IVXⅠ-Ⅻ0-9０-９]+$', '', t)   # 末尾の数字・ローマ数字を外す（AniList は Ⅱ を1文字で持つため）
    return t2 if len(t2) >= 3 else t


MOVIE_FMT = {'MOVIE', 'SPECIAL', 'OVA'}
TV_FMT = {'TV', 'TV_SHORT', 'ONA', 'SPECIAL'}


def judge(kind, title, year, cands):
    nt, nc = norm(title), norm(core(title))
    scored = []
    for c in cands:
        names = {norm(c['title']['native']), norm(c['title']['romaji'])}
        cy = (c.get('startDate') or {}).get('year')
        name_ok = nt in names or nc in names
        part = not name_ok and any(n and (((nc in n or n in nc) and min(len(n), len(nc)) >= 3)
                                         or difflib.SequenceMatcher(None, nc, n).ratio() >= 0.8) for n in names)
        year_ok = cy == int(year)
        near = cy is not None and abs(cy - int(year)) <= 1
        fmt_ok = c.get('format') in (MOVIE_FMT if kind == 'movie' else TV_FMT)
        s = (4 if name_ok else 2 if part else 0) + (3 if year_ok else 1 if near else 0) + (1 if fmt_ok else 0)
        scored.append((s, name_ok, year_ok, fmt_ok, c))
    scored.sort(key=lambda x: -x[0])
    if not scored:
        return 'none', None, []
    top = scored[0]
    if top[2] and top[3] and top[0] >= 6 and (len(scored) == 1 or scored[1][0] < top[0]):
        if top[1] or sum(1 for x in scored if x[2] and x[3]) == 1:
            return 'sure', top[4], []
    good = [x[4] for x in scored if x[0] >= 5][:4]
    return ('unsure', None, good) if good else ('none', None, [])


def cover_name(c):
    url = ((c or {}).get('coverImage') or {}).get('large') or ''
    if not url or 'default' in url:
        return ''
    return url.rsplit('/', 1)[-1]


def lookup(chunk, make_query):
    """10作品ずつ調べる。見つからなかった作品は短い題名でもう一度まとめて調べる"""
    data = gql(make_query(len(chunk)), {f's{i}': core(r[1]) for i, r in enumerate(chunk)}, cost=len(chunk))
    out = []
    for i, r in enumerate(chunk):
        kind = 'movie' if r[0].startswith('f') else 'tv'
        cands = ((data.get(f'a{i}') or {}).get('media')) or []
        out.append(judge(kind, r[1], r[2][:4], cands))
    retry = [i for i, (res, b, g) in enumerate(out) if res == 'none' and short(chunk[i][1]) != core(chunk[i][1]) and len(short(chunk[i][1])) >= 2]
    if retry:
        # 2回目：短い題名で、公開年の前後1年に絞って15件まで見る
        q2 = 'query { ' + ' '.join(
            f'a{j}: Page(perPage: 15) {{ media(search: {json.dumps(short(chunk[i][1]), ensure_ascii=False)}, type: ANIME, '
            f'startDate_greater: {int(chunk[i][2][:4]) - 1}0000, startDate_lesser: {int(chunk[i][2][:4]) + 2}0000) {{ {FIELDS} }} }}'
            for j, i in enumerate(retry)) + ' }'
        d2 = gql(q2, {}, cost=len(retry))
        for j, i in enumerate(retry):
            r = chunk[i]
            cands = ((d2.get(f'a{j}') or {}).get('media')) or []
            out[i] = judge('movie' if r[0].startswith('f') else 'tv', r[1], r[2][:4], cands)
    return out


def main():
    rows = json.load(open(P('catalog', 'search-titles.json'), encoding='utf-8'))
    decisions = load(P('data', 'anilist-decisions.json'), {})
    apply_only = '--apply' in sys.argv   # 依頼者の判断を当てはめるだけ（照合はしない）
    reset = '--reset' in sys.argv        # はじめからやり直す
    thumbs = {} if reset else load(P('catalog', 'thumbs.json'), {})
    match = {} if reset else load(P('data', 'anilist-match.json'), {})
    done = set() if reset else set(load(P('data', 'anilist-done.json'), []))
    # 映画を新しい順に先に、テレビを新しい順に後で
    order = sorted(rows, key=lambda r: (not r[0].startswith('f'), r[2]), reverse=False)
    order = [r for r in order if r[0].startswith('f')][::-1] + [r for r in order if not r[0].startswith('f')][::-1]
    todo = [] if apply_only else [r for r in order if r[0] not in decisions and r[0] not in done]
    def make_query(n):
        vars_def = ', '.join(f'$s{i}: String' for i in range(n))
        body = ' '.join(f'a{i}: Page(perPage: 6) {{ media(search: $s{i}, type: ANIME) {{ {FIELDS} }} }}' for i in range(n))
        return f'query ({vars_def}) {{ {body} }}'
    if '--mal' in sys.argv:
        # 結び付いた AniList の作品から、マイアニメリスト（MyAnimeList）の作品番号を取る。1回の問い合わせで50作品ずつ
        match = load(P('data', 'anilist-match.json'), {})
        mal = {} if '--reset' in sys.argv else load(P('data', 'anilist-mal.json'), {})
        todo = [(w, a) for w, a in match.items() if w not in mal]
        if '--limit' in sys.argv:
            todo = todo[:int(sys.argv[sys.argv.index('--limit') + 1])]
        by_aid = {}
        for w, a in todo:
            by_aid.setdefault(int(a), []).append(w)
        aids = list(by_aid)
        got = 0
        for b in range(0, len(aids), 50):
            chunk = aids[b:b + 50]
            d = gql('query ($ids: [Int]) { Page(perPage: 50) { media(id_in: $ids, type: ANIME) { id idMal } } }', {'ids': chunk}, cost=1)
            for m in ((d.get('Page') or {}).get('media')) or []:
                for w in by_aid.get(m['id'], []):
                    mal[w] = m.get('idMal') or 0
                    got += 1 if m.get('idMal') else 0
        save(P('data', 'anilist-mal.json'), dict(sorted(mal.items())), compact=True)
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import split_thumbs
        split_thumbs.split(); split_thumbs.stamp()
        print('マイアニメリストの番号', '調べた', len(todo), '番号あり', got, '合計', sum(1 for v in mal.values() if v), flush=True)
        if '--limit' in sys.argv:
            print('例', list(mal.items())[:5], flush=True)
        return
    if '--debug' in sys.argv:
        for q, y in [('機動戦士ガンダムII', 1981), ('機動戦士ガンダム', 1981), ('魔法少女まどか☆マギカ', 2012), ('まどか', 2012), ('Gのレコンギスタ', 2019), ('進撃の巨人', 2024), ('Mobile Suit Gundam II', 1981)]:
            d = gql('query { Page(perPage: 15) { media(search: ' + json.dumps(q, ensure_ascii=False) + f', type: ANIME, startDate_greater: {y-1}0000, startDate_lesser: {y+2}0000) {{ {FIELDS} }} }} }}', {})
            print('調べ', q, y, [(m['title']['native'], m['format'], (m['startDate'] or {}).get('year')) for m in ((d.get('Page') or {}).get('media') or [])], flush=True)
        return
    if '--timing' in sys.argv:
        t0 = time.time()
        for b in range(0, 150, BATCH):
            lookup(rows[b:b + BATCH], make_query)
        print('計測 150作品', round(time.time() - t0), '秒 問い合わせ', stat, flush=True)
        return
    if '--test' in sys.argv:
        sample = [r for r in rows if r[0] in ('f0092', 'f0311', 'f1337', 'f2227', 'f0570', 'f1883')] + rows[3000:3010] + rows[7000:7004]
        for b in range(0, len(sample), BATCH):
            chunk = sample[b:b + BATCH]
            for r, (res, best, good) in zip(chunk, lookup(chunk, make_query)):
                print('試し', r[0], r[1], r[2], '→', res, ((best or {}).get('title') or {}).get('native'), cover_name(best), [g['title']['native'] for g in good], flush=True)
        return
    print('照合する作品', len(todo), '件（依頼者の判断済み', len(decisions), '件）', flush=True)

    unsure = [] if reset else [u for u in load(P('data', 'anilist-unsure.json'), []) if u['id'] not in decisions]
    start = time.time(); last_commit = [time.time()]
    def save_all():
        save(P('catalog', 'thumbs.json'), dict(sorted(thumbs.items())), compact=True)
        save(P('data', 'anilist-match.json'), dict(sorted(match.items())), compact=True)
        save(P('data', 'anilist-unsure.json'), unsure)
        save(P('data', 'anilist-done.json'), sorted(done), compact=True)
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import split_thumbs
        split_thumbs.split(); split_thumbs.stamp()
    def commit(msg):
        save_all()
        if not os.environ.get('GITHUB_ACTIONS'):
            return
        subprocess.run('git add catalog/thumbs.json catalog/thumbs catalog/mal search.html edit.html data/anilist-*.json && (git diff --cached --quiet || git commit -q -m "' + msg + '") '
                       '&& for i in 1 2 3; do git pull --rebase -q && git push -q && break; sleep 5; done', shell=True)
        last_commit[0] = time.time()
    for b in range(0, len(todo), BATCH):
        chunk = todo[b:b + BATCH]
        results = lookup(chunk, make_query)
        for i, r in enumerate(chunk):
            wid, title, date = r[0], r[1], r[2]
            res, best, good = results[i]
            done.add(wid)
            if res == 'sure':
                match[wid] = best['id']
                n = cover_name(best)
                if n:
                    thumbs[wid] = n
            elif res == 'unsure':
                unsure.append({'id': wid, 'title': title, 'date': date,
                               'cands': [{'aid': c['id'], 'title': c['title']['native'] or c['title']['romaji'],
                                          'format': c.get('format'), 'year': (c.get('startDate') or {}).get('year'),
                                          'cover': cover_name(c)} for c in good]})
        if (b // BATCH) % 50 == 0:
            print(b + len(chunk), '/', len(todo), '件済み　結び付いた', len(match), '迷う', len(unsure), flush=True)
        if time.time() - last_commit[0] > 1800:
            commit(f'AniListの表紙画像の照合（途中経過：{len(done)}件まで）')
        if time.time() - start > 4.5 * 3600:
            print('時間の区切りに来たので、ここまでを保存して次の回に回します', flush=True)
            open(P('.anilist-more'), 'w').write('1')
            break

    # 依頼者の判断を反映（選んだ作品の表紙を取り直す）
    picked = [(w, a) for w, a in decisions.items() if a != 'none']
    for w, a in decisions.items():
        if a == 'none':
            match.pop(w, None); thumbs.pop(w, None)
    for b in range(0, len(picked), BATCH):
        chunk = picked[b:b + BATCH]
        q = 'query { ' + ' '.join(f'a{i}: Media(id: {int(a)}) {{ {FIELDS} }}' for i, (w, a) in enumerate(chunk)) + ' }'
        data = gql(q, {}, cost=len(chunk))
        for i, (w, a) in enumerate(chunk):
            match[w] = int(a)
            n = cover_name(data.get(f'a{i}'))
            if n:
                thumbs[w] = n

    save_all()
    print('結び付いた', len(match), '表紙あり', len(thumbs), '迷う', len(unsure), flush=True)


main()
