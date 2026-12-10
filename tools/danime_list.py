"""dアニメストアの全アニメ一覧（50音順のページ c_all_pc が使う一覧の窓口 WS000108）から、
全作品の作品番号・題名・見放題かレンタルかを集めて data/danime-works.json に書く。
検索ページ（robots.txt で断られている sch・sch_pc）は使わない。

使い方：
  python3 tools/danime_list.py --rows 1      # あ行だけ試す
  python3 tools/danime_list.py               # 全部（あ〜わ行）
"""
import argparse, json, sys, time, urllib.request

URL = ('https://animestore.docomo.ne.jp/animestore/rest/WS000108?workTypeList=anime&length={n}&start={s}'
       '&mainKeyVisualSize=2&initialCollectionKey={r}&consonantKey={c}&vodTypeList=svod_tvod')
N = 100


def get(r, c, s):
    for i in range(3):
        try:
            req = urllib.request.Request(URL.format(n=N, s=s, r=r, c=c), headers={'User-Agent': 'Mozilla/5.0 (anime-review-list)'})
            with urllib.request.urlopen(req, timeout=30) as f:
                j = json.load(f)
            return j.get('data') or {}
        except Exception as e:
            print('  再試行', i + 1, e, file=sys.stderr)
            time.sleep(5 * (i + 1))
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rows', default='1-10')
    a = ap.parse_args()
    r0, r1 = (map(int, a.rows.split('-')) if '-' in a.rows else (int(a.rows), int(a.rows)))
    out = {}
    for r in range(r0, r1 + 1):
        for c in range(1, 6):
            s, total, got = 0, None, 0
            while True:
                d = get(r, c, s)
                time.sleep(1)
                if d is None:
                    print(f'{r}-{c} 取得失敗', file=sys.stderr)
                    break
                L = d.get('workList') or []
                total = d.get('maxCount', 0)
                for w in L:
                    out[w['workId']] = [w['workInfo']['workTitle'], w['workInfo'].get('vodType', '')]   # 題名、svod=見放題・tvod=レンタル
                got += len(L)
                s += N
                if not L or s >= total:
                    break
            print(f'行{r}・段{c}：{got}件（一覧の件数 {total}）')
    json.dump(dict(sorted(out.items(), key=lambda x: int(x[0]))), open('data/danime-works.json', 'w'), ensure_ascii=False, indent=0)
    print('合計', len(out), '作品', time.strftime('%Y-%m-%d'))


if __name__ == '__main__':
    main()
