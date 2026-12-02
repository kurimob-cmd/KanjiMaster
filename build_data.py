#!/usr/bin/env python3
# かんじマスター用データ生成スクリプト
#
# 学年別リスト: 現行の学年別漢字配当表（2017年告示・全1026字）。
#   kanjiapi.dev の grade エンドポイントは旧配当表（1006字: 80/160/200/200/185/181）のため
#   学年リストには使えない。Wikipedia「学年別漢字配当表」の現行表から取得し、
#   件数 (80/160/200/202/193/191 = 1026) を検証する。
# 読み: kanjiapi.dev の漢字別エンドポイント (kun_readings / on_readings)。
#
# 代表読みの決定ルール:
#   1. kun_readings から、カタカナを含む項目（シリング等の外来語当て字読み）を除外する
#   2. 残りの先頭を取り、表記上の区切り記号 "."（送り仮名境界）と "-"（語幹・接尾の印）を除去
#      （例: まな.ぶ -> まなぶ / ひと- -> ひと）
#   3. kun が無ければ on_readings の先頭をひらがなに変換
#
# 取得結果は data_raw.json にキャッシュし、再実行時はキャッシュを使う。
import json
import os
import re
import sys
import time
import urllib.request
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE = "https://kanjiapi.dev/v1/kanji"
WIKI_API = ("https://ja.wikipedia.org/w/api.php?action=parse"
            "&page=%E5%AD%A6%E5%B9%B4%E5%88%A5%E6%BC%A2%E5%AD%97%E9%85%8D%E5%BD%93%E8%A1%A8"
            "&prop=wikitext&format=json")
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE_PATH = os.path.join(HERE, "data_raw.json")
SNIPPET_PATH = os.path.join(HERE, "kanji_data_snippet.js")

EXPECTED = {1: 80, 2: 160, 3: 200, 4: 202, 5: 193, 6: 191}

# 小学生向けの代表読みへの手調整（ルール適用後に上書きする）。
# 語幹だけの読み（三=み、四=よ 等）や、子どもが通常習う読みと違うもの
# （気=いき→き、百=もも→ひゃく、本=もと→ほん 等）を、完全な形・代表的な読みに直す。
OVERRIDES = {
    "一": "ひとつ", "二": "ふたつ", "三": "みっつ", "四": "よっつ", "五": "いつつ",
    "六": "むっつ", "七": "ななつ", "八": "やっつ", "九": "ここのつ",
    "百": "ひゃく", "千": "せん", "万": "まん",
    "気": "き", "天": "てん", "本": "ほん", "絵": "え", "食": "たべる", "明": "あかるい",
    "相": "そう", "部": "ぶ", "路": "みち",
    "静": "しずか", "達": "たつ",
    "粉": "こな", "可": "か",
}


def fetch_json(url, retries=4):
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "kanjimaster-build/1.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"fetch failed: {url}: {last}")


def fetch_grade_lists():
    """Wikipedia の現行・学年別漢字配当表から学年ごとの漢字リストを取得する。"""
    d = fetch_json(WIKI_API)
    wt = d["parse"]["wikitext"]["*"]
    grades = {}
    # セクション見出し "== 第N学年（X字） ==" ごとに、その節内の [[wikt:字|字]] を集める
    heads = list(re.finditer(r"== 第([1-6])学年（\d+字） ==", wt))
    for i, m in enumerate(heads):
        g = int(m.group(1))
        start = m.end()
        end = heads[i + 1].start() if i + 1 < len(heads) else len(wt)
        # 次の "==" 見出し（改定前との比較など）で切る
        nxt = wt.find("\n== ", start)
        if nxt != -1:
            end = min(end, nxt)
        section = wt[start:end]
        kanjis = re.findall(r"\[\[wikt:(.)\|", section)
        grades[g] = kanjis
    return grades


def kata_to_hira(s):
    out = []
    for ch in s:
        o = ord(ch)
        if 0x30A1 <= o <= 0x30F6:
            out.append(chr(o - 0x60))
        else:
            out.append(ch)
    return "".join(out)


def representative(kun, on):
    # カタカナを含む訓読み項目は外来語の当て字読み（例: 志=シリング, 粉=デシメートル）なので除外
    kun_clean = [k for k in kun if not re.search(r"[ァ-ヶ]", k)]
    if kun_clean:
        return kun_clean[0].replace(".", "").replace("-", "")
    if on:
        return kata_to_hira(on[0])
    return None


def main():
    cache = {"grades": {}, "readings": {}}
    if os.path.exists(CACHE_PATH):
        with open(CACHE_PATH, encoding="utf-8") as f:
            cache = json.load(f)
        print(f"cache loaded: grades={ {g: len(v) for g, v in cache['grades'].items()} }, readings={len(cache['readings'])}")

    # 1) 学年別リスト（現行配当表）
    cached_ok = all(str(g) in cache["grades"] and len(cache["grades"][str(g)]) == EXPECTED[g]
                    for g in range(1, 7))
    if not cached_ok:
        grades = fetch_grade_lists()
        for g in range(1, 7):
            cache["grades"][str(g)] = grades[g]
            print(f"grade {g}: fetched {len(grades[g])}")
        with open(CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False)
    for g in range(1, 7):
        assert len(cache["grades"][str(g)]) == EXPECTED[g], \
            f"grade {g} count mismatch: {len(cache['grades'][str(g)])} != {EXPECTED[g]}"

    all_kanji = []
    for g in range(1, 7):
        all_kanji.extend(cache["grades"][str(g)])
    assert len(all_kanji) == 1026, f"total {len(all_kanji)} != 1026"
    assert len(set(all_kanji)) == 1026, "duplicate kanji across grades!"
    print("total kanji: 1026 OK (80/160/200/202/193/191)")

    # 2) 各漢字の読み（キャッシュに無いものだけ、同時8で取得）
    missing = [k for k in all_kanji if k not in cache["readings"]]
    print(f"readings to fetch: {len(missing)}")
    if missing:
        def job(k):
            url = f"{BASE}/{urllib.parse.quote(k)}"
            d = fetch_json(url)
            return k, {"kun": d.get("kun_readings") or [], "on": d.get("on_readings") or []}

        done = 0
        with ThreadPoolExecutor(max_workers=8) as ex:
            futs = {ex.submit(job, k): k for k in missing}
            for fut in as_completed(futs):
                k, v = fut.result()
                cache["readings"][k] = v
                done += 1
                if done % 100 == 0:
                    print(f"  fetched {done}/{len(missing)}")
                    with open(CACHE_PATH, "w", encoding="utf-8") as f:
                        json.dump(cache, f, ensure_ascii=False)
        with open(CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False)
        print("cache saved")

    # 3) 代表読みを決めてスニペット生成
    kanji_data = {}
    no_reading = []
    for g in range(1, 7):
        pairs = []
        for k in cache["grades"][str(g)]:
            r = cache["readings"].get(k, {"kun": [], "on": []})
            rep = representative(r["kun"], r["on"])
            if k in OVERRIDES:
                rep = OVERRIDES[k]
            if rep is None:
                no_reading.append(k)
                rep = ""
            pairs.append([k, rep])
        kanji_data[g] = pairs
    if no_reading:
        print("WARNING: no reading found for:", no_reading, file=sys.stderr)

    lines = []
    lines.append("// 学年別配当漢字 全1026字（漢字 → 代表読み）")
    lines.append("// 学年リスト: 現行 学年別漢字配当表 (Wikipedia) / 読み: kanjiapi.dev (build_data.py で生成)")
    lines.append("const KANJI = {")
    for g in range(1, 7):
        body = ",".join(json.dumps(p, ensure_ascii=False) for p in kanji_data[g])
        lines.append(f"  {g}: [{body}],")
    lines.append("};")
    with open(SNIPPET_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"snippet written: {SNIPPET_PATH}")

    for g in range(1, 7):
        print(f"grade {g}: {len(kanji_data[g])} entries")


if __name__ == "__main__":
    main()
