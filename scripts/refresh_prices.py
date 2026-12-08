"""장중 경량 갱신: ipo.json 의 상장 종목 네이버 시세만 다시 조회."""
from common import Status, load, save, session, stamp, write_status
from fetch_ipo import naver_price


def main():
    d = load("ipo.json")
    if not d:
        print("ipo.json 없음")
        return
    st = Status("price")
    s = session(referer="https://m.stock.naver.com/")
    n = 0
    for e in d["items"]:
        if e.get("stock_code") and any(x in e["stages"] for x in ("상장완료", "상장예정")):
            e["notes"] = [x for x in e.get("notes", []) if not x.startswith("네이버 시세")]
            naver_price(e, s, st)
            n += 1
    d["price_updated"] = stamp()
    save("ipo.json", d)
    st.ok("네이버 증권 시세(장중)", f"{n}개 종목")
    write_status("price", st.dump())


if __name__ == "__main__":
    main()
