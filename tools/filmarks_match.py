"""Filmarks の一覧（data/filmarks-list.json）を台帳の作品と、題名と年で結び付ける。

使い方：python3 tools/filmarks_match.py
出力：
  catalog/filmarks/{movie,tv}/<年>.json … {作品ID: "a1436/4249"（テレビ。/animes/1436/4249）または "m107190"（映画。/movies/107190）}
  data/filmarks-unsure.json             … 迷う作品（候補つき）。確認ページで依頼者が選ぶ
  data/filmarks-decisions.json          … 依頼者の判断 {作品ID: "a…"/"m…" または "none"}。最優先で使い、消さない
結び付けの決まり：
  題名の末尾の「（第1期）」は外し、「第一章」は「第1章」にしてから比べる
  候補が1つで題名がほぼ同じ（8割5分以上が一致、年が前後1年以内）なら確か
  確か … 題名（全角半角・カタカナひらがな・記号の違いは無視）が一致し、年が前後1年以内で、候補が1つに絞れる
  迷う … 題名がほぼ同じ（文字の9割以上が一致）か、題名は一致しても候補が複数あるもの
"""
import difflib, glob, json, os, re, unicodedata

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
P = lambda *a: os.path.join(ROOT, *a)


def norm(s):
    s = unicodedata.normalize('NFKC', s or '').lower()
    s = re.sub(r'[ァ-ヶ]', lambda m: chr(ord(m.group()) - 0x60), s)
    s = re.sub(r'^(劇場版|映画|劇場アニメ)', '', re.sub(r'\s', '', s))
    return re.sub(r'[・･.,、。!?「」『』【】\[\]()（）〈〉《》〜~\-–—―:：;；\'"’”/／♥☆★♪・]', '', s)


def code(url):
    m = re.search(r'/animes/(\d+/\d+)', url)
    if m:
        return 'a' + m.group(1)
    m = re.search(r'/movies/(\d+)', url)
    return 'm' + m.group(1) if m else ''


def main():
    fl = json.load(open(P('data', 'filmarks-list.json'), encoding='utf-8'))
    rows = json.load(open(P('catalog', 'search-titles.json'), encoding='utf-8'))
    dec = json.load(open(P('data', 'filmarks-decisions.json'), encoding='utf-8')) if os.path.exists(P('data', 'filmarks-decisions.json')) else {}
    by = {'tv': {}, 'movie': {}}
    for k, t, u, y, *_ in fl:
        by[k].setdefault(norm(t), []).append((t, u, int(y) if str(y).isdigit() else None))
    keys = {k: list(v) for k, v in by.items()}
    found, unsure = {}, []
    for wid, title, date, *_ in rows:
        kind = 'movie' if wid.startswith('f') else 'tv'
        y = int(date[:4])
        if wid in dec:
            if dec[wid] != 'none':
                found[wid] = dec[wid]
            continue
        # 「（第1期）」「（第1クール）」は Filmarks では付かないことが多い。漢数字の章は数字に
        t2 = re.sub(r'\s*[（(]第[1一]期[）)]$', '', title)
        t2 = re.sub(r'第([一二三四五六七八九])章', lambda m: '第%d章' % ('一二三四五六七八九'.index(m.group(1)) + 1), t2)
        n = norm(t2)
        near = lambda c: c[2] is None or abs(c[2] - y) <= 1
        exact = [c for c in by[kind].get(n, []) if near(c)]
        if len(exact) == 1:
            found[wid] = code(exact[0][1]); continue
        if len(exact) > 1:
            same = [c for c in exact if c[2] == y]
            if len(same) == 1:
                found[wid] = code(same[0][1]); continue
            unsure.append({'id': wid, 'title': title, 'date': date, 'cands': [{'t': c[0], 'u': c[1], 'y': c[2]} for c in exact[:4]]}); continue
        # 題名がほぼ同じもの（年が前後1年以内）
        cands = []
        for k2 in difflib.get_close_matches(n, keys[kind], n=6, cutoff=0.9):
            cands += [c for c in by[kind][k2] if near(c)]
        # 候補が1つで、題名の文字の8割5分以上が一致すれば確か
        if len(cands) == 1 and difflib.SequenceMatcher(None, n, norm(cands[0][0])).ratio() >= 0.85:
            found[wid] = code(cands[0][1]); continue
        if cands:
            unsure.append({'id': wid, 'title': title, 'date': date, 'cands': [{'t': c[0], 'u': c[1], 'y': c[2]} for c in cands[:4]]})
    # 年ごとに書き出す
    if os.path.isdir(P('catalog', 'filmarks')):
        import shutil; shutil.rmtree(P('catalog', 'filmarks'))
    years = {r[0]: r[2][:4] for r in rows}
    out = {}
    for wid, c in found.items():
        kind = 'movie' if wid.startswith('f') else 'tv'
        out.setdefault((kind, years[wid]), {})[wid] = c
    for (kind, y), d in out.items():
        os.makedirs(P('catalog', 'filmarks', kind), exist_ok=True)
        json.dump(dict(sorted(d.items())), open(P('catalog', 'filmarks', kind, y + '.json'), 'w', encoding='utf-8'), separators=(',', ':'))
    json.dump(unsure, open(P('data', 'filmarks-unsure.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    tv = sum(1 for w in found if not w.startswith('f')); mv = len(found) - tv
    print('結び付いた', len(found), '（テレビ', tv, '・映画', mv, '）　迷う', len(unsure), '　台帳', len(rows))


if __name__ == '__main__':
    main()
