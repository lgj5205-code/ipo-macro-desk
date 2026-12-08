import re, sys
sys.path.insert(0, "scripts")
from common import session
from bs4 import BeautifulSoup
s = session()
for u in ["https://www.fsc.go.kr/no010101", "https://www.fss.or.kr/fss/bbs/B0000188/list.do?menuNo=200218"]:
    r = s.get(u, timeout=30)
    soup = BeautifulSoup(r.text, "lxml")
    print("=====", u, r.status_code, len(r.text))
    for a in soup.find_all("a"):
        t = " ".join(a.get_text(" ").split())
        if len(t) > 12:
            print("  A", a.get("href", "")[:120], "|", t[:80])
