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
    out = {}
    for p in props:
        q = f'''SELECT ?t ?v WHERE {{ ?i wdt:{p} ?v . ?a schema:about ?i ; schema:isPartOf <https://ja.wikipedia.org/> ; schema:name ?t . }}'''
        d = get('https://query.wikidata.org/sparql?format=json&query=' + urllib.parse.quote(q))
        n = 0
        for b in d['results']['bindings']:
            out.setdefault(b['t']['value'], {})[p] = b['v']['value']; n += 1
        print(p, n, '件', flush=True)
    json.dump(out, open(os.path.join(ROOT, 'data', 'wikidata-ids.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('記事', len(out))


if __name__ == '__main__':
    find() if sys.argv[1:] == ['--find'] else collect(sys.argv[1:])
