import sys, re
sys.path.insert(0, "scripts")
from common import session
from bs4 import BeautifulSoup
from urllib.parse import quote
s = session(referer="https://search.naver.com/")
for q in ["데스틴파워 상장", "피지티 공모"]:
    r = s.get("https://search.naver.com/search.naver?where=news&sort=1&query=" + quote(q), timeout=20)
    print("=====", q, r.status_code, len(r.text))
    soup = BeautifulSoup(r.text, "lxml")
    for a in soup.select("a[href*='n.news.naver.com'], a.news_tit")[:4]:
        print("  A", a.get("href")[:90], "|", a.get_text(" ", strip=True)[:80])
    txt = soup.get_text(" ", strip=True)
    i = txt.find(q.split()[0]); print("  T", txt[i:i+600])
