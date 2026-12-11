"""뉴스: 브리핑(경제·증시·부동산·자본시장) + 규제/가이드라인(기술평가·IPO·상장).

소스
- Google 뉴스 RSS (한국어, 키워드 검색)
- 금융위원회 보도자료 RSS, 금융감독원 보도자료 목록 (키워드 필터)
- (선택) ANTHROPIC_API_KEY 가 있으면 섹션별 3줄 요약 생성 — 화면에 'AI 요약' 으로 표기
"""
from __future__ import annotations

import email.utils
import hashlib
import os
import re
from datetime import timedelta
from urllib.parse import quote

from bs4 import BeautifulSoup

from common import KST, Status, clean, get, load, now_kst, save, session, stamp, write_status

PER_BRIEF = 18
BRIEF_TOPICS = {
    "market": ("증시", ["코스피 마감", "코스닥 마감", "외국인 순매수 코스피", "뉴욕증시 마감"]),
    "macro": ("경제·매크로", ["한국은행 기준금리", "소비자물가 OR 수출입동향 OR 경상수지", "미 연준 OR FOMC 금리", "환율 원달러"]),
    "realestate": ("부동산", ["아파트 매매가격 한국부동산원", "부동산 대책 국토교통부", "주택담보대출 금리 가계대출", "PF 부동산 리스크"]),
    "capital": ("IB·자본시장", ["IPO 수요예측", "공모주 청약 경쟁률", "회사채 수요예측", "유상증자 OR 블록딜 OR 메자닌"]),
}

REG_TOPICS = {
    "tech": ("기술평가·기술특례", ["기술특례상장 가이드라인", "기술평가 전문평가기관 거래소", "기술특례상장 제도 개선", "성장성 추천 특례상장"]),
    "ipo": ("IPO 제도·공모", ["IPO 제도 개선 금융위", "수요예측 의무보유확약 금감원", "증권신고서 정정 요구 금감원", "공모가 산정 주관사 책임"]),
    "listing": ("상장심사·상장규정", ["상장예비심사 거래소 규정 개정", "코스닥 상장심사 기준", "상장폐지 요건 개선", "상장규정 시행세칙 개정"]),
    "supervision": ("감독·제재", ["금감원 증권신고서 심사", "IPO 주관사 제재", "회계감리 상장 예정 기업", "파두 사태 OR 뻥튀기 상장"]),
}

REG_KEYWORDS = re.compile(
    r"기술특례|기술평가|상장|IPO|공모|증권신고서|수요예측|주관사|코스닥|코넥스|스팩|SPAC|의무보유|예비심사|상장폐지|투자설명서"
)
# 당국 보도자료는 범위를 넓혀 자본시장 전반 포함
OFFICIAL_KEYWORDS = re.compile(REG_KEYWORDS.pattern + r"|자본시장|증권|공시|회계(?!연도)|감리|밸류업|거래소|발행시장|기업금융|IB|모험자본|벤처")

MAX_AGE_DAYS = {"brief": 3, "reg": 45}


def gnews(s, q: str, days: int) -> list[dict]:
    url = f"https://news.google.com/rss/search?q={quote(q + f' when:{days}d')}&hl=ko&gl=KR&ceid=KR:ko"
    r = get(s, url)
    soup = BeautifulSoup(r.content, "xml")
    out = []
    for it in soup.find_all("item")[:15]:
        title = clean(it.title.text if it.title else "")
        src = clean(it.source.text if it.source else "")
        if src and title.endswith(f" - {src}"):
            title = title[: -len(src) - 3]
        pub = it.pubDate.text if it.pubDate else ""
        try:
            dt = email.utils.parsedate_to_datetime(pub).astimezone(KST)
        except Exception:  # noqa: BLE001
            dt = None
        out.append({
            "title": title, "press": src or "Google 뉴스", "link": clean(it.link.text if it.link else ""),
            "at": dt.strftime("%Y-%m-%d %H:%M") if dt else "", "ts": dt.timestamp() if dt else 0,
            "via": "Google 뉴스 RSS",
        })
    return out


def norm(t: str) -> str:
    return re.sub(r"[^가-힣A-Za-z0-9]", "", t)[:28]


def collect(s, topics: dict, days: int, st: Status, per: int, must: re.Pattern | None = None) -> dict:
    res = {}
    for key, (label, queries) in topics.items():
        seen, items = set(), []
        for q in queries:
            try:
                for n in gnews(s, q, days):
                    k = norm(n["title"])
                    if must is not None and not must.search(n["title"]):
                        continue
                    if k in seen:
                        continue
                    seen.add(k)
                    n["query"] = q
                    items.append(n)
            except Exception as e:  # noqa: BLE001
                st.fail(f"Google 뉴스 '{q}'", e)
        items.sort(key=lambda x: x["ts"], reverse=True)
        res[key] = {"label": label, "items": items[:per]}
        st.ok(f"Google 뉴스 · {label}", f"{len(items[:per])}건")
    return res


def fsc_press(s, st: Status) -> list[dict]:
    base = "https://www.fsc.go.kr"
    url = f"{base}/no010101"
    out, seen, scanned = [], set(), 0
    try:
        for page in range(1, 6):
            r = get(s, f"{url}?curPage={page}")
            soup = BeautifulSoup(r.text, "lxml")
            for a in soup.select("a[href*='/no010101/']"):
                href = a.get("href", "").split("?")[0]
                title = clean(re.sub(r"\.?\s*금일 등록된 게시글|새 게시글|N$", "", clean(a.get_text(" "))))
                if len(title) < 8 or href in seen:
                    continue
                seen.add(href)
                scanned += 1
                if not OFFICIAL_KEYWORDS.search(title):
                    continue
                box = a.find_parent(["li", "tr"]) or a.parent
                txt = box.get_text(" ") if box else ""
                m = re.search(r"(\d{4})[-.](\d{2})[-.](\d{2})", txt)
                att = box.find("a", href=re.compile("getFile")) if box else None
                at = f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else ""
                if not at and att:
                    m2 = re.match(r"\(?(\d{2})(\d{2})(\d{2})", clean(att.get_text()))
                    at = f"20{m2.group(1)}-{m2.group(2)}-{m2.group(3)}" if m2 else ""
                out.append({"title": title.replace("> >", "›"), "press": "금융위원회", "link": base + href,
                            "at": at, "via": "금융위원회 보도자료"})
        st.ok("금융위원회 보도자료", f"{scanned}건 중 자본시장 관련 {len(out)}건 (최근 5페이지)", url)
    except Exception as e:  # noqa: BLE001
        st.fail("금융위원회 보도자료", e, url)
    return out


def fss_press(s, st: Status) -> list[dict]:
    base = "https://www.fss.or.kr"
    url = f"{base}/fss/bbs/B0000188/list.do?menuNo=200218"
    out, seen, scanned = [], set(), 0
    try:
        for page in range(1, 4):
            r = get(s, f"{url}&pageIndex={page}")
            soup = BeautifulSoup(r.text, "lxml")
            for a in soup.select("a[href*='B0000188/view.do']"):
                href = a.get("href", "")
                title = clean(a.get_text(" "))
                if len(title) < 6 or href in seen:
                    continue
                seen.add(href)
                scanned += 1
                if not OFFICIAL_KEYWORDS.search(title):
                    continue
                tr = a.find_parent("tr")
                tds = [clean(td.get_text()) for td in tr.find_all("td")] if tr else []
                date = next((t for t in tds if re.match(r"\d{4}[-.]\d{2}[-.]\d{2}", t)), "")
                link = href if href.startswith("http") else base + (href if href.startswith("/") else "/fss/bbs/B0000188/" + href)
                out.append({"title": title, "press": "금융감독원", "link": link, "at": date.replace(".", "-"),
                            "via": "금융감독원 보도자료"})
        if scanned == 0:
            raise RuntimeError("목록 링크를 찾지 못함(화면 구조 변경 가능)")
        st.ok("금융감독원 보도자료", f"{scanned}건 중 자본시장 관련 {len(out)}건 (최근 3페이지)", url)
    except Exception as e:  # noqa: BLE001
        st.fail("금융감독원 보도자료", e, url)
    return out


def ai_digest(sections: dict, purpose: str, st: Status) -> dict:
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        return {}
    import requests

    out = {}
    model = os.environ.get("SUMMARY_MODEL", "claude-haiku-5-5")
    for k, sec in sections.items():
        heads = "\n".join(f"- [{n['press']}] {n['title']}" for n in sec["items"][:20])
        if not heads:
            continue
        prompt = (
            f"다음은 '{sec['label']}' 관련 최근 한국어 뉴스 헤드라인이다({purpose}). "
            "IB·증권사 실무자를 위해 핵심 흐름을 3개 이내 불릿으로 요약하라. "
            "헤드라인에 없는 수치나 사실을 추가하지 말고, 투자 권유·전망 표현은 쓰지 마라. "
            "각 불릿은 60자 이내, 불릿 기호 없이 줄바꿈으로만 구분.\n\n" + heads
        )
        try:
            r = requests.post(
                "https://api.anthropic.com/v1/messages",
                headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                json={"model": model, "max_tokens": 400, "messages": [{"role": "user", "content": prompt}]},
                timeout=60,
            )
            r.raise_for_status()
            text = "".join(b.get("text", "") for b in r.json().get("content", []))
            out[k] = [clean(x.lstrip("-•· ")) for x in text.splitlines() if clean(x)][:3]
        except Exception as e:  # noqa: BLE001
            st.fail(f"AI 요약 · {sec['label']}", e)
    if out:
        st.ok("AI 요약 (Anthropic API)", f"{len(out)}개 섹션, 헤드라인 기반")
    return out


STOP = set("""
단독 종합 속보 사설 칼럼 인터뷰 포토 영상 오늘 내일 어제 올해 내년 지난해 이번 이번주 관련 대한 위해 통해 따른 위한
확보 부담 리스크 강화 완화 영향 가능성 전망 우려 기대 분석 확대 감소 증가 상승 하락 강세 약세 마감 출발 개장 기록 발표 공개 추진 검토 예정 결정 시장 국내 해외
기업 정부 업계 투자 투자자 금융 경제 증시 주가 주식 지수 최대 최고 최저 역대 가운데 이후 이전 만에 대비 수준 상황 문제 필요
""".split())


def keyword_digest(sections: dict, top: int = 4) -> dict:
    """AI 키가 없을 때: 섹션별 헤드라인에서 반복 등장 키워드를 뽑아 대표 기사와 묶는다(사실 생성 없음)."""
    from collections import Counter

    out = {}
    for k, sec in sections.items():
        items = sec["items"]
        cnt: Counter = Counter()
        for n in items:
            toks = set(re.findall(r"[가-힣A-Za-z0-9·]{2,}", re.sub(r"\[.*?\]|\(.*?\)", " ", n["title"])))
            toks = {re.sub(r"(은|는|이|가|을|를|의|에|도|로|과|와|서|에서|으로)$", "", t) for t in toks}
            cnt.update(t for t in toks if len(t) >= 2 and t not in STOP and not t.isdigit())
        used, res = set(), []
        for kw, c in cnt.most_common(12):
            if c < 2:
                break
            rel = [n for n in items if kw in n["title"] and n["link"] not in used]
            if not rel:
                continue
            lead = rel[0]
            used.update(n["link"] for n in rel)
            res.append({"kw": kw, "count": c, "title": lead["title"], "press": lead["press"],
                        "link": lead["link"], "at": lead["at"],
                        "related": [{"title": n["title"], "press": n["press"], "link": n["link"], "at": n["at"]}
                                    for n in rel[1:6]]})
            if len(res) >= top:
                break
        out[k] = res
    return out


def timeline(*groups: dict, limit: int = 40) -> list[dict]:
    seen, out = set(), []
    for g in groups:
        for k, sec in g.items():
            for n in sec["items"]:
                key = norm(n["title"])
                if key in seen:
                    continue
                seen.add(key)
                out.append({**n, "section": sec["label"]})
    out.sort(key=lambda x: x.get("ts", 0), reverse=True)
    return out[:limit]


NOISE = re.compile(r"^\s*[\[〔(](알립니다|게시판|인사|부고|모집|공지|사고|포토|사진|영상)[\]〕)]")
NAVER_NEWS = {"main": "주요뉴스", "flash": "실시간 속보", "rank": "많이 본 뉴스"}


def naver_stock_news(s, st: Status) -> dict:
    out = {}
    for key, label in NAVER_NEWS.items():
        cat = {"main": "mainnews", "flash": "flashnews", "rank": "ranknews"}[key]
        url = f"https://m.stock.naver.com/front-api/news/category?category={cat}&page=1&pageSize=30"
        try:
            j = get(s, url).json()
            items = []
            for r in j.get("result") or []:
                if NOISE.search(clean(r.get("titleFull") or r.get("title"))):
                    continue
                dt = clean(r.get("datetime"))
                at = f"{dt[:4]}-{dt[4:6]}-{dt[6:8]} {dt[8:10]}:{dt[10:12]}" if len(dt) >= 12 else ""
                try:
                    from datetime import datetime as _dt
                    ts = _dt.strptime(dt[:14], "%Y%m%d%H%M%S").replace(tzinfo=KST).timestamp()
                except Exception:  # noqa: BLE001
                    ts = 0
                items.append({
                    "title": clean(r.get("titleFull") or r.get("title")),
                    "lead": clean(r.get("body"))[:220],
                    "press": clean(r.get("officeName")),
                    "link": f"https://n.news.naver.com/mnews/article/{r.get('officeId')}/{r.get('articleId')}",
                    "at": at, "ts": ts,
                })
            out[key] = {"label": f"네이버 증권 {label}", "items": items}
            st.ok(f"네이버 증권 {label}", f"{len(items)}건", "https://m.stock.naver.com/news")
        except Exception as e:  # noqa: BLE001
            st.fail(f"네이버 증권 {label}", e, url)
    return out


def google_top(s, st: Status, topic: str = "BUSINESS") -> dict:
    """Google 뉴스 비즈니스 톱스토리: 다수 언론 동시 보도를 묶은 클러스터(관련 기사 포함)."""
    url = f"https://news.google.com/rss/headlines/section/topic/{topic}?hl=ko&gl=KR&ceid=KR:ko"
    try:
        r = get(s, url)
        soup = BeautifulSoup(r.content, "xml")
        items = []
        for it in soup.find_all("item")[:30]:
            title = clean(it.title.text if it.title else "")
            if NOISE.search(title):
                continue
            src = clean(it.source.text if it.source else "")
            if src and title.endswith(f" - {src}"):
                title = title[: -len(src) - 3]
            try:
                dt = email.utils.parsedate_to_datetime(it.pubDate.text).astimezone(KST)
            except Exception:  # noqa: BLE001
                dt = None
            rel = []
            desc = BeautifulSoup(it.description.text if it.description else "", "lxml")
            for li in desc.find_all("li"):
                a = li.find("a")
                f = li.find("font")
                if not a:
                    continue
                t = clean(a.get_text())
                if norm(t) == norm(title):
                    continue
                rel.append({"title": t, "press": clean(f.get_text()) if f else "", "link": a.get("href", "")})
            items.append({"title": title, "press": src, "link": clean(it.link.text if it.link else ""),
                          "at": dt.strftime("%Y-%m-%d %H:%M") if dt else "", "ts": dt.timestamp() if dt else 0,
                          "related": rel[:6], "cluster": len(rel) + 1})
        st.ok("Google 뉴스 비즈니스 톱뉴스", f"{len(items)}건", "https://news.google.com/topics/CAAqJggKIiBDQkFTRWdvSUwyMHZNRGx6TVdZU0FtdHZHZ0pMVWlnQVAB?hl=ko&gl=KR&ceid=KR:ko")
        return {"label": "경제·비즈니스 톱뉴스", "items": items}
    except Exception as e:  # noqa: BLE001
        st.fail("Google 뉴스 비즈니스 톱뉴스", e, url)
        return {"label": "경제·비즈니스 톱뉴스", "items": []}


def main():
    st = Status("news")
    s = session()
    brief = collect(s, BRIEF_TOPICS, MAX_AGE_DAYS["brief"], st, per=PER_BRIEF)
    reg = collect(s, REG_TOPICS, MAX_AGE_DAYS["reg"], st, per=14,
                  must=re.compile(REG_KEYWORDS.pattern + r"|금감원|금융위|거래소|감리|제재|주관"))
    top = {"updated": stamp(), "stock": naver_stock_news(session(referer="https://m.stock.naver.com/"), st),
           "biz": google_top(s, st)}
    if top["stock"] or top["biz"]["items"]:
        save("topnews.json", top)
    official = sorted(fsc_press(s, st) + fss_press(s, st), key=lambda x: x.get("at", ""), reverse=True)
    save("news.json", {
        "updated": stamp(),
        "brief": brief,
        "brief_digest": ai_digest(brief, "시장 브리핑", st),
        "brief_keywords": keyword_digest(brief),
        "timeline": timeline(brief),
    })
    save("regulation.json", {
        "updated": stamp(),
        "sections": reg,
        "official": official,
        "digest": ai_digest(reg, "IPO·상장·기술평가 규제 동향", st),
        "keywords": keyword_digest(reg),
        "timeline": timeline(reg, limit=20),
    })
    write_status("news", st.dump())
    print("news done")


if __name__ == "__main__":
    main()
