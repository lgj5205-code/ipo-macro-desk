"""KIND(한국거래소 기업공시채널) 수집.

- 신규상장기업 현황      listinvstg/listingcompany.do
- 상장예비심사기업 현황  listinvstg/listinvstgcom.do
- 공모기업 현황          listinvstg/pubofrprogcom.do
- 상장법인 목록(주요제품·상장일) corpgeneral/corpList.do?method=download

KIND 는 화면(Main) → 결과(Sub) 2단계 POST 구조. 폼 필드를 Main 화면에서 읽어 와서
그대로 POST 하므로 필드명이 바뀌어도 최대한 견디도록 작성.
"""
from __future__ import annotations

import io
import os
import re
from datetime import timedelta

import pandas as pd
from bs4 import BeautifulSoup

from common import Status, clean, get, now_kst, post, session

BASE = "https://kind.krx.co.kr"
DEBUG = os.environ.get("KIND_DEBUG") == "1"

PAGES = {
    "listing": {
        "label": "신규상장기업 현황",
        "path": "/listinvstg/listingcompany.do",
        "main": "searchListingTypeMain",
        "subs": ["searchListingTypeSub"],
    },
    "review": {
        "label": "상장예비심사기업 현황",
        "path": "/listinvstg/listinvstgcom.do",
        "main": "searchListInvstgCorpMain",
        "subs": ["searchListInvstgCorpSub"],
    },
    "merge": {
        "label": "합병상장기업 현황(스팩합병 등)",
        "path": "/listinvstg/mergeListingCompany.do",
        "main": "searchMergeListingCompMain",
        "subs": ["searchMergeListingCompSub"],
    },
    "pubprc": {
        "label": "공모가 대비 주가정보",
        "path": "/listinvstg/pubprcCmpStkprcByIssue.do",
        "main": "pubprcCmpStkprcByIssueMain",
        "subs": ["pubprcCmpStkprcByIssueSub"],
    },
    "offering": {
        "label": "공모기업 현황",
        "path": "/listinvstg/pubofrprogcom.do",
        "main": "searchPubofrProgComMain",
        "subs": ["searchPubofrProgComSub"],
    },
}


def _form_fields(html: str) -> dict:
    soup = BeautifulSoup(html, "lxml")
    form = soup.find("form", id=re.compile("search", re.I)) or soup.find("form")
    fields = {}
    scope = form or soup
    for inp in scope.find_all(["input", "select"]):
        name = inp.get("name")
        if not name:
            continue
        if inp.name == "select":
            opt = inp.find("option", selected=True) or inp.find("option")
            fields[name] = opt.get("value", "") if opt else ""
        elif inp.get("type") in ("checkbox", "radio"):
            if inp.has_attr("checked"):
                fields[name] = inp.get("value", "")
        else:
            fields[name] = inp.get("value", "")
    # 'xxxArrStr' 은 화면 JS 가 체크박스 'xxxArr' 값을 '|' 로 이어 붙여 보냄 → 전체 선택으로 재현
    for name in list(fields):
        if name.endswith("ArrStr"):
            base = name[:-3]
            vals = [i.get("value", "") for i in soup.find_all("input", attrs={"name": base})]
            if vals:
                fields[name] = "|".join(vals) + "|"
            fields.pop(base, None)
    return fields


def _method_forward(html: str) -> list[tuple[str, str]]:
    """fnSearch 안의 method/forward 값 쌍 추출 (예: searchListingTypeSub / listingtype_sub)."""
    pairs = re.findall(r'#method"\)\.val\("(\w+)"\);\s*\$\("#searchForm > #forward"\)\.val\("(\w+)"\)', html)
    subs = [p for p in pairs if p[1].endswith("_sub")]
    return subs or pairs


def _parse_table(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "lxml")
    table = None
    for t in soup.find_all("table"):
        if t.find("tbody") and t.find("th"):
            table = t
            break
    if table is None:
        return []
    heads = [clean(th.get_text()) for th in (table.find("thead") or table).find_all("th")]
    rows = []
    for tr in table.find("tbody").find_all("tr"):
        tds = tr.find_all("td")
        if len(tds) < 2:
            continue
        row = {}
        for i, td in enumerate(tds):
            key = heads[i] if i < len(heads) and heads[i] else f"col{i}"
            row[key] = clean(td.get_text(" "))
            # 회사명 셀의 onclick / title 에서 KIND 회사코드·상세키 추출
            for tag in [td, *td.find_all(["a", "img", "span"])]:
                oc = (tag.get("onclick") or "") + " " + (tag.get("href") or "")
                m = re.findall(r"'([0-9A-Za-z]{4,})'", oc)
                if m and "_ids" not in row:
                    row["_ids"] = m
                if tag.get("title") and key and "_title_" + key not in row:
                    row["_title_" + key] = clean(tag.get("title"))
        rows.append(row)
    if len(rows) == 1 and len(rows[0]) <= 3 and any("없" in v for v in rows[0].values() if isinstance(v, str)):
        return []
    return rows


def fetch_page(key: str, st: Status, months: int = 12) -> list[dict]:
    cfg = PAGES[key]
    s = session(referer=BASE + "/")
    url_main = f"{BASE}{cfg['path']}?method={cfg['main']}"
    try:
        try:
            s.get(BASE + "/main.do?method=loadInitPage", timeout=25)
        except Exception:  # noqa: BLE001
            pass
        r = get(s, url_main)
        html = r.text
        s.headers["Referer"] = url_main
        fields = _form_fields(html)
        pairs = _method_forward(html) or [(m, "") for m in cfg["subs"]]
        subs = pairs
        if DEBUG:
            print(f"[KIND {key}] fields={fields}\n subs={subs}")
        start = (now_kst() - timedelta(days=31 * months)).strftime("%Y-%m-%d")
        end = (now_kst() + timedelta(days=120)).strftime("%Y-%m-%d")
        for k in list(fields):
            lk = k.lower()
            if "fromdate" in lk or lk.endswith("startdate") or lk == "fromdt":
                fields[k] = start
            elif "todate" in lk or lk.endswith("enddate") or lk == "todt":
                fields[k] = end
        fields.update({"currentPageSize": "300", "pageIndex": "1"})
        fields.setdefault("fromDate", start)
        fields.setdefault("toDate", end)
        last_err = None
        for sub, fwd in subs:
            fields["method"] = sub
            if fwd:
                fields["forward"] = fwd
            try:
                rr = post(s, BASE + cfg["path"], fields, headers={"X-Requested-With": "XMLHttpRequest"})
                rows = _parse_table(rr.text)
                if DEBUG:
                    print(f"[KIND {key}] {sub}: {len(rows)} rows; sample={rows[:2]}")
                    if not rows:
                        print(rr.text[:3000])
                if rows:
                    st.ok(f"KIND {cfg['label']}", f"{len(rows)}건 (최근 {months}개월)", url_main)
                    return rows
            except Exception as e:  # noqa: BLE001
                last_err = e
        raise RuntimeError(last_err or "결과 표가 비어 있음(차단 또는 구조 변경 가능)")
    except Exception as e:  # noqa: BLE001
        st.fail(f"KIND {cfg['label']}", e, url_main)
        return []


def corp_list(st: Status) -> pd.DataFrame | None:
    """상장법인 목록: 회사명·종목코드·업종·주요제품·상장일."""
    url = f"{BASE}/corpgeneral/corpList.do?method=download&searchType=13"
    try:
        s = session(referer=BASE)
        r = get(s, url, timeout=60)
        r.encoding = "euc-kr"
        df = pd.read_html(io.StringIO(r.text), header=0)[0]
        df.columns = [clean(c) for c in df.columns]
        code_col = next(c for c in df.columns if "종목코드" in c)
        df[code_col] = df[code_col].astype(str).str.zfill(6)
        df = df.rename(columns={code_col: "종목코드"})
        st.ok("KIND 상장법인 목록", f"{len(df)}개사", "https://kind.krx.co.kr/corpgeneral/corpList.do?method=loadInitPage")
        return df
    except Exception as e:  # noqa: BLE001
        st.fail("KIND 상장법인 목록", e, url)
        return None
