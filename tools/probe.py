"""수집 경로 점검용 프로브 (Actions 수동 실행)."""
import re, sys
sys.path.insert(0, "scripts")
from common import session

s = session(referer="https://kind.krx.co.kr/")
for path, m in [("/listinvstg/listingcompany.do", "searchListingTypeMain"),
                ("/listinvstg/listinvstgcom.do", "searchListInvstgCorpMain"),
                ("/listinvstg/pubofrprogcom.do", "searchPubofrProgComMain")]:
    r = s.get("https://kind.krx.co.kr" + path + "?method=" + m, timeout=30)
    print("=====", path, r.status_code, len(r.text))
    for ln in r.text.splitlines():
        if re.search(r"forward|method|\.do|ajax|function fn|Sub|\$\(.#\w+.\)\.val", ln):
            print("  ", ln.strip()[:220])
    for src in re.findall(r'<script[^>]+src="([^"]+)"', r.text):
        print("  script:", src)

for u in [
    "https://m.stock.naver.com/front-api/marketIndex/productDetail?category=bond&reutersCode=KR3YT=RR",
    "https://m.stock.naver.com/front-api/marketIndex/prices?category=bond&reutersCode=KR3YT=RR&page=1",
    "https://m.stock.naver.com/front-api/marketIndex/prices?category=bond&reutersCode=KR10YT=RR&page=1",
    "https://finance.naver.com/marketindex/interestDetail.naver?marketindexCd=IRR_GOVT03Y",
    "https://m.stock.naver.com/api/stock/005930/basic",
    "https://www.fsc.go.kr/no010101",
    "https://www.fss.or.kr/fss/bbs/B0000188/list.do?menuNo=200218",
]:
    try:
        r = s.get(u, timeout=20)
        print("=====", u, r.status_code, r.headers.get("content-type"))
        print(r.text[:700].replace("\n", " "))
    except Exception as e:
        print("=====", u, "ERR", e)
