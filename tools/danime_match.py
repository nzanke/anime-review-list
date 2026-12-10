"""data/danime-works.json（dアニメストアの全作品）と作品台帳を題名で照合し、catalog/danime.json に書く。
{作品ID: [dアニメストアの作品番号, 's'(見放題) か 't'(レンタル)]}
題名は空白・記号・全角半角の違いを無視して完全一致したものだけ。「!」「?」は続編の区別に使われるので残す。
台帳かdアニメストアのどちらかに同じ題名が複数ある（リメイク・映画とテレビなど）ときは、決められないので採らない。
"""
import collections, glob, json, os, re, unicodedata


def norm(s):
    s = unicodedata.normalize('NFKC', s or '').lower()
    return re.sub(r'[\s・:：「」『』〜~\-‐–—.,、。☆★♪\'"’”“()（）\[\]【】/／]', '', s)


def main():
    D = json.load(open('data/danime-works.json'))
    dm = collections.defaultdict(list)
    for wid, (t, vt) in D.items():
        dm[norm(t)].append((wid, vt))
    cat = collections.defaultdict(list)
    for f in glob.glob('catalog/tv/*.json') + glob.glob('catalog/movie/*.json'):
        for w in json.load(open(f)):
            cat[norm(w[1])].append(w[0])
    out, amb = {}, 0
    for n, L in cat.items():
        if n not in dm:
            continue
        if len(L) > 1 or len(dm[n]) > 1:
            amb += len(L)
            continue
        wid, vt = dm[n][0]
        out[L[0]] = [int(wid), 't' if vt == 'tvod' else 's']
    json.dump(dict(sorted(out.items())), open('catalog/danime.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    print('台帳', sum(map(len, cat.values())), '作品のうち一致', len(out), '・同じ題名が複数で保留', amb)


if __name__ == '__main__':
    main()
