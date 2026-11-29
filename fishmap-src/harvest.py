#!/usr/bin/env python3
"""Weekly collector for the 八重山魚マップ.

Reads sources.json, fetches each feed / list page, keeps items newer than the last run that mention
a fish name (and, for general sources, a 八重山 place name), and writes them to inbox/<date>.json.
It stores only the link, date, title (people's names removed), matched fish and places, so the
inbox can sit in a public repository. Claude reviews the inbox in the weekly update, opens the
links, and adds the good ones to build_data.py.

Standard library only:  python3 harvest.py [--days 14]
"""
import json, os, re, sys, time, datetime as dt, urllib.request, urllib.parse, html, xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

HERE = os.path.dirname(os.path.abspath(__file__))
UA = "Mozilla/5.0 (compatible; yaeyama-fishmap-harvester/1.0; personal research, weekly)"

PLACES = ["石垣", "八重山", "西表", "竹富", "小浜", "黒島", "鳩間", "波照間", "与那国", "新城島", "パナリ", "嘉弥真",
          "サザンゲート", "南ぬ浜", "八島", "新川", "登野城", "美崎", "浜崎", "新栄", "真栄里", "大浜", "宮良", "白保", "轟川",
          "伊野田", "伊原間", "明石", "平久保", "平野", "久宇良", "野底", "伊土名", "米原", "吉原", "川平", "底地", "崎枝",
          "屋良部", "御神崎", "大崎", "名蔵", "観音崎", "観音堂", "富崎", "フサキ", "玉取", "大野", "桃里", "星野", "安良",
          "上原", "船浦", "浦内", "白浜", "祖納", "大原", "仲間川", "南風見", "船浮", "ヨナラ", "石西礁湖", "マンタスクランブル"]
EXTRA_FISH = ["ハマフエフキ", "タマン", "ロウニンアジ", "GT", "ガーラ", "カスミアジ", "ギンガメアジ", "オニヒラアジ", "ナンヨウカイワリ",
              "スジアラ", "アカジン", "ヤイトハタ", "アーラミーバイ", "タマカイ", "チャイロマルハタ", "シロブチハタ", "ナミハタ", "カンモンハタ",
              "コクハンアラ", "バラハタ", "ユカタハタ", "アザハタ", "イソマグロ", "キハダ", "カツオ", "スマ", "サワラ", "オキザヨリ", "ダツ",
              "オニカマス", "バラクーダ", "ホソカマス", "コトヒキ", "ボラ", "ミナミクロダイ", "チンシラー", "オキナワキチヌ", "ゴマフエダイ",
              "マングローブジャック", "ヨコシマクロダイ", "イソフエフキ", "ムネアカクチビ", "シロクラベラ", "マクブ", "メガネモチノウオ",
              "ナポレオン", "イシガキダイ", "アオチビキ", "オーマチ", "ヒメダイ", "バラフエダイ", "アカナー", "ヒメフエダイ", "ミミジャー",
              "ナミフエダイ", "イナクー", "ヨスジフエダイ", "タカサゴ", "グルクン", "グルクマ", "アイゴ", "シモフリアイゴ", "ゴマアイゴ",
              "テングハギ", "ヒレナガカンパチ", "カンパチ", "シイラ", "バショウカジキ", "カジキ", "タチウオ", "アオリイカ", "シロイカ",
              "コブシメ", "クブシミ", "タコ", "マンタ", "ナンヨウマンタ", "トビエイ", "マダラトビエイ", "ジンベエザメ", "ネムリブカ",
              "ツマグロ", "ハンマーヘッド", "ウミガメ", "アオウミガメ", "タイマイ", "カクレクマノミ", "クマノミ", "ハマクマノミ",
              "チンアナゴ", "ヤシャハゼ", "ヒレナガネジリンボウ", "ハナヒゲウツボ", "カエルアンコウ", "ハナゴンベ", "スミレナガハナダイ",
              "デバスズメダイ", "キンメモドキ", "アカククリ", "ツバメウオ", "カライワシ", "ターポン", "ミナミイスズミ", "イスズミ",
              "ブダイ", "イラブチャー", "ナンヨウブダイ", "カワハギ", "モンガラカワハギ", "ゴマモンガラ", "ムラサメモンガラ", "ハリセンボン",
              "アカメ", "ミナミトビハゼ", "ミナミメダカ", "テッポウエビ", "ノコギリガザミ", "ガザミ", "イセエビ", "ゴシキエビ", "シャコガイ",
              "セミエビ", "エソ", "ミノカサゴ", "オニダルマオコゼ", "ハナミノカサゴ", "サヨリ", "トビウオ", "キス", "ホシミゾイサキ",
              "ミナミハタンポ", "アカマツカサ", "ウメイロモドキ", "ユメウメイロ", "ヒメアイゴ", "マダラハタ", "アオヤガラ", "ヒメツバメウオ"]
NAME_RE = re.compile(r"[一-龥ぁ-んァ-ヶA-Za-zＡ-Ｚａ-ｚ]{1,10}(様|さま|さん|くん|君|ちゃん|氏)")


def fish_names():
    names = set(EXTRA_FISH)
    try:
        d = json.load(open(os.path.join(HERE, "catches.json"), encoding="utf-8"))
    except Exception:
        try:
            d = json.load(open(os.path.join(HERE, "..", "data", "fish.json"), encoding="utf-8"))
        except Exception:
            d = {"records": []}
    for r in d["records"]:
        names.add(r["species"])
    names.discard("")
    # longest first so ヒレナガネジリンボウ wins over ネジリンボウ
    return sorted((n for n in names if len(n) >= 2 and not n.endswith("の仲間")), key=len, reverse=True)


def get(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ja,en;q=0.5"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
        cs = r.headers.get_content_charset() or "utf-8"
    for enc in (cs, "utf-8", "euc-jp", "shift_jis"):
        try:
            return raw.decode(enc)
        except Exception:
            pass
    return raw.decode("utf-8", "replace")


def strip(s):
    s = re.sub(r"<script.*?</script>|<style.*?</style>", " ", s or "", flags=re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def parse_date(s):
    if not s:
        return None
    s = s.strip()
    for f in (lambda x: parsedate_to_datetime(x), lambda x: dt.datetime.fromisoformat(x.replace("Z", "+00:00"))):
        try:
            d = f(s)
            return d.date().isoformat()
        except Exception:
            pass
    m = re.search(r"(20\d\d)[-/.年](\d{1,2})[-/.月](\d{1,2})", s)
    return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}" if m else None


def feed_items(xml_text):
    xml_text = re.sub(r"^[^<]+", "", xml_text)
    root = ET.fromstring(xml_text.encode("utf-8"))
    out = []
    for el in root.iter():
        tag = el.tag.split("}")[-1]
        if tag not in ("item", "entry"):
            continue
        f = {}
        for c in el:
            t = c.tag.split("}")[-1]
            if t == "link":
                f["link"] = c.get("href") or (c.text or "").strip()
            elif t in ("title", "description", "summary", "encoded", "content", "pubDate", "date", "published", "updated"):
                f.setdefault(t, c.text or "")
        out.append({"url": f.get("link", ""), "title": strip(f.get("title")),
                    "text": strip(f.get("encoded") or f.get("content") or f.get("description") or f.get("summary")),
                    "date": parse_date(f.get("pubDate") or f.get("date") or f.get("published") or f.get("updated"))})
    return out


def html_links(page, base, pat):
    out, seen = [], set()
    for m in re.finditer(r'<a[^>]+href="([^"#]+)"[^>]*>(.*?)</a>', page, flags=re.S | re.I):
        u = urllib.parse.urljoin(base, html.unescape(m.group(1)))
        if not re.search(pat, u) or u in seen or u.rstrip("/") == base.rstrip("/"):
            continue
        seen.add(u)
        t = strip(m.group(2))
        if len(t) >= 4:
            out.append({"url": u, "title": t, "text": "", "date": None})
    return out


def norm(u):
    return urllib.parse.unquote(u or "").split("#")[0].rstrip("/")


def page_text(url):
    """Body text and date of one article page (for list-page sources that give only titles)."""
    pg = get(url)
    m = re.search(r'(?:article:published_time|datePublished)["\']?\s*(?:content=|:)\s*["\']([^"\']+)', pg)
    body = re.search(r"<article.*?</article>", pg, flags=re.S | re.I)
    return strip(body.group(0) if body else pg)[:6000], parse_date(m.group(1)) if m else parse_date(strip(pg)[:3000])


def main():
    days = 14
    if "--days" in sys.argv:
        days = int(sys.argv[sys.argv.index("--days") + 1])
    cfg = json.load(open(os.path.join(HERE, "sources.json"), encoding="utf-8"))
    state_p = os.path.join(HERE, "inbox", "seen.json")
    os.makedirs(os.path.dirname(state_p), exist_ok=True)
    seen = set(map(norm, json.load(open(state_p)))) if os.path.exists(state_p) else set()
    known = set()
    for p in (os.path.join(HERE, "build_data.py"),):
        if os.path.exists(p):
            src = open(p, encoding="utf-8").read()
            known |= {norm(u) for u in re.findall(r"https?://[^\s|'\"]+", src)}
            known |= {norm("https://aqua-diving.com/" + a + "/") for a in re.findall(r"aq\('([^']+)'\)", src)}
    names = fish_names()
    since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    found, report = [], []
    for s in cfg["sources"]:
        if s.get("enabled") is False:
            continue
        try:
            if s["type"] == "google_news":
                url = "https://news.google.com/rss/search?" + urllib.parse.urlencode({"q": s["q"] + " when:%dd" % days, "hl": "ja", "gl": "JP", "ceid": "JP:ja"})
                items = feed_items(get(url))
            elif s["type"] == "rss":
                items = feed_items(get(s["url"]))
            else:
                items = html_links(get(s["url"]), s["url"], s.get("match", "."))[:20]
                for it in items:
                    if norm(it["url"]) in seen or norm(it["url"]) in known:
                        continue
                    try:
                        it["text"], it["date"] = page_text(it["url"])
                    except Exception:
                        pass
                    time.sleep(1)
            n_ok = 0
            for it in items:
                if not it["url"] or norm(it["url"]) in seen or norm(it["url"]) in known:
                    continue
                if it["date"] and it["date"] < since:
                    continue
                body = it["title"] + " " + it["text"]
                fish = []
                for n in names:
                    if n in body and not any(n in f for f in fish):
                        fish.append(n)
                places = [p for p in PLACES if p in body]
                if not fish or not (places or s.get("yaeyama")):
                    continue
                seen.add(norm(it["url"]))
                n_ok += 1
                found.append({"source": s["name"], "kind": s.get("kind", "catch"), "url": it["url"], "date": it["date"],
                              "title": NAME_RE.sub("〇〇", it["title"])[:120], "fish": fish[:15], "places": places[:8]})
            report.append({"source": s["name"], "items": len(items), "new": n_ok})
        except Exception as e:
            report.append({"source": s["name"], "error": f"{type(e).__name__}: {e}"[:200]})
        time.sleep(1.5)
    today = dt.date.today().isoformat()
    out = {"run": today, "since": since, "report": report, "items": found}
    with open(os.path.join(HERE, "inbox", today + ".json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    with open(state_p, "w") as f:
        json.dump(sorted(seen), f, indent=0)
    for r in report:
        print(r)
    print(len(found), "candidates ->", "inbox/" + today + ".json")


if __name__ == "__main__":
    main()
