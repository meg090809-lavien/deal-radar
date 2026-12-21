"""Search the web for current chain-store deals in Taiwan and write deals.json.

Runs on a schedule in GitHub Actions. Needs ANTHROPIC_API_KEY in the environment.
Each run asks Claude (with the web search tool) about a few stores at a time,
keeps the previous data for any group that fails, and drops expired deals.
"""

import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import anthropic

ROOT = Path(__file__).resolve().parent.parent
STORES_FILE = ROOT / "stores.json"
DEALS_FILE = ROOT / "deals.json"
TZ = ZoneInfo("Asia/Taipei")
MODEL = os.environ.get("DEALS_MODEL") or "claude-opus-5-5"
GROUP_SIZE = 5
MAX_SEARCHES_PER_GROUP = 6
MAX_DEALS_PER_STORE = 8


def today() -> str:
    return datetime.now(TZ).strftime("%Y-%m-%d")


def build_prompt(names: list[str], date: str) -> str:
    joined = "、".join(names)
    return f"""今天是 {date}（台灣時間）。請用網路搜尋，整理台灣以下連鎖店「目前進行中或 14 天內即將開始」的優惠活動（買一送一、折價券、APP 優惠、會員日、檔期 DM 特價、聯名、限時特價等）：{joined}。
優先參考店家官網、官方 APP／社群公告，以及近兩週的新聞或優惠懶人包。
規則：
- 只收錄結束日期在 {date} 當天或之後的活動；找不到日期但確定仍進行中的可收錄，日期欄留空字串。不要收錄去年或已結束的活動。
- 每家店最多 6 則，挑最實用的；查不到就給空陣列，不要編造。
- 日期用 YYYY-MM-DD。regions 用陣列：全台適用寫 ["全台"]，地區限定則寫縣市名（如 "臺中市"）。
- url 必須是你實際看到的 https 網址。
最後只輸出一個 JSON 物件，不要其他文字，格式：
{{"stores":{{"店名":[{{"title":"短標題，例：大薯買一送一","detail":"一兩句重點，含價格、條件","start":"2026-12-15","end":"2026-12-21","regions":["全台"],"channel":"APP／門市／外送 等","url":"https://..."}}]}}}}
店名請完全使用：{joined}。"""


def ask_claude(client: anthropic.Anthropic, prompt: str) -> str:
    """Run one request with web search, resuming paused turns, and return the final text."""
    messages = [{"role": "user", "content": prompt}]
    for _ in range(5):
        response = client.beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": "low"},
            tools=[{
                "type": "web_search_20260318",
                "name": "web_search",
                "max_uses": MAX_SEARCHES_PER_GROUP,
                "user_location": {"type": "approximate", "country": "TW", "timezone": "Asia/Taipei"},
            }],
            messages=messages,
        )
        if response.stop_reason == "pause_turn":
            messages.append({"role": "assistant", "content": response.content})
            continue
        if response.stop_reason == "refusal":
            raise RuntimeError("Claude declined this request")
        return "".join(b.text for b in response.content if b.type == "text")
    raise RuntimeError("search did not finish after several resumes")


def parse_json(text: str) -> dict:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    else:
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end < start:
            raise ValueError("no JSON object in reply")
        text = text[start:end + 1]
    value = json.loads(text)
    if not isinstance(value, dict):
        raise ValueError("reply is not a JSON object")
    return value


def clean_deal(raw: dict) -> dict | None:
    if not isinstance(raw, dict) or not raw.get("title"):
        return None
    regions = raw.get("regions")
    if not isinstance(regions, list) or not regions:
        regions = ["全台"]
    url = str(raw.get("url") or "")
    return {
        "title": str(raw["title"])[:80],
        "detail": str(raw.get("detail") or "")[:240],
        "start": str(raw.get("start") or "")[:10],
        "end": str(raw.get("end") or "")[:10],
        "regions": [str(r)[:10] for r in regions][:10],
        "channel": str(raw.get("channel") or "")[:30],
        "url": url[:500] if url.startswith("https://") else "",
    }


def not_expired(deal: dict, date: str) -> bool:
    end = deal.get("end") or ""
    return not re.fullmatch(r"\d{4}-\d{2}-\d{2}", end) or end >= date


def main() -> int:
    types = json.loads(STORES_FILE.read_text(encoding="utf-8"))
    old = {}
    if DEALS_FILE.exists():
        old = json.loads(DEALS_FILE.read_text(encoding="utf-8")).get("stores", {})

    client = anthropic.Anthropic()
    date = today()
    now = datetime.now(TZ).isoformat(timespec="seconds")
    result = {sid: v for sid, v in old.items()}
    failures = 0

    groups = []
    for t in types:
        stores = t["stores"]
        for i in range(0, len(stores), GROUP_SIZE):
            groups.append(stores[i:i + GROUP_SIZE])

    for n, group in enumerate(groups, 1):
        names = [s["name"] for s in group]
        print(f"[{n}/{len(groups)}] {'、'.join(names)}", flush=True)
        try:
            reply = parse_json(ask_claude(client, build_prompt(names, date)))
            found = reply.get("stores") if isinstance(reply.get("stores"), dict) else {}
        except (anthropic.APIError, ValueError, RuntimeError) as e:
            failures += 1
            print(f"  failed, keeping previous data: {e}", flush=True)
            continue
        for s in group:
            deals = found.get(s["name"])
            if not isinstance(deals, list):
                key = next((k for k in found if s["name"] in k or k in s["name"]), None)
                deals = found.get(key) if key else []
            cleaned = [d for d in (clean_deal(x) for x in (deals or [])[:MAX_DEALS_PER_STORE]) if d]
            result[s["id"]] = {"updatedAt": now, "deals": cleaned}
            print(f"  {s['name']}: {len(cleaned)} deals", flush=True)

    # drop expired deals everywhere, including stores kept from earlier runs
    for v in result.values():
        v["deals"] = [d for d in v.get("deals", []) if not_expired(d, date)]

    DEALS_FILE.write_text(
        json.dumps({"updatedAt": now, "stores": result}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    print(f"done: {len(groups) - failures}/{len(groups)} groups updated")
    return 1 if failures == len(groups) else 0


if __name__ == "__main__":
    sys.exit(main())
