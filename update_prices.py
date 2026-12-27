#!/usr/bin/env python3
"""Fetch real lowest prices from aiprice.club homepage JSON-LD, write prices.json.
Fail-safe: on any error / too few parsed, keep existing prices.json untouched, exit 1.
No secrets, no fabricated data."""
import urllib.request, urllib.error, re, json, sys, os, time
from datetime import datetime, timezone, timedelta

SRC = "https://aiprice.club/"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prices.json")
# our plan slug (from index.html links) -> aiprice slug
SLUGS = ["muse","gpt-plus","gpt-go","gpt-pro-100","gpt-pro-200","gpt-team",
"claude-pro","claude-free","claude-max-5x","claude-max-20x","gemini-plus",
"gemini-pro","gemini-ultra-5x","gemini-ultra-20x","grok-plus","grok-premium",
"grok-super","cursor"]

def fetch():
    # 2026-12-27 local test got HTTP 429 with bare "Mozilla/5.0" UA.
    # Use a full browser UA and retry transient 429/5xx a few times with
    # backoff (honouring Retry-After when present) before giving up.
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                      "AppleWebKit/537.36 (KHTML, like Gecko) "
                      "Chrome/131.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(SRC, headers=headers)
            return urllib.request.urlopen(req, timeout=25).read().decode("utf-8", "ignore")
        except urllib.error.HTTPError as e:
            last = e
            if e.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise
            wait = 20 * (attempt + 1)
            try:
                wait = max(wait, int(e.headers.get("Retry-After", 0)))
            except Exception:
                pass
            print(f"HTTP {e.code}, retry in {wait}s ({attempt + 1}/3)")
            time.sleep(min(wait, 120))
        except Exception as e:
            last = e
            if attempt == 2:
                raise
            time.sleep(10 * (attempt + 1))
    raise last

def parse(html):
    prices = {}
    # JSON-LD ItemList: "url":"https://aiprice.club/market/category/<slug>","name":"<Name> ¥<price> 有货"
    for slug, price in re.findall(r'/market/category/([a-z0-9-]+)","name":"[^"]*?¥([\d.]+)', html):
        prices.setdefault(slug, float(price))
    # table rows fallback (muse/cursor not in ItemList): /category/<slug>"> Name N家店铺 ... ¥price 有货
    for m in re.finditer(r'/market/category/([a-z0-9-]+)">', html):
        seg = re.sub(r'<[^>]+>', ' ', html[m.start():m.start()+900])
        mm = re.search(r'家店铺.*?¥([\d.]+)\s+有货', seg, re.S)
        if mm: prices.setdefault(m.group(1), float(mm.group(1)))
    return prices

def main():
    try:
        prices = parse(fetch())
    except Exception as e:
        print(f"FETCH FAILED, keep old prices: {e}"); return 1
    got = {s: prices[s] for s in SLUGS if s in prices}
    print(f"parsed {len(got)}/{len(SLUGS)}: {got}")
    if len(got) < 10:  # sanity: structure changed, don't overwrite
        print("TOO FEW, keep old prices"); return 1
    bj = datetime.now(timezone(timedelta(hours=8)))
    data = {"updated": bj.strftime("%Y-%m-%d %H:%M"), "source": "AI价网 aiprice.club 首页有货最低价",
            "prices": got}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    # append snapshot to history.json for changelog page (dedup same timestamp)
    hist_path = os.path.join(os.path.dirname(OUT), "history.json")
    try:
        hist = json.load(open(hist_path, encoding="utf-8"))
    except Exception:
        hist = {"source": data["source"], "snapshots": []}
    if not hist["snapshots"] or hist["snapshots"][-1].get("updated") != data["updated"]:
        hist["snapshots"].append(data)
        hist["snapshots"] = hist["snapshots"][-400:]
        with open(hist_path, "w", encoding="utf-8") as f:
            json.dump(hist, f, ensure_ascii=False, indent=1)
    print("wrote", OUT)
    return 0

if __name__ == "__main__":
    sys.exit(main())
