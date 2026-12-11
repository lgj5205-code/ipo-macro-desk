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

from common import Status, clean, get, load, now_kst, post, save, session, stamp, to_num

BASE = "https://kind.krx.co.kr"
from common import DATA  # noqa: E402
DATA_CSV = DATA / "kind_corp_list.csv"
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
    best = None
    for t in soup.find_all("table"):
        body = t.find("tbody")
        if body and len(body.find_all("tr")) >= 1 and (t.get("summary") or t.find("th")):
            n = len(body.find_all("tr"))
            if not best or n > best[0]:
                best = (n, t)
    if best is None:
        return []
    table = best[1]
    body = table.find("tbody")
    first = next((tr for tr in body.find_all("tr") if len(tr.find_all("td")) >= 2), None)
    if first is None:
        return []
    ncol = len(first.find_all("td"))
    # 헤더: 화면은 JS 로 thead 를 그리므로 table summary 속성을 우선 사용
    summ = [clean(x) for x in re.split(r",\s*", table.get("summary", "")) if clean(x)]
    ths = [clean(th.get_text()) for th in (table.find("thead") or table).find_all("th")]
    if len(summ) == ncol:
        heads = summ
    elif len(ths) == ncol:
        heads = ths
    else:
        heads = summ if len(summ) >= len(ths) else ths
    rows = []
    for tr in body.find_all("tr"):
        tds = tr.find_all("td")
        if len(tds) < 2:
            continue
        row = {}
        for i, td in enumerate(tds):
            key = heads[i] if i < len(heads) and heads[i] else f"col{i}"
            row[key] = clean(td.get("title") or td.get_text(" ")) if i == 0 else clean(td.get_text(" "))
            img = td.find("img")
            if img and img.get("alt") and "_market" not in row:
                row["_market"] = clean(img.get("alt"))
        for tag in [tr, *tr.find_all(["a", "td"])]:
            oc = (tag.get("onclick") or "") + " " + (tag.get("href") or "")
            m = re.findall(r"'([0-9A-Za-z]{4,})'", oc)
            if m:
                row["_ids"] = m
                break
        rows.append(row)
    if len(rows) == 1 and any("없" in v for v in rows[0].values() if isinstance(v, str)):
        return []
    return rows


STALE: dict = {}
BLOCKED = {"n": 0}


def fetch_page(key: str, st: Status, months: int = 12) -> list[dict]:
    """KIND 화면 수집. 차단(403 등) 시 직전 성공분을 재사용하고 그 사실을 기록."""
    cache = load("kind_rows.json", {}) or {}
    rows = _fetch_page(key, st, months) if BLOCKED["n"] < 2 else []
    if rows:
        cache[key] = {"at": stamp(), "rows": rows}
        save("kind_rows.json", cache)
        return rows
    if key in cache:
        STALE[key] = cache[key]["at"]
        st.ok(f"KIND {PAGES[key]['label']} (직전 성공분 재사용)", f"{len(cache[key]['rows'])}건 · 수집시각 {cache[key]['at']}")
        return cache[key]["rows"]
    return []


def _fetch_page(key: str, st: Status, months: int = 12) -> list[dict]:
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
        if "403" in str(e):
            BLOCKED["n"] += 1
        st.fail(f"KIND {cfg['label']}", e, url_main)
        return []


def corp_list(st: Status) -> pd.DataFrame | None:
    """상장법인 목록: 회사명·종목코드·업종·주요제품·상장일. 실패 시 직전 저장본 사용."""
    url = f"{BASE}/corpgeneral/corpList.do?method=download&searchType=13"
    df = _corp_list(st, url)
    if df is not None:
        df.to_csv(DATA_CSV, index=False)
        return df
    if DATA_CSV.exists():
        st.ok("KIND 상장법인 목록 (직전 저장본)", "")
        return pd.read_csv(DATA_CSV, dtype=str).fillna("")
    return None


def _corp_list(st: Status, url: str):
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


def _kv(html: str) -> dict:
    """상세 팝업의 th/td 쌍과 표를 사전으로."""
    soup = BeautifulSoup(html, "lxml")
    kv, tables = {}, []
    for tr in soup.find_all("tr"):
        cells = tr.find_all(["th", "td"])
        i = 0
        while i < len(cells) - 1:
            if cells[i].name == "th" and cells[i + 1].name == "td":
                k, v = clean(cells[i].get_text(" ")), clean(cells[i + 1].get_text(" "))
                if k and v and k not in kv:
                    kv[k] = v[:400]
                i += 2
            else:
                i += 1
    for t in soup.find_all("table"):
        if t.find("thead") and t.find("tbody"):
            heads = [clean(x.get_text(" ")) for x in t.find("thead").find_all("th")]
            body = [[clean(td.get_text(" ")) for td in tr.find_all(["td", "th"])] for tr in t.find("tbody").find_all("tr")]
            body = [r for r in body if any(r)]
            if heads and body:
                tables.append([heads] + body[:12])
    return {"fields": kv, "tables": tables[:3]}


def review_detail(biz_proc_no: str) -> dict:
    if BLOCKED["n"] >= 2:
        raise RuntimeError("KIND 접속 차단 상태 — 상세 조회 생략")
    url = f"{BASE}/listinvstg/listinvstgcom.do?method=searchListInvstgCorpDetail&bizProcNo={biz_proc_no}"
    s = session(referer=f"{BASE}/listinvstg/listinvstgcom.do?method=searchListInvstgCorpMain")
    r = get(s, url, tries=2)
    d = _kv(r.text)
    d["url"] = url
    return d


def listing_detail(isur_cd: str, bz_procs_no: str) -> dict:
    if BLOCKED["n"] >= 2:
        raise RuntimeError("KIND 접속 차단 상태 — 상세 조회 생략")
    url = f"{BASE}/listinvstg/listcomdetail.do?method=searchListComDetailMain"
    s = session(referer=f"{BASE}/listinvstg/listingcompany.do?method=searchListingTypeMain")
    r = post(s, url, {"scrnGb": "new", "isurCd": isur_cd, "bzProcsNo": bz_procs_no}, tries=2)
    d = _kv(r.text)
    d["url"] = url
    return d


def offering_detail(bz_procs_no: str) -> dict:
    """공모기업 상세: 업종·주요제품·최근 실적·희망공모가·공모 전후 주식수·공모금액 하한/상한."""
    url = f"{BASE}/listinvstg/pubofrprogcomdetail.do?method=searchProgComDetailMain&bzProcsNo={bz_procs_no}"
    if BLOCKED["n"] >= 2:
        raise RuntimeError("KIND 접속 차단 상태 — 이번 회차 상세 조회 생략")
    s = session(referer=f"{BASE}/listinvstg/pubofrprogcom.do?method=searchPubofrProgComMain")
    try:
        r = get(s, url, tries=1, timeout=15)
        BLOCKED["n"] = 0
    except Exception:
        BLOCKED["n"] += 1
        raise
    d = _kv(r.text)
    soup = BeautifulSoup(r.text, "lxml")
    rows = [[clean(c.get_text(" ")) for c in tr.find_all(["th", "td"])] for tr in soup.find_all("tr")]
    for i, cells in enumerate(rows):
        j = " ".join(cells)
        if "공모후" in j and i + 1 < len(rows):
            nums = [to_num(x) for x in rows[i + 1] if to_num(x) is not None]
            if len(nums) >= 2:
                d["shares_pre"], d["shares_post"] = nums[0], nums[1]
        if cells and cells[0] == "총액" and len(cells) >= 4:
            d["offer_shares"], d["amt_low"], d["amt_high"] = to_num(cells[1]), to_num(cells[2]), to_num(cells[3])
    d.pop("tables", None)
    d["url"] = url
    return d
