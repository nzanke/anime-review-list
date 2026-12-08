"""Wikidata から、日本語版ウィキペディアの記事名ごとに外部サイトの作品番号を集める。

使い方：
  python3 tools/wikidata_ids.py --find          … 使える項目（プロパティ）を探して表示するだけ
  python3 tools/wikidata_ids.py P1 P2 …         … 指定した項目の番号を集めて data/wikidata-ids.json に書く
出力：{記事名: {プロパティ: 番号}}（日本語版ウィキペディアの記事がある Wikidata の項目だけ）
"""
import json, os, sys, time, urllib.parse, urllib.request
UA = {'User-Agent': 'anime-review-list/1.0 (https://github.com/nzanke/anime-review-list)'}
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')


def get(url, data=None):
    for i in range(5):
        try:
            req = urllib.request.Request(url, data=data, headers=dict(UA, Accept='application/sparql-results+json'))
            raw = urllib.request.urlopen(req, timeout=300).read().decode('utf-8', 'replace')
            return json.loads(raw, strict=False)   # 記事名に制御文字が混じることがある
        except Exception as e:
            print('再試行', i, e, flush=True); time.sleep(10 * (i + 1))
    raise SystemExit('取得できませんでした')


def find():
    for q in ['allcinema', 'eiga.com', '映画.com', 'Yahoo', 'sakuhindb', '作品データベース', 'Eiren', 'MPPAJ', '日本映画製作者連盟', 'Filmarks', 'MyAnimeList', 'Movie Walker', 'KINENOTE', 'JMDb', 'Japanese Cinema Database', 'Media Arts Database']:
        d = get('https://www.wikidata.org/w/api.php?action=wbsearchentities&type=property&language=ja&uselang=ja&format=json&limit=10&search=' + urllib.parse.quote(q))
        for x in d.get('search', []):
            print(q, '→', x['id'], x.get('label'), '|', x.get('description', ''))
        d = get('https://www.wikidata.org/w/api.php?action=wbsearchentities&type=property&language=en&format=json&limit=10&search=' + urllib.parse.quote(q))
        for x in d.get('search', []):
            print(q, '→', x['id'], x.get('label'), '|', x.get('description', ''))


def collect(props):
    # 既にある番号に足す（大きな問い合わせは途中で切れるので、項目を分けて動かせるように）
    path = os.path.join(ROOT, 'data', 'wikidata-ids.json')
    out = json.load(open(path, encoding='utf-8')) if os.path.exists(path) else {}
    for p in props:
        # --anime のときはアニメの作品（種類・ジャンルがアニメ、または MyAnimeList の番号あり）に絞る。実写も含む大きな項目は答えが途中で切れるため
        an = '''{ ?i wdt:P31 ?t0 . VALUES ?t0 { wd:Q202866 wd:Q20650540 wd:Q581714 wd:Q1107 wd:Q17175676 wd:Q63952888 wd:Q100269041 } } UNION { ?i wdt:P136 ?g0 . VALUES ?g0 { wd:Q202866 wd:Q1107 wd:Q11425 } } UNION { ?i wdt:P4086 [] }''' if ANIME else ''
        q = f'''SELECT ?t ?v WHERE {{ ?i wdt:{p} ?v . {an} ?a schema:about ?i ; schema:isPartOf <https://ja.wikipedia.org/> ; schema:name ?t . }}'''
        d = get('https://query.wikidata.org/sparql?format=json&query=' + urllib.parse.quote(q))
        n = 0
        for b in d['results']['bindings']:
            out.setdefault(b['t']['value'], {})[p] = b['v']['value']; n += 1
        print(p, n, '件', flush=True)
    json.dump(out, open(os.path.join(ROOT, 'data', 'wikidata-ids.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('記事', len(out))


def labels(props):
    # 記事名で結び付かない作品のため、日本語の題名と最初の公開年も集める → data/wikidata-labels.json [[題名, 年, {プロパティ: 番号}], …]
    items = {}
    for p in props:
        # アニメの作品だけ（種類がアニメ映画・アニメのテレビ番組など、またはジャンルがアニメ）。実写も含む大きな項目は答えが途中で切れるため
        an = '''{ ?i wdt:P31 ?t . VALUES ?t { wd:Q202866 wd:Q20650540 wd:Q581714 wd:Q1107 wd:Q17175676 wd:Q63952888 wd:Q100269041 } } UNION { ?i wdt:P136 ?g . VALUES ?g { wd:Q202866 wd:Q1107 wd:Q11425 } }'''
        q = f'''SELECT ?i ?l ?d ?v WHERE {{ ?i wdt:{p} ?v . {an} ?i rdfs:label ?l . FILTER(LANG(?l)="ja") OPTIONAL {{ ?i wdt:P577|wdt:P580 ?d }} }}'''   # 公開日、なければ放送開始日（テレビシリーズ）
        d = get('https://query.wikidata.org/sparql?format=json&query=' + urllib.parse.quote(q))
        for b in d['results']['bindings']:
            it = items.setdefault(b['i']['value'], {'l': b['l']['value'], 'y': None, 'p': {}})
            it['p'][p] = b['v']['value']
            if 'd' in b and b['d']['value'][:4].lstrip('-').isdigit():
                y = int(b['d']['value'][:4]); it['y'] = y if it['y'] is None else min(it['y'], y)
        print(p, len(d['results']['bindings']), '件', flush=True)
    # 既にある分に足す（大きな問い合わせは途中で切れるので、項目ごとに分けて動かせるように）
    path = os.path.join(ROOT, 'data', 'wikidata-labels.json')
    old = json.load(open(path, encoding='utf-8')) if os.path.exists(path) else []
    have = {(l, y, json.dumps(p, sort_keys=True)) for l, y, p in old}
    out = old + [[v['l'], v['y'], v['p']] for v in items.values() if (v['l'], v['y'], json.dumps(v['p'], sort_keys=True)) not in have]
    json.dump(out, open(os.path.join(ROOT, 'data', 'wikidata-labels.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('項目', len(out))


if __name__ == '__main__':
    a = sys.argv[1:]
    ANIME = '--anime' in a
    a = [x for x in a if x != '--anime']
    find() if a == ['--find'] else labels(a[1:]) if a[:1] == ['--labels'] else collect(a)
