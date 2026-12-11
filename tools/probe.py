import re, requests
from bs4 import BeautifulSoup
s = requests.Session(); s.headers["User-Agent"] = "Mozilla/5.0"
r = s.get("http://www.38.co.kr/html/fund/index.htm?o=k", timeout=25); r.encoding = "euc-kr"
soup = BeautifulSoup(r.text, "lxml")
t = next(t for t in soup.find_all("table") if "청약" in t.get_text() and t.find("a", href=re.compile(r"o=v&no=")))
rows = t.find_all("tr")
for tr in rows[:6]:
    print("R", " | ".join(" ".join(c.get_text().split()) for c in tr.find_all(["th", "td"]))[:300], [a.get("href") for a in tr.find_all("a")][:2])
a = t.find("a", href=re.compile(r"o=v&no="))
u = "http://www.38.co.kr" + a["href"] if a["href"].startswith("/") else "http://www.38.co.kr/html/fund/" + a["href"]
r = s.get(u, timeout=25); r.encoding = "euc-kr"
print("== DETAIL", u)
for tr in BeautifulSoup(r.text, "lxml").find_all("tr"):
    line = " | ".join(" ".join(c.get_text().split()) for c in tr.find_all(["th", "td"]) if c.get_text().strip())
    if line and len(line) < 240 and re.search(r"경쟁률|매출|영업이익|순이익|시가총액|확정|희망|확약|업종", line):
        print("  ", line)
