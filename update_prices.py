#!/usr/bin/env python3
"""Fetch real lowest prices from aiprice.club homepage JSON-LD, write prices.json.
Fail-safe: on any error / too few parsed, keep existing prices.json untouched, exit 1.
No secrets, no fabricated data."""
import urllib.request, urllib.error, re, json, sys, os, time
from datetime import datetime, timezone, timedelta

SRC = "https://aiprice.club/"
# 2026-12-29 voidWu发现：Singularity用美元标价($22.77≈¥151,USDT付款)，
# 上游AI价网/PriceAI把它当人民币¥22.77收录，污染gpt-plus最低价/质保价。
# 首页聚合价看不到店铺，必须用类目页逐店核对并剔除美元标价店铺。
USD_SHOPS = ("singularityaistore.com",)
PLUS_PAGE = "https://priceai.club/subscriptions/gpt-plus"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prices.json")
# our plan slug (from index.html links) -> aiprice slug
SLUGS = ["muse","gpt-plus","gpt-go","gpt-pro-100","gpt-pro-200","gpt-team",
"claude-pro","claude-free","claude-max-5x","claude-max-20x","gemini-plus",
"gemini-pro","gemini-ultra-5x","gemini-ultra-20x","grok-plus","grok-premium",
"grok-super","cursor"]

def fetch(url=SRC):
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
            req = urllib.request.Request(url, headers=headers)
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


def plus_lowest_rmb():
    """逐店核对GPT Plus人民币最低价，剔除美元标价店铺。失败返回None。"""
    try:
        html = fetch(PLUS_PAGE)
    except Exception as e:
        print(f"plus category check failed: {e}"); return None
    prices = []
    for m in re.finditer(r'href="([^"]+)"[^>]*>\s*前往购买', html):
        if 'cx-buy-ghost' in html[max(0, m.start()-250):m.start()]:
            continue
        ctx = re.sub(r'<[^>]+>', ' ', html[max(0, m.start()-1500):m.start()])
        if any(s in ctx for s in USD_SHOPS):
            continue
        found = re.findall(r'¥([\d.]+)', ctx)
        if found:
            prices.append(float(found[-1]))
    return min(prices) if prices else None

def main():
    try:
        prices = parse(fetch())
    except Exception as e:
        print(f"FETCH FAILED, keep old prices: {e}"); return 1
    got = {s: prices[s] for s in SLUGS if s in prices}
    plus = plus_lowest_rmb()
    if plus:
        if got.get("gpt-plus") != plus:
            print(f"gpt-plus homepage {got.get('gpt-plus')} -> RMB checked {plus} (USD shops excluded)")
        got["gpt-plus"] = plus
    elif got.get("gpt-plus") == 22.77:
        # 已知美元污染值且无法逐店核对时，宁可不更新这一项也不发布假价
        print("gpt-plus=22.77 is known USD contamination, dropping it this run")
        got.pop("gpt-plus", None)
    print(f"parsed {len(got)}/{len(SLUGS)}: {got}")
    if len(got) < 10:  # sanity: structure changed, don't overwrite
        print("TOO FEW, keep old prices"); return 1
    bj = datetime.now(timezone(timedelta(hours=8)))
    data = {"updated": bj.strftime("%Y-%m-%d %H:%M"),
            "source": "AI价网 aiprice.club 首页有货最低价（gpt-plus逐店核对，剔除美元标价店铺）",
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
