"""Wikidata と AniList に、どの外部サイトの情報があるかを数えるだけ（保存はしない）。"""
import collections, json, time, urllib.parse, urllib.request, random, os
UA = 'anime-review-list/1.0 (+https://nzanke.github.io/anime-review-list/)'
q = '''SELECT ?p ?l (COUNT(*) AS ?c) WHERE { ?i wdt:P4086 [] . ?i ?pd [] . ?p wikibase:directClaim ?pd ; wikibase:propertyType wikibase:ExternalId .
 OPTIONAL { ?p rdfs:label ?l FILTER(LANG(?l)="ja") } } GROUP BY ?p ?l ORDER BY DESC(?c) LIMIT 70'''
req = urllib.request.Request('https://query.wikidata.org/sparql?format=json&query=' + urllib.parse.quote(q), headers={'User-Agent': UA, 'Accept': 'application/sparql-results+json'})
d = json.loads(urllib.request.urlopen(req, timeout=300).read().decode('utf-8', 'replace'), strict=False)
print('== Wikidata（MyAnimeList の番号を持つ項目）')
for b in d['results']['bindings']:
    print(b['c']['value'], b['p']['value'].split('/')[-1], b.get('l', {}).get('value', ''))
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
ids = list({v for v in json.load(open(os.path.join(ROOT, 'data', 'anilist-match.json'))).values()})
random.seed(1); ids = random.sample(ids, 200)
C = collections.Counter(); T = {}
for i in range(0, 200, 50):
    body = json.dumps({'query': 'query($ids:[Int]){Page(perPage:50){media(id_in:$ids){externalLinks{site type language}}}}', 'variables': {'ids': ids[i:i+50]}}).encode()
    r = json.load(urllib.request.urlopen(urllib.request.Request('https://graphql.anilist.co', data=body, headers={'Content-Type': 'application/json', 'User-Agent': UA}), timeout=60))
    for m in r['data']['Page']['media']:
        for s in {(x['site'], x['type'], x.get('language') or '') for x in m['externalLinks']}:
            C[s] += 1
    time.sleep(3)
print('== AniList の外部リンク（台帳の200作品のうち何作品にあるか）')
for (s, t, l), c in C.most_common(60):
    print(c, s, t, l)
