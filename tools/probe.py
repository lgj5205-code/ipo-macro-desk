import re, sys
sys.path.insert(0, "scripts")
from common import session
from bs4 import BeautifulSoup
B = "https://kind.krx.co.kr"
s = session(referer=B + "/")
s.get(B + "/main.do?method=loadInitPage", timeout=30)
r = s.get(B + "/listinvstg/pubofrprogcom.do?method=searchPubofrProgComMain", timeout=30)
h = r.text
for fn in ["fnDetailView", "fnPopDetail", "fnDetail"]:
    i = h.find("function " + fn)
    if i >= 0:
        print("=== KIND", fn); print(h[i:i + 700])
r = s.get(B + "/listinvstg/pubofrschdl.do?method=searchPubofrScholMain", timeout=30)
i = r.text.find('summary="'); print("=== KIND 공모일정 summary", r.text[i:i + 300])
s2 = session(referer="https://www.38.co.kr/")
for u in ["https://www.38.co.kr/html/fund/index.htm?o=k", "https://www.38.co.kr/html/fund/index.htm?o=r1"]:
    try:
        r = s2.get(u, timeout=25); r.encoding = "euc-kr"
        print("=====", u, r.status_code, len(r.text))
        soup = BeautifulSoup(r.text, "lxml")
        for t in soup.find_all("table", summary=True)[:6]:
            print(" T", t.get("summary"))
        for a in soup.select("a[href*='o=v']")[:4]:
            tr = a.find_parent("tr")
            print("  A", a.get("href"), "|", " | ".join(" ".join(td.get_text().split()) for td in tr.find_all("td"))[:300] if tr else "")
    except Exception as e:
        print("=====", u, "ERR", e)
try:
    first = soup.select("a[href*='o=v']")[0].get("href")
    u = first if first.startswith("http") else "https://www.38.co.kr" + first if first.startswith("/") else "https://www.38.co.kr/html/fund/" + first
    r = s2.get(u, timeout=25); r.encoding = "euc-kr"
    soup = BeautifulSoup(r.text, "lxml")
    print("===== DETAIL", u, r.status_code)
    for tr in soup.find_all("tr"):
        cells = [" ".join(c.get_text().split()) for c in tr.find_all(["th", "td"])]
        line = " | ".join(c for c in cells if c)
        if line and len(line) < 260 and re.search(r"공모|경쟁률|매출|영업이익|순이익|시가총액|업종|제품|확약|희망|확정|주간사|상장", line):
            print("  ", line)
except Exception as e:
    print("DETAIL ERR", e)
