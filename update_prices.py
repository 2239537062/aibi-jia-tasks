#!/usr/bin/env python3
"""Fetch real lowest prices from aiprice.club homepage JSON-LD, write prices.json.
Fail-safe: on any error / too few parsed, keep existing prices.json untouched, exit 1.
No secrets, no fabricated data."""
import urllib.request, re, json, sys, os
from datetime import datetime, timezone, timedelta

SRC = "https://aiprice.club/"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prices.json")
# our plan slug (from index.html links) -> aiprice slug
SLUGS = ["muse","gpt-plus","gpt-go","gpt-pro-100","gpt-pro-200","gpt-team",
"claude-pro","claude-free","claude-max-5x","claude-max-20x","gemini-plus",
"gemini-pro","gemini-ultra-5x","gemini-ultra-20x","grok-plus","grok-premium",
"grok-super","cursor"]

def fetch():
    req = urllib.request.Request(SRC, headers={"User-Agent":"Mozilla/5.0","Accept":"text/html"})
    return urllib.request.urlopen(req, timeout=25).read().decode("utf-8","ignore")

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
    print("wrote", OUT)
    return 0

if __name__ == "__main__":
    sys.exit(main())
