"""Wikidata の項目の、作品ページの住所の形（P1630）を表示するだけ。"""
import json, sys, urllib.parse, urllib.request
UA = 'anime-review-list/1.0 (+https://nzanke.github.io/anime-review-list/)'
ps = ' '.join('wd:' + x for x in sys.argv[1:])
q = 'SELECT ?p ?f WHERE { VALUES ?p { %s } ?p wdt:P1630 ?f }' % ps
req = urllib.request.Request('https://query.wikidata.org/sparql?format=json&query=' + urllib.parse.quote(q), headers={'User-Agent': UA, 'Accept': 'application/sparql-results+json'})
for b in json.load(urllib.request.urlopen(req, timeout=120))['results']['bindings']:
    print('FMT', b['p']['value'].split('/')[-1], b['f']['value'])
