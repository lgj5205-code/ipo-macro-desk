"""38커뮤니케이션 공모주 청약일정·상세: 확정공모가, 기관·청약 경쟁률, 의무보유확약, 연도별 실적.

- 목록: http://www.38.co.kr/html/fund/index.htm?o=k&page=N
- 상세: http://www.38.co.kr/html/fund/?o=v&no=ID
값이 비어 있으면(수요예측·청약 전) 빈 문자열로 둔다. 추정하지 않음.
"""
from __future__ import annotations

import re
import time

from bs4 import BeautifulSoup

from common import Status, clean, get, session, to_num

BASE = "http://www.38.co.kr"


def _rows(table):
    for tr in table.find_all("tr"):
        yield [clean(c.get_text(" ")) for c in tr.find_all(["th", "td"])]


def schedule(st: Status, pages: int = 3) -> list[dict]:
    s = session(referer=BASE + "/")
    out, seen = [], set()
    try:
        for p in range(1, pages + 1):
            r = get(s, f"{BASE}/html/fund/index.htm?o=k&page={p}")
            r.encoding = "euc-kr"
            soup = BeautifulSoup(r.text, "lxml")
            for t in soup.find_all("table"):
                if t.find("table"):
                    continue
                head = None
                for tr in t.find_all("tr"):
                    cells = [clean(c.get_text(" ")) for c in tr.find_all(["th", "td"])]
                    if cells and cells[0] == "종목명":
                        head = cells
                        continue
                    if not head or len(cells) < 5:
                        continue
                    a = tr.find("a", href=re.compile(r"o=v&no=\d+"))
                    if not a:
                        continue
                    no = re.search(r"no=(\d+)", a["href"]).group(1)
                    if no in seen:
                        continue
                    seen.add(no)
                    row = dict(zip(head, cells))
                    out.append({"name": clean(row.get("종목명")), "no": no, "sched": row.get("공모주일정", ""),
                                "final": row.get("확정공모가", ""), "band": row.get("희망공모가", ""),
                                "sub_comp": row.get("청약경쟁률", ""), "uw": row.get("주간사", "")})
        st.ok("38커뮤니케이션 공모주 청약일정", f"{len(out)}건 ({pages}페이지)", BASE + "/html/fund/index.htm?o=k")
    except Exception as e:  # noqa: BLE001
        st.fail("38커뮤니케이션 공모주 청약일정", e, BASE + "/html/fund/index.htm?o=k")
    return out


def _fin_table(soup) -> dict | None:
    """'매출액/영업이익/순이익' 행과 기간 헤더를 가진 표 (원 또는 백만원)."""
    best = None
    for t in soup.find_all("table"):
        if t.find("table"):
            continue
        rows = list(_rows(t))
        labels = [r[0] for r in rows if r]
        has = lambda k: any(l.startswith(k) for l in labels)  # noqa: E731
        if not (has("매출액") and has("영업이익") and any("순이익" in l for l in labels)):
            continue
        heads = [r for r in rows if r and (r[0].replace(" ", "") == "구분" or re.match(r"\d{4}\.\d{2}\.\d{2}", r[0]))]
        if not heads or not re.search(r"20\d\d", " ".join(heads[0])):
            continue
        periods = heads[0][1:]
        if len(heads) > 1 and re.match(r"\d{4}\.\d{2}\.\d{2}", heads[1][0]):
            periods = heads[1]  # 기간 종료일 행
        periods = [re.sub(r"[^\d.]", "", p)[:10] or p for p in periods]

        def pick(pred):
            r = next((r for r in rows if r and pred(r[0])), None)
            return [to_num(re.sub(r"[^\d.,()-]", "", v)) for v in r[1:len(periods) + 1]] if r else []

        sales = pick(lambda l: l.startswith("매출액"))
        op = pick(lambda l: l.startswith("영업이익"))
        ni = pick(lambda l: "당기순이익" in l) or pick(lambda l: l.startswith("순이익"))
        if not ni:
            continue
        big = max((abs(v) for v in sales + op + ni if v is not None), default=0)
        unit = "원" if big > 1e9 else "백만원"
        scale = 1e8 if unit == "원" else 1e2  # → 억원
        conv = lambda arr: [round(v / scale, 1) if v is not None else None for v in arr]  # noqa: E731
        cand = {"periods": periods, "sales": conv(sales), "op": conv(op), "ni": conv(ni), "unit": "억원",
                "basis": "증권신고서 기재 재무(38커뮤니케이션 정리)"}
        if best is None or ("당기순이익" in " ".join(labels)):
            best = cand
            if "당기순이익" in " ".join(labels):
                break
    if best:
        # 오래된 → 최신 순으로 정렬
        order = sorted(range(len(best["periods"])), key=lambda i: best["periods"][i])
        for k in ("periods", "sales", "op", "ni"):
            best[k] = [best[k][i] for i in order if i < len(best[k])]
    return best


def detail(no: str) -> dict:
    s = session(referer=BASE + "/html/fund/index.htm?o=k")
    url = f"{BASE}/html/fund/?o=v&no={no}"
    r = get(s, url, tries=2)
    r.encoding = "euc-kr"
    soup = BeautifulSoup(r.text, "lxml")
    kv = {}
    for t in soup.find_all("table"):
        if t.find("table"):
            continue
        for cells in _rows(t):
            for i in range(0, len(cells) - 1, 2):
                k, v = cells[i], cells[i + 1]
                if k and k not in kv and len(k) < 20:
                    kv[k] = v
    res = {
        "url": url,
        "industry": kv.get("업종", ""),
        "band": kv.get("희망공모가액", ""),
        "final": kv.get("확정공모가", ""),
        "amount": kv.get("공모금액", ""),
        "inst_comp": kv.get("기관경쟁률", ""),
        "sub_comp": kv.get("청약경쟁률", ""),
        "lockup": kv.get("의무보유확약", ""),
        "listing": kv.get("신규상장일", ""),
        "fin": _fin_table(soup),
    }
    time.sleep(0.4)
    return res
