import re, sys, ssl, json
sys.path.insert(0, "scripts")
from common import session
from bs4 import BeautifulSoup
import requests
from requests.adapters import HTTPAdapter
B = "https://kind.krx.co.kr"
c = json.load(open("data/kind_rows.json"))
ids = [(x["회사명"], x["_ids"][0]) for x in c["offering"]["rows"] if x.get("_ids")][:40]
want = [i for i in ids if i[0] in ("데스틴파워", "엔키화이트햇", "인벤테라")] or ids[:2]
s = session(referer=B + "/listinvstg/pubofrprogcom.do?method=searchPubofrProgComMain")
s.get(B + "/main.do?method=loadInitPage", timeout=30)
for name, bz in want[:2]:
    u = f"{B}/listinvstg/pubofrprogcomdetail.do?method=searchProgComDetailMain&bzProcsNo={bz}"
    r = s.get(u, timeout=30)
    print("===== KIND", name, r.status_code, len(r.text))
    soup = BeautifulSoup(r.text, "lxml")
    for a in soup.find_all(["a", "li"], onclick=True)[:10]:
        print("  TAB", a.get_text(" ", strip=True)[:30], a.get("onclick")[:150])
    for tr in soup.find_all("tr"):
        cells = [" ".join(x.get_text().split()) for x in tr.find_all(["th", "td"])]
        line = " | ".join(x for x in cells if x)
        if line: print("  ", line[:300])
    for m in re.findall(r"method=(\w+)", r.text):
        pass
    print("  methods:", sorted(set(re.findall(r"method=(\w+)", r.text)))[:30])

class Legacy(HTTPAdapter):
    def init_poolmanager(self, *a, **k):
        ctx = ssl.create_default_context()
        ctx.set_ciphers("DEFAULT:@SECLEVEL=0")
        ctx.minimum_version = ssl.TLSVersion.TLSv1
        k["ssl_context"] = ctx
        return super().init_poolmanager(*a, **k)
s2 = requests.Session(); s2.headers["User-Agent"] = "Mozilla/5.0"
s2.mount("https://", Legacy())
for u in ["http://www.38.co.kr/html/fund/index.htm?o=k", "https://www.38.co.kr/html/fund/index.htm?o=k"]:
    try:
        r = s2.get(u, timeout=25); r.encoding = "euc-kr"
        print("=====", u, r.status_code, len(r.text))
        soup = BeautifulSoup(r.text, "lxml")
        for a in soup.select("a[href*='o=v']")[:3]:
            tr = a.find_parent("tr")
            print("  A", a.get("href"), "|", " | ".join(" ".join(td.get_text().split()) for td in tr.find_all("td"))[:300] if tr else "")
    except Exception as e:
        print("=====", u, "ERR", str(e)[:200])
