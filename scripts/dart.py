"""OpenDART 연동: 증권신고서(지분증권/합병) 목록, 주요정보(estkRs), 원문 섹션 추출, 정기보고서 재무.

DART_API_KEY 환경변수 필요 (https://opendart.fss.or.kr 무료 발급).
원문에서 추출한 표·문장은 가공 없이 그대로 보여주고 '증권신고서 원문 발췌' 로 표기한다.
"""
from __future__ import annotations

import io
import re
import zipfile
from datetime import timedelta

from bs4 import BeautifulSoup

from common import Status, clean, get, load, now_kst, save, session, to_num

API = "https://opendart.fss.or.kr/api"
VIEW = "https://dart.fss.or.kr/dsaf001/main.do?rcpNo="


class Dart:
    def __init__(self, key: str, st: Status):
        self.key = key
        self.st = st
        self.s = session()
        self.cache = load("dart_cache.json", {}) or {}
        self._corp = None

    # ---------- 기본 ----------
    def _get(self, ep: str, **params):
        params["crtfc_key"] = self.key
        r = get(self.s, f"{API}/{ep}", params=params, timeout=40)
        return r

    def corp_map(self) -> dict:
        """회사명(정규화) → {corp_code, stock_code, name}."""
        if self._corp is not None:
            return self._corp
        r = self._get("corpCode.xml")
        z = zipfile.ZipFile(io.BytesIO(r.content))
        xml = z.read(z.namelist()[0]).decode("utf-8")
        soup = BeautifulSoup(xml, "xml")
        m = {}
        for li in soup.find_all("list"):
            name = clean(li.corp_name.text)
            m.setdefault(normname(name), []).append({
                "corp_code": clean(li.corp_code.text),
                "stock_code": clean(li.stock_code.text),
                "name": name,
                "modify": clean(li.modify_date.text),
            })
        for k in m:
            m[k].sort(key=lambda x: (bool(x["stock_code"]), x["modify"]), reverse=True)
        self._corp = m
        self.st.ok("OpenDART 고유번호", f"{len(m)}개 회사명")
        return m

    def lookup(self, name: str) -> dict | None:
        cands = self.corp_map().get(normname(name))
        return cands[0] if cands else None

    # ---------- 공시 목록 ----------
    def filings(self, detail_ty: str, days: int = 365) -> list[dict]:
        out = []
        end = now_kst()
        while days > 0:
            span = min(days, 89)
            bgn = end - timedelta(days=span)
            page = 1
            while True:
                j = self._get("list.json", bgn_de=bgn.strftime("%Y%m%d"), end_de=end.strftime("%Y%m%d"),
                              pblntf_detail_ty=detail_ty, page_no=page, page_count=100).json()
                if j.get("status") not in ("000", "013"):
                    raise RuntimeError(f"DART list {j.get('status')} {j.get('message')}")
                out += j.get("list", []) or []
                if page >= int(j.get("total_page") or 1):
                    break
                page += 1
            end = bgn - timedelta(days=1)
            days -= span + 1
        return out

    def corp_filings(self, corp_code: str, detail_ty: str, days: int = 730) -> list[dict]:
        bgn = (now_kst() - timedelta(days=days)).strftime("%Y%m%d")
        j = self._get("list.json", corp_code=corp_code, bgn_de=bgn, pblntf_detail_ty=detail_ty,
                      page_count=100).json()
        return j.get("list", []) or []

    # ---------- 증권신고서 주요정보 ----------
    def estk(self, corp_code: str, days: int = 730) -> dict:
        bgn = (now_kst() - timedelta(days=days)).strftime("%Y%m%d")
        j = self._get("estkRs.json", corp_code=corp_code, bgn_de=bgn,
                      end_de=now_kst().strftime("%Y%m%d")).json()
        if j.get("status") != "000":
            return {}
        groups = {}
        for g in j.get("group", []) or []:
            groups[clean(g.get("title"))] = g.get("list", []) or []
        # 최신 접수번호 기준으로 필터
        rcpts = sorted({r.get("rcept_no") for lst in groups.values() for r in lst if r.get("rcept_no")})
        latest = rcpts[-1] if rcpts else None
        res = {"rcept_no": latest}
        for title, lst in groups.items():
            res[title] = [r for r in lst if r.get("rcept_no") == latest] if latest else lst
        return res

    # ---------- 원문 섹션 ----------
    def doc_sections(self, rcept_no: str) -> dict:
        ck = f"doc:{rcept_no}"
        if ck in self.cache:
            return self.cache[ck]
        r = self._get("document.xml", rcept_no=rcept_no)
        z = zipfile.ZipFile(io.BytesIO(r.content))
        names = z.namelist()
        main = next((n for n in names if n.startswith(rcept_no) and n.count("_") == 0), None) or \
            max(names, key=lambda n: z.getinfo(n).file_size)
        raw = z.read(main)
        for enc in ("utf-8", "euc-kr", "cp949"):
            try:
                xml = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        res = extract_sections(xml)
        self.cache[ck] = res
        return res

    # ---------- 정기보고서 재무(상장사) ----------
    def fin_periodic(self, corp_code: str) -> dict | None:
        y = now_kst().year
        for year, rc, label in [(y - 1, "11011", "사업보고서"), (y - 2, "11011", "사업보고서")]:
            ck = f"fin:{corp_code}:{year}:{rc}"
            if ck in self.cache:
                return self.cache[ck] or None
            j = self._get("fnlttSinglAcnt.json", corp_code=corp_code, bsns_year=year, reprt_code=rc).json()
            if j.get("status") != "000":
                continue
            rows = j.get("list", [])
            pick = [r for r in rows if r.get("fs_div") == "CFS"] or [r for r in rows if r.get("fs_div") == "OFS"]
            want = ["매출액", "영업이익", "당기순이익", "자산총계", "부채총계", "자본총계"]
            table = {}
            for r in pick:
                nm = clean(r.get("account_nm"))
                for w in want:
                    if nm.startswith(w) and w not in table:
                        table[w] = [to_num(r.get("bfefrmtrm_amount")), to_num(r.get("frmtrm_amount")),
                                    to_num(r.get("thstrm_amount"))]
            if not table:
                continue
            res = {
                "basis": f"{year}년 {label} ({'연결' if pick and pick[0].get('fs_div') == 'CFS' else '별도'})",
                "years": [str(year - 2), str(year - 1), str(year)],
                "unit": "원",
                "rows": [{"account": k, "values": table[k]} for k in want if k in table],
                "rcept_no": pick[0].get("rcept_no"),
                "source": "OpenDART 단일회사 주요계정",
            }
            self.cache[ck] = res
            return res
        return None

    def flush(self):
        # 캐시가 지나치게 커지지 않도록 최근 400개만 유지
        if len(self.cache) > 400:
            self.cache = dict(list(self.cache.items())[-400:])
        save("dart_cache.json", self.cache)


# ---------- 유틸 ----------

def normname(n: str) -> str:
    n = re.sub(r"\(주\)|㈜|주식회사|\(유\)|\s|\.|,", "", n or "")
    n = re.sub(r"\(.*?\)", "", n)
    return n.lower()


SEC_RULES = {
    "products": [r"주요\s*제품", r"주요\s*서비스", r"제품.*서비스", r"사업의\s*개요"],
    "financial": [r"요약\s*재무\s*정보", r"요약\s*연결\s*재무", r"요약\s*재무제표"],
    "sales": [r"매출\s*(및|과)?\s*수주", r"매출\s*실적", r"판매\s*경로", r"주요\s*(고객|매출처|거래처)"],
    "proceeds": [r"자금의\s*사용\s*목적", r"자금\s*사용\s*계획"],
    "risk": [r"사업\s*위험", r"투자\s*위험\s*요소"],
}

CUSTOMER_PAT = re.compile(r"[^.。]*?(주요\s*(고객|매출처|거래처|고객사)|매출\s*비중)[^.。]*[.。]")


def table_rows(t, max_rows=16, max_cols=8) -> list[list[str]]:
    rows = []
    for tr in t.find_all("tr"):
        cells = [clean(c.get_text(" ")) for c in tr.find_all(["td", "th", "te", "tu"])]
        if not any(cells):
            continue
        rows.append(cells[:max_cols])
        if len(rows) >= max_rows:
            break
    return rows


def extract_sections(xml: str) -> dict:
    soup = BeautifulSoup(xml, "lxml")
    secs = soup.find_all(re.compile(r"^section-\d$"))
    found: dict = {}
    for sec in secs:
        title_tag = sec.find("title")
        title = clean(title_tag.get_text()) if title_tag else ""
        for key, pats in SEC_RULES.items():
            if key in found:
                continue
            if any(re.search(p, title) for p in pats):
                tables = [table_rows(t) for t in sec.find_all("table")]
                tables = [t for t in tables if len(t) >= 2][:2]
                paras = [clean(p.get_text(" ")) for p in sec.find_all("p")]
                paras = [p for p in paras if len(p) > 25][:3]
                found[key] = {"title": title, "tables": tables, "text": [p[:400] for p in paras]}
    # 주요 고객/매출처 문장 전수 검색
    text = clean(soup.get_text(" "))
    cust = []
    for m in CUSTOMER_PAT.finditer(text):
        sent = clean(m.group(0))
        if 20 < len(sent) < 320 and sent not in cust:
            cust.append(sent)
        if len(cust) >= 4:
            break
    found["customers"] = cust
    return found


def dart_view(rcept_no: str | None) -> str:
    return VIEW + rcept_no if rcept_no else "https://dart.fss.or.kr/"
