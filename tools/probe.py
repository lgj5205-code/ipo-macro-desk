import sys
sys.path.insert(0, "scripts")
from common import session
from bs4 import BeautifulSoup
s = session(referer="https://finance.naver.com/")
for u in ["https://finance.naver.com/news/mainnews.naver",
          "https://finance.naver.com/news/news_list.naver?mode=LSS2D&section_id=101&section_id2=258",
          "https://m.stock.naver.com/front-api/news/category?category=mainnews&page=1&pageSize=20",
          "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=ko&gl=KR&ceid=KR:ko",
          "https://news.google.com/rss?hl=ko&gl=KR&ceid=KR:ko"]:
    try:
        r = s.get(u, timeout=25)
        print("=====", u, r.status_code, r.headers.get("content-type"), len(r.content))
        if "naver.com/news" in u:
            r.encoding = "euc-kr"
            soup = BeautifulSoup(r.text, "lxml")
            for a in soup.select("a[href*='news_read'], a[href*='article']")[:12]:
                p = a.find_parent(["dd", "dt", "li"])
                print("  A", a.get("href", "")[:110], "|", " ".join(a.get_text().split())[:70], "|", " ".join((p.get_text(" ") if p else "").split())[:160])
        else:
            print(r.text[:1200])
    except Exception as e:
        print("=====", u, "ERR", e)
