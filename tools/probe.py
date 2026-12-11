import re, requests
from bs4 import BeautifulSoup
s = requests.Session(); s.headers["User-Agent"] = "Mozilla/5.0"
r = s.get("http://www.38.co.kr/html/fund/index.htm?o=k", timeout=25); r.encoding = "euc-kr"
soup = BeautifulSoup(r.text, "lxml")
for t in soup.find_all("table"):
    if t.find("table"):
        continue
    trs = [tr for tr in t.find_all("tr") if "데스틴파워" in tr.get_text() or "종목명" in tr.get_text()]
    for tr in trs[:3]:
        print("R", " | ".join(" ".join(c.get_text().split()) for c in tr.find_all(["th", "td"])), [a.get("href") for a in tr.find_all("a")][:2])
a = next(a for a in soup.find_all("a", href=re.compile(r"/fund/\?o=v")) if "데스틴" in a.get_text())
u = "http://www.38.co.kr" + a["href"]
r = s.get(u, timeout=25); r.encoding = "euc-kr"
print("== DETAIL", u)
for t in BeautifulSoup(r.text, "lxml").find_all("table"):
    if t.find("table"):
        continue
    for tr in t.find_all("tr"):
        line = " | ".join(" ".join(c.get_text().split()) for c in tr.find_all(["th", "td"]) if c.get_text().strip())
        if line and len(line) < 260 and re.search(r"경쟁률|매출|영업이익|순이익|시가총액|확정|희망|확약|업종|구분|20\d\d", line):
            print("  ", line)
