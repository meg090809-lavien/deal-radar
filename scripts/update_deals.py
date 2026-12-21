"""Collect recent chain-store deal news in Taiwan and write deals.json.

Free: uses only Python's standard library and Google News RSS search, no API key.
Runs on a schedule in GitHub Actions. For each store it searches recent news
mentioning the store plus a deal word, keeps headlines that name the store and
look like a promotion, and drops anything older than KEEP_DAYS.
"""

import json
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
STORES_FILE = ROOT / "stores.json"
DEALS_FILE = ROOT / "deals.json"
TZ = ZoneInfo("Asia/Taipei")
KEEP_DAYS = 14
MAX_PER_STORE = 10

DEAL_WORDS = re.compile(
    r"優惠|買一送一|買1送1|買\d+送\d+|第二杯|第2杯|半價|折|特價|下殺|免費|送|限定|限時|"
    r"開賣|新品|會員日|會員|DM|檔期|促銷|好康|快閃|聯名|福袋|點數|抽獎|\d+元|現省|加價購"
)
NOT_DEALS = re.compile(r"股價|營收|財報|股東|上市|上櫃|掛牌|承銷|競拍|申購|裁員|罷工|食安|下架|召回|車禍|搶案|火警|命案|判決|起訴|罰款|開罰")
# news about stores outside Taiwan (Hong Kong, Japan, US ...)
NOT_TAIWAN = re.compile(
    r"香港|港版|港幣|港元|港鐵|低至|澳門|日圓|韓元|美分|美元|新幣|馬幣|人民幣|分店兌換|咕臣|咕𠱸|屯門|旺角|銅鑼灣|尖沙咀|九龍|新界|"
    r"(日本|韓國|美國|中國|大陸|新加坡|馬來西亞|泰國|菲律賓|越南|澳洲|東京|大阪|首爾)(的|版|限定)?"
    r"(7-11|7-ELEVEN|全家|麥當勞|肯德基|摩斯|星巴克|好市多|Costco|超商|門市|分店|店)|菲律賓|海外"
)
FOREIGN_SOURCES = re.compile(
    r"香港|HK|AM730|U ?Food|UHK|港生活|dotdotnews|myTV|明報|星島|文匯|大公|東方日報|on\.cc|晴報|TOPick|新monday|"
    r"世界新聞網|聯合早報|8world|澳門|ulifestyle|Yahoo.*香港",
    re.I,
)
FOREIGN_DOMAINS = re.compile(r"\.(hk|mo|cn|sg|my|jp|kr)(/|$)|hk01\.com|am730|ulifestyle|dotdotnews|mytvsuper|worldjournal|stheadline|mingpao|hket|hkbt|wenweipo|takungpao|on\.cc|zaobao", re.I)
SIMILAR = 0.45


def bigrams(text: str) -> set[str]:
    t = re.sub(r"[\W_]+", "", text.lower())
    return {t[i:i + 2] for i in range(len(t) - 1)}


def similar(a: set[str], b: set[str]) -> bool:
    return len(a & b) / max(1, min(len(a), len(b))) >= SIMILAR
CITIES = ["基隆市", "臺北市", "新北市", "桃園市", "新竹市", "新竹縣", "苗栗縣", "臺中市", "彰化縣", "南投縣",
          "雲林縣", "嘉義市", "嘉義縣", "臺南市", "高雄市", "屏東縣", "宜蘭縣", "花蓮縣", "臺東縣", "澎湖縣",
          "金門縣", "連江縣"]
# short forms that appear in headlines, e.g. 北市, 台中
CITY_HINTS = {c: [c, c.replace("臺", "台"), c[:-1].replace("臺", "台"), c[:-1]] for c in CITIES}
CITY_HINTS["臺北市"] += ["北市"]
CITY_HINTS["新北市"] = ["新北"]
CITY_HINTS["新竹市"] = ["新竹市"]
CITY_HINTS["新竹縣"] = ["新竹縣", "竹北"]
CITY_HINTS["嘉義市"] = ["嘉義市"]
CITY_HINTS["嘉義縣"] = ["嘉義縣"]


def rss_url(query: str) -> str:
    q = urllib.parse.quote(f"{query} when:{KEEP_DAYS}d")
    return f"https://news.google.com/rss/search?q={q}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (deal-radar RSS reader)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def parse_items(xml_bytes: bytes) -> list[dict]:
    root = ET.fromstring(xml_bytes)
    items = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        source_el = it.find("source")
        source = (source_el.text or "").strip() if source_el is not None else ""
        source_url = source_el.get("url", "") if source_el is not None else ""
        pub = it.findtext("pubDate") or ""
        try:
            when = parsedate_to_datetime(pub).astimezone(TZ)
        except (TypeError, ValueError):
            continue
        # Google News titles end with " - 媒體名稱"
        if source and title.endswith(" - " + source):
            title = title[: -len(source) - 3].strip()
        # drop section labels some sites append, e.g. "標題 | 生活消費 | 生活"
        while (m := re.search(r"\s*[|｜]\s*[^|｜]{1,12}$", title)) and m.start() > 10:
            title = title[: m.start()].strip()
        if FOREIGN_SOURCES.search(source) or FOREIGN_DOMAINS.search(source_url):
            continue
        items.append({"title": title, "url": link, "source": source, "when": when})
    return items


def regions_of(title: str) -> list[str]:
    found = [c for c, hints in CITY_HINTS.items() if any(h in title for h in hints)]
    return found or ["全台"]


def to_deal(item: dict) -> dict:
    return {
        "title": item["title"][:120],
        "detail": "",
        "start": "",
        "end": "",
        "published": item["when"].strftime("%Y-%m-%d"),
        "regions": regions_of(item["title"]),
        "channel": item["source"][:30] or "新聞",
        "url": item["url"] if item["url"].startswith("https://") else "",
    }


def deals_for(store: dict, cutoff: datetime) -> list[dict]:
    keywords = store.get("keywords") or [store["name"]]
    query = "(" + " OR ".join(f'"{k}"' for k in keywords) + ") (優惠 OR 買一送一 OR 特價 OR 折扣 OR 限定)"
    items = parse_items(fetch(rss_url(query)))
    seen, out = [], []
    for it in sorted(items, key=lambda x: x["when"], reverse=True):
        t = it["title"]
        if it["when"] < cutoff or not any(k.lower() in t.lower() for k in keywords):
            continue
        if not DEAL_WORDS.search(t) or NOT_DEALS.search(t) or NOT_TAIWAN.search(t):
            continue
        grams = bigrams(t)
        if any(similar(grams, g) for g in seen):  # same story from another outlet
            continue
        seen.append(grams)
        out.append(to_deal(it))
        if len(out) >= MAX_PER_STORE:
            break
    return out


def main() -> int:
    types = json.loads(STORES_FILE.read_text(encoding="utf-8"))
    old = {}
    if DEALS_FILE.exists():
        old = json.loads(DEALS_FILE.read_text(encoding="utf-8")).get("stores", {})
    now = datetime.now(TZ)
    cutoff = now - timedelta(days=KEEP_DAYS)
    stamp = now.isoformat(timespec="seconds")
    result = dict(old)
    failures = total = 0

    for t in types:
        for s in t["stores"]:
            total += 1
            try:
                deals = deals_for(s, cutoff)
            except Exception as e:  # network or feed problem: keep what we had
                failures += 1
                print(f"{s['name']}: failed, keeping previous data ({e})", flush=True)
                continue
            result[s["id"]] = {"updatedAt": stamp, "deals": deals}
            print(f"{s['name']}: {len(deals)}", flush=True)
            time.sleep(1.5)  # be gentle with the feed

    # drop old items everywhere, including stores kept from earlier runs
    keep_from = cutoff.strftime("%Y-%m-%d")
    for v in result.values():
        v["deals"] = [d for d in v.get("deals", [])
                      if (d.get("published") or d.get("end") or "9999") >= keep_from]

    DEALS_FILE.write_text(json.dumps({"updatedAt": stamp, "stores": result}, ensure_ascii=False, indent=1),
                          encoding="utf-8")
    print(f"done: {total - failures}/{total} stores updated")
    return 1 if failures == total else 0


if __name__ == "__main__":
    sys.exit(main())
