"""수집 경로 점검용 프로브 (Actions 수동 실행)."""
import re, sys
sys.path.insert(0, "scripts")
from common import session
import kind

B = "https://kind.krx.co.kr"
PAGES = [("/listinvstg/listingcompany.do", "searchListingTypeMain"),
         ("/listinvstg/listinvstgcom.do", "searchListInvstgCorpMain"),
         ("/listinvstg/pubofrprogcom.do", "searchPubofrProgComMain"),
         ("/listinvstg/mergeListingCompany.do", "searchMergeListingCompMain"),
         ("/listinvstg/pubprcCmpStkprcByIssue.do", "pubprcCmpStkprcByIssueMain")]
for path, m in PAGES:
    s = session(referer=B + "/")
    s.get(B + "/main.do?method=loadInitPage", timeout=30)
    r = s.get(B + path + "?method=" + m, timeout=30)
    print("main cookies", list(s.cookies.keys()))
    html = r.text
    print("=====", path, r.status_code)
    for fn in ["fnInit", "fnSearchInit", "fnCheckListType", "fnSetChoicType", "fnCheckInvstgRslt", "fnSearch"]:
        i = html.find("function " + fn + "(")
        if i >= 0:
            print("---", fn); print(html[i:i + 900])
    for inp in re.findall(r'<input[^>]+type="checkbox"[^>]*>', html)[:30]:
        print("  CB", inp[:200])
    for sel in re.findall(r'<select[^>]+name="[^"]+"', html):
        print("  SEL", sel)
