"""anime-database の SQLite（作品台帳）から、ページが読む年ごとの作品一覧を書き出す。

使い方：python3 tools/build_catalog.py ../anime-database/data/db/anime_credits.sqlite
出力：catalog/index.json と catalog/{movie,tv}/<年>.json
  各年のファイルは [作品ID, 題名, 月日(MM-DD または空), 制作会社, 監督] の配列。
  6番目は上映時間（分。映画だけ。テレビと不明は 0）、7番目はウィキペディアの記事名（題名と同じで節もなければ空。節は「記事#節」）。上映時間は同じリポジトリの data/films/映画台帳.csv から作品IDで引く。
  テレビのクールはページ側で放送開始月から決める（1〜3月＝冬、4〜6＝春、7〜9＝夏、10〜12＝秋）。
レビュー・受賞歴などページ上の編集は data/ にあり、ここでは触らない。
"""
import json, os, re, shutil, sqlite3, sys

db = sys.argv[1]
# 依頼者が「完全に不要」とした作品（作品ID→題名）。書き出しから外す
here = os.path.dirname(os.path.abspath(__file__))
exclude_path = os.path.join(here, '..', 'data', 'exclude.json')
exclude = json.load(open(exclude_path, encoding='utf-8')) if os.path.exists(exclude_path) else {}
import csv
film_csv = os.path.join(os.path.dirname(os.path.abspath(db)), '..', 'films', '映画台帳.csv')
minutes, film_article = {}, {}
if os.path.exists(film_csv):
    for x in csv.DictReader(open(film_csv, encoding='utf-8-sig')):
        m = re.search(r'(\d+)\s*分', x.get('上映時間', ''))
        if m: minutes[x['作品ID']] = int(m.group(1))
        film_article[x['作品ID']] = x.get('記事', '') + ('#' + x['記事の節'] if x.get('記事の節') else '')
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'catalog')
c = sqlite3.connect(db)
rows = c.execute("""select w.work_id, w.era, w.title, w.start_date, w.studio,
  coalesce(m.chief_director, m.director), w.article from works w join work_main m using(work_id)""").fetchall()

out = {'movie': {}, 'tv': {}}
for wid, era, title, date, studio, director, article in rows:
    m = re.match(r'(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?', date or '')
    if not m:
        continue
    if wid in exclude:
        continue
    kind = 'movie' if era == '映画' else 'tv'
    md = (m.group(2) or '') + ('-' + m.group(3) if m.group(3) else '') if m.group(2) else ''
    row = [wid, title, md, studio or '', director or '', minutes.get(wid, 0) if kind == 'movie' else 0]
    art = film_article.get(wid) or article or '' if kind == 'movie' else article or ''
    row.append('' if art == title else art)
    out[kind].setdefault(m.group(1), []).append(row)

# 作品一覧のフォルダだけを作り直す（表紙の一覧 thumbs.json など、ほかの処理が作るファイルは残す）
for kind in ('movie', 'tv'):
    if os.path.isdir(os.path.join(root, kind)):
        shutil.rmtree(os.path.join(root, kind))
index = {}
for kind, years in out.items():
    os.makedirs(os.path.join(root, kind), exist_ok=True)
    index[kind] = {}
    for y, ws in years.items():
        ws.sort(key=lambda w: (w[2] or '99', w[1]))
        with open(os.path.join(root, kind, y + '.json'), 'w', encoding='utf-8') as f:
            json.dump(ws, f, ensure_ascii=False, separators=(',', ':'))
        index[kind][y] = len(ws)
# 閲覧ページの検索用：作品名の索引と、監督・スタジオの索引を分けて書く（必要なときだけ読む）
titles, staff = [], []
for kind, years in out.items():
    for y, ws in sorted(years.items()):
        for w in ws:
            titles.append([w[0], w[1], y + ('-' + w[2] if w[2] else ''), w[5] if len(w) > 5 else 0])
            staff.append([w[0], w[4], w[3]])
for name, data in (('search-titles.json', titles), ('search-staff.json', staff)):
    with open(os.path.join(root, name), 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
# 年表の見出しの作品数用：映画の年ごとの [短編, 中編, 総集編の短編, 総集編の中編] の本数
_sp = os.path.join(here, '..', 'data', 'soshu.json')
_soshu = json.load(open(_sp, encoding='utf-8')) if os.path.exists(_sp) else {}
_len = {}
for y, ws in out.get('movie', {}).items():
    ms = [(w[5], w[0] in _soshu) for w in ws if len(w) > 5 and w[5]]
    _len[y] = [sum(a <= m < b and s == q for m, s in ms) for q in (False, True) for a, b in ((0, 30), (30, 60))]
index['len'] = {y: v for y, v in _len.items() if any(v)}
with open(os.path.join(root, 'index.json'), 'w', encoding='utf-8') as f:
    json.dump(index, f, ensure_ascii=False, separators=(',', ':'))
# 表紙の一覧を年ごとに分け、ページの読み込みの目印を付け直す
import importlib.util
_spec = importlib.util.spec_from_file_location('split_thumbs', os.path.join(here, 'split_thumbs.py'))
_st = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_st)
_st.split(); _st.stamp()
print('上映時間あり', len(minutes)); print({k: (len(v), sum(v.values())) for k, v in index.items() if k != 'len'})
