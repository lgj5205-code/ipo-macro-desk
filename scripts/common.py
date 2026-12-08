"""공통 유틸: HTTP 세션, 시간, JSON 입출력, 상태 로그."""
from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)


def now_kst() -> datetime:
    return datetime.now(KST)


def stamp() -> str:
    return now_kst().strftime("%Y-%m-%d %H:%M KST")


def session(referer: str | None = None) -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "User-Agent": UA,
        "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
    })
    if referer:
        s.headers["Referer"] = referer
    return s


def get(s: requests.Session, url: str, tries: int = 3, **kw) -> requests.Response:
    last = None
    for i in range(tries):
        try:
            r = s.get(url, timeout=kw.pop("timeout", 25), **kw)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"HTTP {r.status_code} {url}")
        except Exception as e:  # noqa: BLE001
            last = e
        time.sleep(1.5 * (i + 1))
    raise last  # type: ignore[misc]


def post(s: requests.Session, url: str, data: dict, tries: int = 3, **kw) -> requests.Response:
    last = None
    for i in range(tries):
        try:
            r = s.post(url, data=data, timeout=kw.pop("timeout", 25), **kw)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"HTTP {r.status_code} {url}")
        except Exception as e:  # noqa: BLE001
            last = e
        time.sleep(1.5 * (i + 1))
    raise last  # type: ignore[misc]


def load(name: str, default=None):
    p = DATA / name
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            pass
    return default


def save(name: str, obj) -> None:
    (DATA / name).write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def clean(t) -> str:
    if t is None:
        return ""
    return re.sub(r"\s+", " ", str(t)).strip()


def to_num(t):
    """'1,234.5' / '-12' / '(123)' → float, 실패 시 None."""
    if t is None:
        return None
    s = str(t).strip().replace(",", "")
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    try:
        v = float(s)
        return -v if neg else v
    except ValueError:
        return None


class Status:
    """수집 단계별 성공/실패를 기록해 화면에 그대로 노출."""

    def __init__(self, area: str):
        self.area = area
        self.items: list[dict] = []

    def ok(self, source: str, note: str = "", url: str = ""):
        self.items.append({"source": source, "ok": True, "note": note, "url": url, "at": stamp()})

    def fail(self, source: str, err, url: str = ""):
        msg = clean(err)[:240]
        print(f"[{self.area}] FAIL {source}: {msg}")
        self.items.append({"source": source, "ok": False, "note": msg, "url": url, "at": stamp()})

    def dump(self) -> list[dict]:
        return self.items


def write_status(area: str, items: list[dict]):
    st = load("status.json", {}) or {}
    st[area] = {"updated": stamp(), "items": items}
    save("status.json", st)
