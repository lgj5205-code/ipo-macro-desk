"""브리핑: 국내외 지수·금리·환율·원자재 스냅샷.

소스
- 네이버 증권 모바일 API (KOSPI/KOSDAQ/KOSPI200)
- Yahoo Finance chart API (해외지수, 환율, 미 국채, 원자재, VIX)
- 네이버 금융 시장지표 (국고채 3년, 회사채 AA- 3년, CD 91일) — ECOS_API_KEY 가 있으면 한국은행 ECOS 우선
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta

from bs4 import BeautifulSoup

from common import KST, Status, clean, get, now_kst, save, session, stamp, to_num, write_status

NAVER_IDX = [("KOSPI", "코스피"), ("KOSDAQ", "코스닥"), ("KPI200", "코스피200")]

YAHOO = [
    # (symbol, 이름, 그룹, 단위)
    ("^GSPC", "S&P 500", "해외 증시", ""),
    ("^IXIC", "나스닥 종합", "해외 증시", ""),
    ("^DJI", "다우존스", "해외 증시", ""),
    ("^N225", "닛케이225", "해외 증시", ""),
    ("^HSI", "항셍", "해외 증시", ""),
    ("000001.SS", "상해종합", "해외 증시", ""),
    ("^VIX", "VIX", "변동성", ""),
    ("KRW=X", "USD/KRW", "환율", "원"),
    ("JPYKRW=X", "JPY/KRW (1엔)", "환율", "원"),
    ("EURKRW=X", "EUR/KRW", "환율", "원"),
    ("DX-Y.NYB", "달러인덱스", "환율", ""),
    ("^IRX", "미 국채 3개월", "금리", "%"),
    ("^FVX", "미 국채 5년", "금리", "%"),
    ("^TNX", "미 국채 10년", "금리", "%"),
    ("^TYX", "미 국채 30년", "금리", "%"),
    ("CL=F", "WTI", "원자재", "$"),
    ("BZ=F", "브렌트", "원자재", "$"),
    ("GC=F", "금", "원자재", "$"),
    ("HG=F", "구리", "원자재", "$"),
    ("BTC-USD", "비트코인", "가상자산", "$"),
]

NAVER_RATES = [
    ("IRR_GOVT03Y", "국고채 3년"),
    ("IRR_CORP03Y", "회사채 AA- 3년"),
    ("IRR_CD91", "CD 91일"),
    ("IRR_CALL", "콜금리"),
]

# ECOS 통계코드 (한국은행 시장금리 일별 817Y002)
ECOS_RATES = [
    ("817Y002", "010200000", "국고채 3년"),
    ("817Y002", "010210000", "국고채 10년"),
    ("817Y002", "010300000", "회사채 AA- 3년"),
    ("817Y002", "010502000", "CD 91일"),
    ("722Y001", "0101000", "한국은행 기준금리"),
]


def naver_index(s, st: Status) -> list[dict]:
    out = []
    for code, name in NAVER_IDX:
        url = f"https://m.stock.naver.com/api/index/{code}/basic"
        try:
            j = get(s, url).json()
            out.append({
                "name": name, "group": "국내 증시",
                "value": to_num(j.get("closePrice")),
                "chg": to_num(j.get("compareToPreviousClosePrice")),
                "pct": to_num(j.get("fluctuationsRatio")),
                "asof": clean(j.get("localTradedAt"))[:16].replace("T", " "),
                "market": clean(j.get("marketStatus")),
                "source": "네이버 증권", "url": f"https://m.stock.naver.com/domestic/index/{code}/total",
                "spark": naver_spark(s, code),
            })
        except Exception as e:  # noqa: BLE001
            st.fail(f"네이버 지수 {name}", e, url)
    if out:
        st.ok("네이버 증권 지수", f"{len(out)}건")
    return out


def naver_spark(s, code: str) -> list[float]:
    try:
        url = f"https://m.stock.naver.com/api/index/{code}/price?pageSize=30&page=1"
        rows = get(s, url, tries=1).json()
        vals = [to_num(r.get("closePrice")) for r in rows]
        return [v for v in reversed(vals) if v is not None]
    except Exception:  # noqa: BLE001
        return []


def yahoo(s, st: Status) -> list[dict]:
    out = []
    fails = 0
    for sym, name, group, unit in YAHOO:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=1mo&interval=1d"
        try:
            j = get(s, url, tries=2).json()
            res = j["chart"]["result"][0]
            meta = res["meta"]
            closes = [c for c in res["indicators"]["quote"][0]["close"] if c is not None]
            price = meta.get("regularMarketPrice")
            prev = meta.get("previousClose") or (closes[-2] if len(closes) > 1 else meta.get("chartPreviousClose"))
            chg = price - prev if price is not None and prev else None
            ts = meta.get("regularMarketTime")
            asof = datetime.fromtimestamp(ts, KST).strftime("%Y-%m-%d %H:%M KST") if ts else ""
            out.append({
                "name": name, "group": group, "unit": unit,
                "value": round(price, 4) if price is not None else None,
                "chg": round(chg, 4) if chg is not None else None,
                "pct": round(chg / prev * 100, 2) if chg is not None and prev else None,
                "asof": asof, "source": "Yahoo Finance",
                "url": f"https://finance.yahoo.com/quote/{sym}",
                "spark": [round(c, 4) for c in closes[-30:]],
            })
        except Exception as e:  # noqa: BLE001
            fails += 1
            st.fail(f"Yahoo {name}", e, url)
    if out:
        st.ok("Yahoo Finance", f"{len(out)}건 / 실패 {fails}건")
    return out


def ecos(s, st: Status, key: str) -> list[dict]:
    out = []
    end = now_kst()
    start = end - timedelta(days=60)
    for stat, item, name in ECOS_RATES:
        cycle = "D"
        sd, ed = start.strftime("%Y%m%d"), end.strftime("%Y%m%d")
        url = (f"https://ecos.bok.or.kr/api/StatisticSearch/{key}/json/kr/1/100/"
               f"{stat}/{cycle}/{sd}/{ed}/{item}")
        try:
            rows = get(s, url).json()["StatisticSearch"]["row"]
            vals = [(r["TIME"], to_num(r["DATA_VALUE"])) for r in rows if to_num(r["DATA_VALUE"]) is not None]
            last_t, last_v = vals[-1]
            prev_v = vals[-2][1] if len(vals) > 1 else None
            out.append({
                "name": name, "group": "국내 금리", "unit": "%", "value": last_v,
                "chg": round((last_v - prev_v) * 100, 1) if prev_v is not None else None,
                "chg_unit": "bp", "pct": None,
                "asof": f"{last_t[:4]}-{last_t[4:6]}-{last_t[6:]}",
                "source": "한국은행 ECOS", "url": "https://ecos.bok.or.kr/",
                "spark": [v for _, v in vals[-30:]],
            })
        except Exception as e:  # noqa: BLE001
            st.fail(f"ECOS {name}", e, "https://ecos.bok.or.kr/")
    if out:
        st.ok("한국은행 ECOS", f"{len(out)}건")
    return out


def naver_rates(s, st: Status) -> list[dict]:
    out = []
    for code, name in NAVER_RATES:
        url = f"https://finance.naver.com/marketindex/interestDailyQuote.naver?marketindexCd={code}&page=1"
        try:
            r = get(s, url)
            r.encoding = "euc-kr"
            soup = BeautifulSoup(r.text, "lxml")
            rows = []
            for tr in soup.select("table tbody tr"):
                tds = [clean(td.get_text()) for td in tr.find_all("td")]
                if len(tds) >= 2 and to_num(tds[1]) is not None:
                    rows.append((tds[0], to_num(tds[1])))
            if not rows:
                raise RuntimeError("표 파싱 실패")
            (d0, v0) = rows[0]
            v1 = rows[1][1] if len(rows) > 1 else None
            out.append({
                "name": name, "group": "국내 금리", "unit": "%", "value": v0,
                "chg": round((v0 - v1) * 100, 1) if v1 is not None else None, "chg_unit": "bp",
                "pct": None, "asof": d0.replace(".", "-"),
                "source": "네이버 금융(금융투자협회 고시 기반)",
                "url": f"https://finance.naver.com/marketindex/interestDetail.naver?marketindexCd={code}",
                "spark": [v for _, v in reversed(rows)],
            })
        except Exception as e:  # noqa: BLE001
            st.fail(f"네이버 금리 {name}", e, url)
    if out:
        st.ok("네이버 금융 금리", f"{len(out)}건")
    return out


def main():
    st = Status("market")
    s = session()
    items = []
    items += naver_index(s, st)
    key = os.environ.get("ECOS_API_KEY", "").strip()
    rates = ecos(s, st, key) if key else []
    if not rates:
        if not key:
            st.fail("한국은행 ECOS", "ECOS_API_KEY 미설정 → 네이버 금융 금리로 대체")
        rates = naver_rates(s, st)
    items += rates
    items += yahoo(session(), st)
    save("market.json", {"updated": stamp(), "items": items})
    write_status("market", st.dump())
    print(f"market: {len(items)} items")


if __name__ == "__main__":
    main()
