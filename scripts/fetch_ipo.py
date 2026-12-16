"""IPO 허브 데이터 빌드: KIND(신규상장·예심·공모) + OpenDART(신고서·재무·용처) + 네이버(현재가)."""
from __future__ import annotations

import os
import re
import time
from datetime import datetime, timedelta

from common import Status, clean, get, load, now_kst, save, session, stamp, to_num, write_status
from dart import Dart, dart_view, normname
import kind
import ipo38

TODAY = now_kst().strftime("%Y-%m-%d")
MAX_ENRICH = int(os.environ.get("IPO_MAX_ENRICH", "160"))


def col(row: dict, *keys: str) -> str:
    for k in keys:
        for rk, v in row.items():
            if rk.startswith("_"):
                continue
            if k in rk and v:
                return v
    return ""


def ymd(t: str) -> str:
    m = re.search(r"(\d{4})[-./](\d{1,2})[-./](\d{1,2})", t or "")
    return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}" if m else ""


def is_spac(name: str) -> bool:
    return bool(re.search(r"스팩|기업인수목적", name or ""))


class Book:
    def __init__(self):
        self.m: dict[str, dict] = {}

    def get(self, name: str) -> dict:
        name = re.sub(r"\s*\((유가증권|코스닥|코넥스)\)\s*$", "", clean(name))
        k = normname(name)
        if k not in self.m:
            self.m[k] = {"name": name, "stages": [], "kind": {}, "sources": [], "notes": [], "tags": []}
        return self.m[k]


def add_source(e: dict, label: str, url: str, at: str = ""):
    if not any(x["label"] == label for x in e["sources"]):
        e["sources"].append({"label": label, "url": url, "at": at or stamp()})


def build_from_kind(book: Book, st: Status):
    listing = kind.fetch_page("listing", st)
    review = kind.fetch_page("review", st)
    offering = kind.fetch_page("offering", st)
    merge = kind.fetch_page("merge", st)
    kurl = "https://kind.krx.co.kr/listinvstg/"

    for r in merge:
        name = col(r, "회사명", "기업명", "존속", "합병법인")
        if not name:
            continue
        e = book.get(name)
        e["kind"]["합병상장"] = {k: v for k, v in r.items() if not k.startswith("_")}
        e["listing_date"] = e.get("listing_date") or ymd(col(r, "합병상장일", "상장일"))
        e["market"] = r.get("_market") or e.get("market") or ""
        e["underwriter"] = e.get("underwriter") or col(r, "상장주선인")
        prod = col(r, "주요제품")
        if prod:
            e["products"] = {"text": prod, "source": "KIND 합병상장기업 현황 '주요제품'"}
        e["industry"] = e.get("industry") or col(r, "업종")
        blob = " ".join(v for k, v in r.items() if not k.startswith("_"))
        if is_spac(blob) or "스팩" in col(r, "상장유형") or "합병" in col(r, "상장유형"):
            e["tags"].append("스팩합병")
            e["stages"].append("스팩합병")
        else:
            e["tags"].append("합병상장")
            e["stages"].append("상장완료")
        add_source(e, "KIND 합병상장기업 현황", kurl + "mergeListingCompany.do?method=searchMergeListingCompMain")

    for r in listing:
        name = col(r, "회사명", "기업명", "종목명")
        if not name:
            continue
        e = book.get(name)
        e["kind"]["신규상장"] = {k: v for k, v in r.items() if not k.startswith("_")}
        d = ymd(col(r, "상장일"))
        e["listing_date"] = d
        e["market"] = r.get("_market") or e.get("market") or ""
        e["industry"] = e.get("industry") or col(r, "업종")
        e["underwriter"] = e.get("underwriter") or col(r, "주관사", "상장주선인")
        e["list_type"] = col(r, "상장유형")
        p = to_num(col(r, "공모가"))
        off = e.setdefault("offer", {})
        if p:
            off["price"] = p
        amt = to_num(col(r, "공모금액"))
        if amt:
            off["amount"] = f"{amt / 1e5:,.1f}억원"
        prod = col(r, "주요제품")
        if prod:
            e["products"] = {"text": prod, "source": "KIND 신규상장기업 현황 '주요제품'"}
        if r.get("_ids") and len(r["_ids"]) >= 2:
            e["_kind_listing_ids"] = r["_ids"][:2]
        if "이전" in e["list_type"]:
            e["tags"].append("이전상장")
        e["stages"].append("상장완료" if d and d <= TODAY else "상장예정")
        add_source(e, "KIND 신규상장기업 현황", kurl + "listingcompany.do?method=searchListingTypeMain")

    for r in review:
        name = col(r, "회사명", "기업명", "신청인")
        if not name:
            continue
        e = book.get(name)
        e["kind"]["상장예비심사"] = {k: v for k, v in r.items() if not k.startswith("_")}
        e["market"] = r.get("_market") or e.get("market") or ""
        e["list_type"] = e.get("list_type") or col(r, "상장유형")
        if r.get("_ids"):
            e["_kind_review_id"] = r["_ids"][0]
        e["review_filed"] = ymd(col(r, "청구일", "신청일", "접수일"))
        res = r.get("심사결과") or col(r, "심사결과")
        e["review_result"] = res
        e["review_result_date"] = ymd(col(r, "결과확정일", "승인일", "심사결과일"))
        e["market"] = e.get("market") or col(r, "시장", "구분")
        e["industry"] = e.get("industry") or col(r, "업종")
        e["underwriter"] = e.get("underwriter") or col(r, "주관사", "상장주선인")
        if "철회" in res:
            e["stages"].append("예심철회")
        elif "미승인" in res or "부적격" in res:
            e["stages"].append("예심미승인")
        elif "승인" in res or "적격" in res:
            e["stages"].append("예심승인")
        else:
            e["stages"].append("예심청구")
        if "합병" in col(r, "상장유형"):
            e["tags"].append("스팩합병" if "스팩" in col(r, "상장유형") or "SPAC" in col(r, "상장유형").upper() else "합병")
        add_source(e, "KIND 상장예비심사기업 현황", kurl + "listinvstgcom.do?method=searchListInvstgCorpMain")

    for r in offering:
        name = col(r, "회사명", "기업명", "종목명")
        if not name:
            continue
        e = book.get(name)
        e["kind"]["공모"] = {k: v for k, v in r.items() if not k.startswith("_")}
        if r.get("_ids"):
            e["_kind_offer_id"] = r["_ids"][0]
        off = e.setdefault("offer", {})
        e["market"] = r.get("_market") or e.get("market") or ""
        e["filing_date"] = ymd(col(r, "신고서제출일"))
        e["listing_date"] = e.get("listing_date") or ymd(col(r, "상장예정일"))
        if col(r, "수요예측"):
            e.setdefault("offer", {})["bookbuilding"] = col(r, "수요예측")
        p = to_num(col(r, "확정", "공모가"))
        if p:
            off["price"] = p
        band = col(r, "희망공모가", "공모희망가")
        if band:
            off["band"] = band
        sub = col(r, "청약")
        if sub:
            off["subscription"] = sub
        amt = to_num(col(r, "공모금액", "공모규모"))
        if amt:
            off["amount"] = f"{amt / 100:,.1f}억원"
        e["underwriter"] = e.get("underwriter") or col(r, "주관사", "인수회사")
        e["stages"].append("공모진행")
        add_source(e, "KIND 공모기업 현황", kurl + "pubofrprogcom.do?method=searchPubofrProgComMain")

    return bool(listing or review or offering or merge)


def build_from_corplist(book: Book, st: Status) -> dict:
    """상장법인 목록: 주요제품·종목코드 보강 + KIND 신규상장 페이지 실패 시 상장일 기준 대체."""
    df = kind.corp_list(st)
    info = {}
    if df is None:
        return info
    cols = {c: c for c in df.columns}
    for _, r in df.iterrows():
        name = clean(r.get(cols.get("회사명", "회사명"), ""))
        info[normname(name)] = {
            "code": clean(r.get("종목코드")),
            "products": clean(r.get("주요제품", "")),
            "industry": clean(r.get("업종", "")),
            "listed": ymd(clean(r.get("상장일", ""))),
            "market": "",
        }
    return info


def build_from_dart(book: Book, dart: Dart, st: Status):
    try:
        rows = dart.filings("C001", days=300)
        n = 0
        for r in rows:
            if r.get("corp_cls") not in ("E", "N", "K", "Y"):
                continue
            # 이미 상장된 회사(Y/K)의 유상증자는 제외 — 기업공개 신고서만
            if r.get("corp_cls") in ("Y", "K") and normname(r["corp_name"]) not in book.m:
                continue
            e = book.get(r["corp_name"])
            fl = e.setdefault("dart_filings", [])
            if not any(f["rcept_no"] == r["rcept_no"] for f in fl):
                fl.append({"rcept_no": r["rcept_no"], "date": ymd(r["rcept_dt"][:4] + "-" + r["rcept_dt"][4:6] + "-" + r["rcept_dt"][6:]),
                           "title": clean(r["report_nm"])})
            if not e["stages"]:
                e["stages"].append("공모진행")
            e["corp_code"] = r["corp_code"]
            n += 1
        st.ok("OpenDART 증권신고서(지분증권)", f"{n}건 (최근 300일)", "https://dart.fss.or.kr/")
    except Exception as e:  # noqa: BLE001
        st.fail("OpenDART 증권신고서(지분증권)", e)

    try:
        rows = dart.filings("C004", days=365)
        n = 0
        for r in rows:
            if not is_spac(r["corp_name"]):
                continue
            e = book.get(r["corp_name"])
            e["tags"].append("스팩합병")
            if "스팩합병" not in e["stages"]:
                e["stages"].append("스팩합병")
            fl = e.setdefault("dart_filings", [])
            if not any(f["rcept_no"] == r["rcept_no"] for f in fl):
                fl.append({"rcept_no": r["rcept_no"], "date": r["rcept_dt"][:4] + "-" + r["rcept_dt"][4:6] + "-" + r["rcept_dt"][6:],
                           "title": clean(r["report_nm"])})
            e["corp_code"] = r["corp_code"]
            n += 1
        st.ok("OpenDART 증권신고서(합병) — 스팩", f"{n}건 (최근 1년)", "https://dart.fss.or.kr/")
    except Exception as e:  # noqa: BLE001
        st.fail("OpenDART 증권신고서(합병)", e)


ESTK_KEYS = {
    "증권의종류": {"stksen": "증권종류", "stkcnt": "수량", "fv": "액면가", "slprc": "모집가액", "slta": "모집총액", "slmthn": "모집방법"},
    "인수인정보": {"actsen": "구분", "actnmn": "인수인", "udtcnt": "인수수량", "udtamt": "인수금액", "udtprc": "인수대가", "udtmth": "인수방법"},
    "일반사항": {"sbd": "청약기일", "pymd": "납입기일", "sband": "청약공고일", "asand": "배정공고일", "asstd": "배정기준일"},
}


KCACHE: dict = {}


def kind_details(e: dict):
    """KIND 상세 팝업: 예비심사 청구 당시 정보 / 신규상장 기업 개요."""
    try:
        rid = e.pop("_kind_review_id", None)
        if rid:
            ck = f"review:{rid}"
            # 심사 진행 중이면 결과가 바뀔 수 있으므로 매 회차 재조회
            if ck not in KCACHE or e.get("review_result", "") in ("", "심사중"):
                KCACHE[ck] = kind.review_detail(rid)
                time.sleep(0.6)
            e["kind_review_detail"] = KCACHE[ck]
        ids = e.pop("_kind_listing_ids", None)
        if ids:
            ck = f"listing:{ids[0]}:{ids[1]}"
            if ck not in KCACHE:
                KCACHE[ck] = kind.listing_detail(ids[0], ids[1])
                time.sleep(0.6)
            e["kind_listing_detail"] = KCACHE[ck]
    except Exception as ex:  # noqa: BLE001
        e["notes"].append(f"KIND 상세 조회 실패: {clean(ex)[:100]}")


def _price_band(t: str):
    nums = [to_num(x) for x in re.findall(r"[\d,]+", t or "") if to_num(x)]
    return (nums[0], nums[-1]) if nums else (None, None)


def deal_info(e: dict, sched38: dict):
    """공모 딜 카드: KIND 공모 상세 + 38 상세. 확정 전 값은 밴드로, 미발표 값은 빈칸."""
    oid = e.pop("_kind_offer_id", None)
    k = {}
    if oid:
        ck = f"offer:{oid}"
        if ck not in KCACHE or "상장완료" not in e["stages"]:
            try:
                KCACHE[ck] = kind.offering_detail(oid)
                time.sleep(0.5)
            except Exception as ex:  # noqa: BLE001
                e["notes"].append(f"KIND 공모 상세 실패: {clean(ex)[:80]}")
        k = KCACHE.get(ck, {}) or {}
    m = sched38.get(normname(e["name"]))
    d38 = {}
    if m:
        ck = f"38:{m['no']}"
        c = KCACHE.get(ck)
        done = c and c.get("inst_comp") and c.get("sub_comp") and c.get("fin")
        if not done:
            try:
                KCACHE[ck] = ipo38.detail(m["no"])
            except Exception as ex:  # noqa: BLE001
                e["notes"].append(f"38커뮤니케이션 상세 실패: {clean(ex)[:80]}")
        d38 = KCACHE.get(ck, {}) or {}
    if not k and not d38:
        return
    f = k.get("fields", {})
    lo, hi = _price_band(f.get("희망공모가격") or d38.get("band") or (m or {}).get("band", ""))
    final = to_num(re.sub(r"[^\d,]", "", d38.get("final") or (m or {}).get("final") or "")) or e.get("offer", {}).get("price")
    post = k.get("shares_post")
    offer_sh = k.get("offer_shares")
    eok = lambda v: round(v / 1e8, 1) if v else None  # noqa: E731
    deal = {
        "industry": f.get("업종") or d38.get("industry") or e.get("industry", ""),
        "products": f.get("주요제품") or (e.get("products") or {}).get("text", ""),
        "band": [lo, hi] if lo else None,
        "final": final or None,
        "shares_post": post, "offer_shares": offer_sh,
        "amt_band": [round(k["amt_low"] / 100, 1), round(k["amt_high"] / 100, 1)] if k.get("amt_low") and k.get("amt_high") else None,
        "amt_final": eok(final * offer_sh) if final and offer_sh else
        (round(to_num(re.sub(r"[^\d,]", "", d38.get("amount", ""))) / 100, 1) if final and to_num(re.sub(r"[^\d,]", "", d38.get("amount", ""))) else None),
        "mcap_band": [eok(lo * post), eok(hi * post)] if lo and post else None,
        "mcap_final": eok(final * post) if final and post else None,
        "inst_comp": d38.get("inst_comp") or "",
        "sub_comp": d38.get("sub_comp") or (m or {}).get("sub_comp", ""),
        "lockup": d38.get("lockup") or "",
        "bookbuilding": e.get("offer", {}).get("bookbuilding") or f.get("수요예측일정", ""),
        "subscription": e.get("offer", {}).get("subscription") or f.get("공모청약일정", ""),
        "listing": e.get("listing_date") or f.get("상장(예정)일", ""),
        "fin": d38.get("fin"),
        "fin_kind": {x: f[x] for x in ("매출액(수익)", "법인세차감 전계속사업이익", "순이익") if f.get(x)},
        "src_kind": k.get("url"), "src_38": d38.get("url"),
    }
    e["deal"] = deal


def company_news(e: dict, ns_sess):
    """네이버 뉴스 검색(최신순) → 기사 og:title/og:description 을 요약으로. 6시간 캐시."""
    from urllib.parse import quote
    from bs4 import BeautifulSoup
    ck = f"news:{e['name']}"
    c = KCACHE.get(ck)
    if c and time.time() - c.get("t", 0) < 6 * 3600:
        e["news"] = c["items"]
        return
    items = []
    try:
        q = quote(f"{e['name']} 상장")
        r = get(ns_sess, f"https://search.naver.com/search.naver?where=news&sort=1&query={q}", tries=1, timeout=15)
        links = []
        for a in BeautifulSoup(r.text, "lxml").select("a[href*='n.news.naver.com/mnews/article']"):
            h = a["href"].split("?")[0]
            if h not in links:
                links.append(h)
        for h in links[:6]:
            if len(items) >= 3:
                break
            try:
                rr = get(ns_sess, h, tries=1, timeout=12)
                sp = BeautifulSoup(rr.text, "lxml")
                og = lambda k: (sp.find("meta", property=k) or {}).get("content", "")  # noqa: E731
                title = clean(og("og:title"))
                if e["name"].replace("(주)", "")[:3] not in title + og("og:description"):
                    continue
                press = clean((sp.find("meta", attrs={"name": "twitter:creator"}) or {}).get("content", "")) or clean(og("og:article:author"))
                dt = sp.select_one("[data-date-time]")
                items.append({"title": title, "summary": clean(og("og:description"))[:160], "link": h,
                              "press": press, "at": (dt["data-date-time"][:16] if dt else "")})
                time.sleep(0.3)
            except Exception:  # noqa: BLE001
                continue
    except Exception:  # noqa: BLE001
        pass
    KCACHE[ck] = {"t": time.time(), "items": items}
    e["news"] = items


ACTIVE = ("공모진행", "상장예정", "예심승인", "스팩합병")


def enrich(e: dict, dart: Dart | None, corp_info: dict, st: Status, sched38: dict | None = None):
    kind_details(e)
    if sched38 is not None and ("공모" in e["kind"] or normname(e["name"]) in sched38):
        deal_info(e, sched38)
    for src, label in ((e.get("kind_review_detail"), "KIND 예비심사 상세 '주요제품'"), (e.get("kind_listing_detail"), "KIND 신규상장 상세 '주요제품'")):
        f = (src or {}).get("fields", {})
        if f.get("주요제품") and not e.get("products"):
            e["products"] = {"text": f["주요제품"], "source": label}
        if f.get("업종") and not e.get("industry"):
            e["industry"] = f["업종"]
    f = (e.get("kind_review_detail") or {}).get("fields", {})
    if f:
        snap = {k: f[k] for k in f if re.search(r"매출|이익|순이익|자기자본|자본금", k)}
        if snap:
            e["filing_snapshot"] = {"items": snap, "date": f.get("심사청구일", e.get("review_filed", "")),
                                    "source": "KIND 상장예비심사 상세(청구서 기재 최근 사업연도)", "url": e["kind_review_detail"].get("url")}
    key = normname(e["name"])
    ci = corp_info.get(key)
    if ci:
        e["stock_code"] = ci["code"]
        e["industry"] = e.get("industry") or ci["industry"]
        if ci["products"]:
            e["products"] = {"text": ci["products"], "source": "KIND 상장법인 목록 '주요제품'"}
        if ci["listed"] and not e.get("listing_date"):
            e["listing_date"] = ci["listed"]

    if not dart:
        e["notes"].append("DART API 키 미설정: 재무·주요제품·고객·용처는 DART 원문 링크로 확인 필요")
        return

    try:
        if not e.get("corp_code"):
            hit = dart.lookup(e["name"])
            if hit:
                e["corp_code"] = hit["corp_code"]
                e["stock_code"] = e.get("stock_code") or hit["stock_code"]
        cc = e.get("corp_code")
        if not cc:
            e["notes"].append("DART 고유번호 미확인(회사명 불일치 가능)")
            return
        if not e.get("dart_filings"):
            fl = dart.corp_filings(cc, "C001") + (dart.corp_filings(cc, "C004") if "스팩합병" in e["tags"] else [])
            e["dart_filings"] = [{"rcept_no": f["rcept_no"], "title": clean(f["report_nm"]),
                                  "date": f["rcept_dt"][:4] + "-" + f["rcept_dt"][4:6] + "-" + f["rcept_dt"][6:]} for f in fl]
        fl = sorted(e.get("dart_filings", []), key=lambda f: f["rcept_no"])
        e["dart_filings"] = fl
        if not fl:
            e["notes"].append("증권신고서 미제출(예비심사 단계) — 예비심사신청서는 비공개라 재무·고객·용처는 공시 후 반영")
        else:
            first, last = fl[0], fl[-1]
            # 최초 신고서 = '신청서 제출 당시' 실적, 최신 정정본 = 최근 실적·용처
            sec_first = dart.doc_sections(first["rcept_no"])
            sec_last = dart.doc_sections(last["rcept_no"]) if last["rcept_no"] != first["rcept_no"] else sec_first
            if sec_first.get("financial"):
                e["fin_filing"] = {**sec_first["financial"], "rcept_no": first["rcept_no"], "date": first["date"],
                                   "source": "증권신고서(최초) 원문 발췌 · 요약재무정보", "url": dart_view(first["rcept_no"])}
            if sec_last.get("financial") and last["rcept_no"] != first["rcept_no"]:
                e["fin_latest_filing"] = {**sec_last["financial"], "rcept_no": last["rcept_no"], "date": last["date"],
                                          "source": "증권신고서(최신 정정) 원문 발췌 · 요약재무정보", "url": dart_view(last["rcept_no"])}
            prod = sec_last.get("products") or sec_first.get("products")
            if prod:
                e["products_doc"] = {**prod, "source": "증권신고서 원문 발췌", "url": dart_view(last["rcept_no"])}
            cust = sec_last.get("customers") or sec_first.get("customers")
            if cust:
                e["customers"] = {"items": cust, "source": "증권신고서 원문 문장 발췌", "url": dart_view(last["rcept_no"])}
            sales = sec_last.get("sales")
            if sales:
                e["sales_doc"] = {**sales, "source": "증권신고서 원문 발췌", "url": dart_view(last["rcept_no"])}
            if sec_last.get("proceeds"):
                e["proceeds_doc"] = {**sec_last["proceeds"], "source": "증권신고서 원문 발췌", "url": dart_view(last["rcept_no"])}
            add_source(e, "DART 증권신고서", dart_view(last["rcept_no"]), last["date"])

            es = dart.estk(cc)
            if es:
                use = es.get("자금의사용목적") or []
                if use:
                    e["proceeds"] = {"items": [{"구분": clean(u.get("se")), "금액": to_num(u.get("amt"))} for u in use],
                                     "source": "OpenDART 증권신고서 주요정보(자금의 사용목적)", "url": dart_view(es.get("rcept_no"))}
                for g, mp in ESTK_KEYS.items():
                    if es.get(g):
                        e.setdefault("estk", {})[g] = [{mp.get(k, k): clean(v) for k, v in r.items() if k in mp} for r in es[g]]
                sec = (es.get("증권의종류") or [{}])[0]
                price = to_num(sec.get("slprc"))
                if price and not e.get("offer", {}).get("price"):
                    e.setdefault("offer", {})["price_dart"] = price
        if e.get("stock_code"):
            f = dart.fin_periodic(cc)
            if f:
                f["url"] = dart_view(f.get("rcept_no"))
                e["fin_3y"] = f
    except Exception as ex:  # noqa: BLE001
        e["notes"].append(f"DART 보강 실패: {clean(ex)[:120]}")


def naver_price(e: dict, s, st: Status):
    code = e.get("stock_code")
    if not code or not re.fullmatch(r"\d{6}|[0-9A-Z]{6}", code):
        return
    url = f"https://m.stock.naver.com/api/stock/{code}/basic"
    try:
        j = get(s, url, tries=2).json()
        close = to_num(j.get("closePrice"))
        offer = e.get("offer", {}).get("price") or e.get("offer", {}).get("price_dart")
        e["price"] = {
            "close": close, "pct_day": to_num(j.get("fluctuationsRatio")),
            "asof": clean(j.get("localTradedAt"))[:16].replace("T", " "),
            "status": clean(j.get("marketStatus")),
            "vs_offer": round((close / offer - 1) * 100, 2) if close and offer else None,
            "offer_basis": "KIND 공모가" if e.get("offer", {}).get("price") else ("DART 신고서 모집가액" if offer else ""),
            "source": "네이버 증권", "url": f"https://m.stock.naver.com/domestic/stock/{code}/total",
        }
    except Exception as ex:  # noqa: BLE001
        e["notes"].append(f"네이버 시세 조회 실패: {clean(ex)[:80]}")


STAGE_ORDER = ["상장완료", "상장예정", "공모진행", "스팩합병", "예심승인", "예심청구", "예심미승인", "예심철회"]


def finalize(e: dict) -> dict:
    stages = list(dict.fromkeys(e["stages"])) or ["기타"]
    e["stages"] = stages
    e["stage"] = next((s for s in STAGE_ORDER if s in stages), stages[0])
    e["tags"] = list(dict.fromkeys(e["tags"] + (["스팩"] if is_spac(e["name"]) else [])))
    e["key_date"] = e.get("listing_date") or (e.get("dart_filings") or [{}])[-1].get("date") or e.get("review_filed") or ""
    return e


def main():
    st = Status("ipo")
    KCACHE.update(load("kind_cache.json", {}) or {})
    book = Book()
    kind_ok = build_from_kind(book, st)
    corp_info = build_from_corplist(book, st)

    # KIND 신규상장 화면이 막힌 경우: 상장법인 목록의 상장일로 최근 1년 신규상장 대체
    if not any("상장완료" in e["stages"] for e in book.m.values()) and corp_info:
        cutoff = (now_kst().replace(year=now_kst().year - 1)).strftime("%Y-%m-%d")
        for k, ci in corp_info.items():
            if ci["listed"] and ci["listed"] >= cutoff:
                e = book.get(k)
                e["name"] = next((n for n in [e["name"]] if n != k), k)
                e["stages"].append("상장완료")
                e["listing_date"] = ci["listed"]
                e["notes"].append("KIND 신규상장 화면 수집 실패 → 상장법인 목록의 상장일 기준으로 대체(공모가 정보 없음)")
                add_source(e, "KIND 상장법인 목록", "https://kind.krx.co.kr/corpgeneral/corpList.do?method=loadInitPage")

    key = os.environ.get("DART_API_KEY", "").strip()
    dart = Dart(key, st) if key else None
    if dart:
        build_from_dart(book, dart, st)
    else:
        st.fail("OpenDART", "DART_API_KEY 미설정 — 저장소 Secrets 에 추가 필요")

    ents = list(book.m.values())
    ents.sort(key=lambda e: max([e.get("listing_date") or "", e.get("review_filed") or ""] +
                                [f["date"] for f in e.get("dart_filings", [])]), reverse=True)
    ns = session(referer="https://m.stock.naver.com/")
    newsess = session(referer="https://search.naver.com/")
    sched = {normname(x["name"]): x for x in ipo38.schedule(st)}
    for i, e in enumerate(ents):
        if i < MAX_ENRICH:
            enrich(e, dart, corp_info, st, sched)
        else:
            e["notes"].append("이번 회차 보강 대상 초과 — 다음 갱신 때 반영")
        if any(s in e["stages"] for s in ("상장완료", "상장예정")):
            naver_price(e, ns, st)
        recent = (e.get("listing_date") or "") >= (now_kst() - timedelta(days=30)).strftime("%Y-%m-%d") or \
            (e.get("review_filed") or "") >= (now_kst() - timedelta(days=30)).strftime("%Y-%m-%d")
        if i < 60 and (any(s in e["stages"] for s in ACTIVE) or recent):
            company_news(e, newsess)
    if dart:
        dart.flush()
    save("kind_cache.json", dict(list(KCACHE.items())[-500:]))
    for e in ents:
        e.pop("_kind_review_id", None)
        e.pop("_kind_listing_ids", None)
        e.pop("_kind_offer_id", None)
    ents = [finalize(e) for e in ents]
    priced = sum(1 for e in ents if e.get("price"))
    st.ok("네이버 증권 시세", f"{priced}개 종목")

    if not ents:
        prev = load("ipo.json")
        if prev and prev.get("items"):
            prev["fetch_failed_at"] = stamp()
            save("ipo.json", prev)
            write_status("ipo", st.dump())
            print("ipo: 전체 수집 실패 → 직전 데이터 유지")
            return
    counts = {}
    for e in ents:
        counts[e["stage"]] = counts.get(e["stage"], 0) + 1
    save("ipo.json", {"updated": stamp(), "kind_ok": kind_ok, "kind_stale": kind.STALE, "dart": bool(dart), "counts": counts, "items": ents})
    write_status("ipo", st.dump())
    print(f"ipo: {len(ents)} companies {counts}")


if __name__ == "__main__":
    main()
