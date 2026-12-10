import sys, json
sys.path.insert(0, "scripts")
from common import session
s = session(referer="https://m.stock.naver.com/")
for c in ["mainnews", "flashnews", "ranknews", "market", "stock", "domestic", "world", "economy", "industry", "bond", "realestate", "ipo"]:
    u = f"https://m.stock.naver.com/front-api/news/category?category={c}&page=1&pageSize=5"
    try:
        r = s.get(u, timeout=20)
        j = r.json()
        res = j.get("result") or []
        print("=====", c, r.status_code, j.get("isSuccess"), len(res) if isinstance(res, list) else type(res))
        if res and isinstance(res, list):
            print(json.dumps(res[0], ensure_ascii=False)[:900])
    except Exception as e:
        print("=====", c, "ERR", str(e)[:100])
r = s.get("https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=ko&gl=KR&ceid=KR:ko", timeout=20)
i = r.text.find("<item>")
print("===== GBIZ item", r.text[i:i + 1800])
