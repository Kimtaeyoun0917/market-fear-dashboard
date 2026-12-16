#!/usr/bin/env python3
"""시장 공포 신호등 대시보드 - 정적 데이터 생성 스크립트.

야후 파이낸스(원/달러 환율·VIX·코스피·S&P 500·나스닥 100·필라델피아 반도체·미 국채
10년/3개월)와 CNN 공포·탐욕 지수를 조회해 data/market.json으로 저장한다.
지수·코스피는 1년 일별 종가로 52주 고점 대비 하락률(mdd_pct)과 200일 이동평균
(ma200)·200일선 이격도(ma200_gap_pct)도 함께 계산한다.
GitHub Pages(정적 웹앱)에서 바로 읽는다.

사용법:
    python3 scripts/fetch_market.py            # data/market.json 갱신
    python3 scripts/fetch_market.py --out X    # 다른 경로에 저장
"""

import argparse
import json
import os
import sys
import threading
import time
from datetime import datetime, timezone
from urllib.parse import quote
from zoneinfo import ZoneInfo

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_OUT = os.path.join(ROOT, "data", "market.json")

SPARK_POINTS = 64        # points kept in a sparkline
HTTP_TIMEOUT = 8         # per source request (Actions runners are a bit slower)

UA = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
    ),
    "Accept": "application/json,text/plain,*/*",
    "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
}

RATING_KO = {
    "extreme fear": "극단적 공포",
    "fear": "공포",
    "neutral": "중립",
    "greed": "탐욕",
    "extreme greed": "극단적 탐욕",
}

CNN_COMPONENTS = [
    ("market_momentum_sp500", "시장 모멘텀", "S&P500 vs 125일선"),
    ("stock_price_strength", "주가 강도", "52주 고점 대비"),
    ("stock_price_breadth", "주가 폭", "상승 vs 하락 종목"),
    ("put_call_options", "풋/콜 비율", "옵션 심리"),
    ("market_volatility_vix", "시장 변동성", "VIX vs 50일선"),
    ("junk_bond_demand", "정크본드 수요", "회사채 스프레드"),
    ("safe_haven_demand", "안전자산 선호", "주식 vs 채권"),
]

SPECS = [
    {
        "id": "usdkrw",
        "label": "원/달러 환율",
        "sub": "USD/KRW",
        "unit": "원",
        "decimals": 2,
        "judge": "value",
        "judge_unit": "",
        "fear_dir": "high",
        "defaults": {"warn": 1380, "fear": 1430},
        "step": 5,
        "source": "야후 파이낸스",
        "hint": "높을수록 불안 · 환전 기준선으로 쓰기 좋아요",
    },
    {
        "id": "vix",
        "label": "VIX 변동성",
        "sub": "CBOE VIX",
        "unit": "",
        "decimals": 2,
        "judge": "value",
        "judge_unit": "",
        "fear_dir": "high",
        "defaults": {"warn": 20, "fear": 28},
        "step": 0.5,
        "source": "야후 파이낸스",
        "hint": "미국 주식시장의 기대 변동성 · 높을수록 불안",
    },
    {
        "id": "fear_greed",
        "label": "CNN 공포·탐욕",
        "sub": "Fear & Greed",
        "unit": "",
        "decimals": 1,
        "judge": "value",
        "judge_unit": "",
        "fear_dir": "low",
        "defaults": {"warn": 35, "fear": 25},
        "step": 1,
        "source": "CNN",
        "hint": "0(극단적 공포)~100(극단적 탐욕) · 낮을수록 불안",
    },
    {
        "id": "sp500",
        "label": "S&P 500",
        "sub": "S&P 500 · ^GSPC",
        "unit": "",
        "decimals": 2,
        "judge": "mdd",
        "judge_unit": "%",
        "fear_dir": "low",
        "defaults": {"warn": -10, "fear": -20},
        "step": 5,
        "th_unit": "%",
        "ma_stats": True,
        "source": "야후 파이낸스",
        "hint": "단위: 52주 고점 대비 하락폭 % · -10 이하 주의, -20 이하 공포 (10처럼 양수로 넣어도 하락폭으로 처리)",
    },
    {
        "id": "ndx",
        "label": "나스닥 100",
        "sub": "NASDAQ-100 · ^NDX",
        "unit": "",
        "decimals": 2,
        "judge": "mdd",
        "judge_unit": "%",
        "fear_dir": "low",
        "defaults": {"warn": -10, "fear": -20},
        "step": 5,
        "th_unit": "%",
        "ma_stats": True,
        "source": "야후 파이낸스",
        "hint": "단위: 52주 고점 대비 하락폭 % · -10 이하 주의, -20 이하 공포 (10처럼 양수로 넣어도 하락폭으로 처리)",
    },
    {
        "id": "sox",
        "label": "필라델피아 반도체",
        "sub": "PHLX Semiconductor · ^SOX",
        "unit": "",
        "decimals": 2,
        "judge": "mdd",
        "judge_unit": "%",
        "fear_dir": "low",
        "defaults": {"warn": -15, "fear": -25},
        "step": 5,
        "th_unit": "%",
        "ma_stats": True,
        "source": "야후 파이낸스",
        "hint": "단위: 52주 고점 대비 하락폭 % · -15 이하 주의, -25 이하 공포 (15처럼 양수로 넣어도 하락폭으로 처리)",
    },
    {
        "id": "kospi",
        "label": "코스피",
        "sub": "KOSPI",
        "unit": "",
        "decimals": 2,
        "judge": "value",
        "judge_unit": "",
        "fear_dir": "low",
        "defaults": {"warn": 5000, "fear": 4600},
        "step": 50,
        "ma_stats": True,
        "source": "야후 파이낸스",
        "hint": "지수 레벨 기준 · 지지선을 기준선으로 정해 두세요",
    },
    {
        "id": "us10y",
        "label": "미 국채 10년물",
        "sub": "US 10Y Treasury · ^TNX",
        "unit": "%",
        "decimals": 3,
        "judge": "value",
        "judge_unit": "%",
        "fear_dir": "high",
        "defaults": {"warn": 4.5, "fear": 5.0},
        "step": 0.05,
        "th_unit": "%",
        "change_unit": "%p",
        "source": "야후 파이낸스",
        "hint": "10년물 금리 상승은 할인율 부담 · 높을수록 불안",
    },
    {
        "id": "us_short",
        "label": "미국 단기·기준 금리",
        "sub": "US 3M T-BILL · FED FUNDS",
        "unit": "%",
        "decimals": 3,
        "judge": "value",
        "judge_unit": "%",
        "fear_dir": "high",
        "defaults": {"warn": 4.5, "fear": 5.0},
        "step": 0.05,
        "th_unit": "%",
        "change_unit": "%p",
        "source": "야후 파이낸스",
        "hint": "미 3개월 국채 수익률(^IRX) · 아래에 연준 기준금리 표시 · 높을수록 긴축 부담",
    },
    {
        "id": "yield_spread",
        "label": "장단기 금리차",
        "sub": "미 10년 − 3개월",
        "unit": "%p",
        "decimals": 2,
        "judge": "value",
        "judge_unit": "",
        "fear_dir": "low",
        "defaults": {"warn": 0.5, "fear": 0.0},
        "step": 0.05,
        "source": "야후 파이낸스",
        "hint": "0 아래면 역전(경기 침체 신호) · 낮을수록 불안",
    },
    {
        "id": "kr_rate",
        "label": "한국 금리 (국고채 3년)",
        "sub": "KOR 3Y TREASURY · BOK BASE",
        "unit": "%",
        "decimals": 3,
        "judge": "value",
        "judge_unit": "%",
        "fear_dir": "high",
        "defaults": {"warn": 3.6, "fear": 4.0},
        "step": 0.05,
        "th_unit": "%",
        "change_unit": "%p",
        "source": "네이버 금융",
        "hint": "한국 국고채 3년물 수익률 · 아래에 한국은행 기준금리 표시 · 높을수록 부담",
    },
    {
        "id": "oil",
        "label": "WTI 유가",
        "sub": "WTI CRUDE · CL=F",
        "unit": "달러",
        "decimals": 2,
        "judge": "value",
        "judge_unit": "달러",
        "fear_dir": "high",
        "defaults": {"warn": 80, "fear": 90},
        "step": 5,
        "th_unit": "달러",
        "source": "야후 파이낸스",
        "hint": "배럴당 달러 · 80달러 이상 주의, 90달러 이상 공포 (인플레·지정학 리스크)",
    },
    {
        "id": "dxy",
        "label": "달러 인덱스",
        "sub": "US DOLLAR INDEX · DX-Y.NYB",
        "unit": "",
        "decimals": 3,
        "judge": "value",
        "judge_unit": "",
        "fear_dir": "high",
        "defaults": {"warn": 105, "fear": 110},
        "step": 1,
        "source": "야후 파이낸스",
        "optional": True,
        "hint": "달러 강세는 신흥국·위험자산에 부담 · 높을수록 불안",
    },
    {
        "id": "hyg",
        "label": "하이일드 채권 HYG",
        "sub": "iSHARES HY CORP BOND ETF · HYG",
        "unit": "달러",
        "decimals": 2,
        "judge": "value",
        "judge_unit": "달러",
        "fear_dir": "low",
        "defaults": {"warn": 78, "fear": 75},
        "step": 0.5,
        "th_unit": "달러",
        "source": "야후 파이낸스",
        "optional": True,
        "hint": "하이일드 채권 가격 하락 = 신용 경계 · 낮을수록 불안",
    },
]


SOURCE_KEY = {"us10y": "tnx", "us_short": "irx"}


# ---------------------------------------------------------------- sources

def _tz(name):
    try:
        return ZoneInfo(name or "UTC")
    except Exception:
        return timezone.utc


def yahoo(symbol):
    """Daily closes for the past year plus the live quote, from Yahoo chart API."""
    url = (
        "https://query1.finance.yahoo.com/v8/finance/chart/"
        + quote(symbol, safe="")
        + "?range=1y&interval=1d"
    )
    r = requests.get(url, headers=UA, timeout=HTTP_TIMEOUT)
    r.raise_for_status()
    res = r.json()["chart"]["result"][0]
    meta = res.get("meta") or {}
    tz = _tz(meta.get("exchangeTimezoneName"))
    ts = res.get("timestamp") or []
    closes = (res.get("indicators", {}).get("quote") or [{}])[0].get("close") or []

    series = {}
    for t, c in zip(ts, closes):
        if c is None:
            continue
        series[datetime.fromtimestamp(t, tz).strftime("%Y-%m-%d")] = float(c)
    if not series:
        raise ValueError("empty series for " + symbol)

    cur = meta.get("regularMarketPrice")
    rmt = meta.get("regularMarketTime")
    cur_day = (
        datetime.fromtimestamp(rmt, tz).strftime("%Y-%m-%d")
        if rmt
        else sorted(series)[-1]
    )
    cur = float(cur) if cur is not None else series[sorted(series)[-1]]
    earlier = [d for d in sorted(series) if d < cur_day]
    prev_day = earlier[-1] if earlier else None
    prev = series[prev_day] if prev_day else None

    series[cur_day] = cur
    days = sorted(series)
    hist = [[d, series[d]] for d in days]
    vals = [series[d] for d in days]
    return {
        "value": cur,
        "prev": prev,
        "prev_day": prev_day,
        "cur_day": cur_day,
        "history": hist,
        "hi": max(vals),
        "lo": min(vals),
        "ok": True,
    }


NAVER_BASE = "https://stock.naver.com/api/securityService/marketindex"
NAVER_HEADERS = dict(UA)
NAVER_HEADERS.update({"Accept": "application/json", "Referer": "https://finance.naver.com/marketindex/"})


def _num(s):
    try:
        return float(str(s).replace(",", "").strip())
    except Exception:
        return None


def naver_get(path):
    r = requests.get(NAVER_BASE + path, headers=NAVER_HEADERS, timeout=HTTP_TIMEOUT)
    r.raise_for_status()
    return r.json()


def naver_standard_rates():
    """미국·한국 기준금리 (네이버 금융 시장지표 기준금리)."""
    rows = naver_get("/majors/standardInterest")
    out = {}
    for row in rows or []:
        nat = row.get("nationType")
        if nat not in ("USA", "KOR"):
            continue
        v = _num(row.get("closePrice"))
        if v is None:
            continue
        out[nat] = {
            "value": v,
            "date": str(row.get("localTradedAt") or "")[:10] or None,
            "name": row.get("name") or "",
        }
    if not out:
        raise ValueError("naver standardInterest empty")
    return out


def naver_kr3y():
    """한국 국고채 3년: 현재 수익률 + 일별 종가 이력(최근 약 1년, 60개씩 최대 4페이지)."""
    rows = naver_get("/bond/nation/KOR")
    cur = None
    for row in rows or []:
        if row.get("reutersCode") == "KR3YT=RR":
            cur = row
            break
    if not cur:
        raise ValueError("KR3YT=RR not found")
    value = _num(cur.get("closePrice"))
    if value is None:
        raise ValueError("KR3YT=RR empty price")
    cur_day = str(cur.get("localTradedAt") or "")[:10]
    series = {}
    for page in range(1, 5):
        px = naver_get(f"/bond/{quote('KR3YT=RR', safe='')}/prices?page={page}&pageSize=60")
        if not isinstance(px, list) or not px:
            break
        for row in px:
            day = str(row.get("localTradedAt") or "")[:10]
            v = _num(row.get("closePrice"))
            if day and v is not None:
                series.setdefault(day, v)
        if len(px) < 60:
            break
    if cur_day:
        series[cur_day] = value
    if not series:
        raise ValueError("KR3YT history empty")
    days = sorted(series)
    earlier = [d for d in days if d < (cur_day or days[-1])]
    prev_day = earlier[-1] if earlier else None
    prev = series.get(prev_day) if prev_day else None
    hist = [[d, series[d]] for d in days]
    vals = [series[d] for d in days]
    return {
        "value": value,
        "prev": prev,
        "prev_day": prev_day,
        "cur_day": cur_day or days[-1],
        "history": hist,
        "hi": max(vals),
        "lo": min(vals),
        "ok": True,
    }


def cnn_fear_greed():
    r = requests.get(
        "https://production.dataviz.cnn.io/index/fearandgreed/graphdata",
        headers=UA,
        timeout=HTTP_TIMEOUT,
    )
    r.raise_for_status()
    d = r.json()
    fg = d["fear_and_greed"]
    series = {}
    for pt in (d.get("fear_and_greed_historical") or {}).get("data") or []:
        try:
            day = datetime.fromtimestamp(pt["x"] / 1000, timezone.utc).strftime("%Y-%m-%d")
            series[day] = float(pt["y"])
        except Exception:
            continue
    value = float(fg["score"])
    stamp = fg.get("timestamp") or ""
    cur_day = stamp[:10] if len(stamp) >= 10 else datetime.now(timezone.utc).strftime("%Y-%m-%d")
    series[cur_day] = value
    days = sorted(series)
    hist = [[d, series[d]] for d in days]
    prev = fg.get("previous_close")
    comps = []
    for key, label, sub in CNN_COMPONENTS:
        item = d.get(key) or {}
        score = item.get("score")
        rating = item.get("rating")
        comps.append(
            {
                "id": key,
                "label": label,
                "sub": sub,
                "score": None if score is None else round(float(score), 1),
                "rating": rating,
                "rating_ko": RATING_KO.get(rating or "", rating or ""),
            }
        )
    return {
        "value": value,
        "prev": None if prev is None else float(prev),
        "prev_day": None,
        "cur_day": cur_day,
        "history": hist,
        "hi": max(series.values()),
        "lo": min(series.values()),
        "rating": fg.get("rating"),
        "rating_ko": RATING_KO.get(fg.get("rating") or "", fg.get("rating") or ""),
        "week": fg.get("previous_1_week"),
        "month": fg.get("previous_1_month"),
        "comps": comps,
        "ok": True,
    }


# ---------------------------------------------------------------- shapes

def _spark(history):
    if not history:
        return []
    if len(history) <= SPARK_POINTS:
        out = history
    else:
        step = (len(history) - 1) / (SPARK_POINTS - 1)
        idx = sorted({int(round(i * step)) for i in range(SPARK_POINTS)})
        out = [history[i] for i in idx]
    return [[d, round(float(v), 4)] for d, v in out]


def _mdd_history(history):
    """52주 고점 대비 하락률(%) 시계열 — 고점은 지금까지의 최고 종가."""
    out = []
    peak = None
    for day, v in history:
        if v is None:
            continue
        v = float(v)
        if peak is None or v > peak:
            peak = v
        out.append([day, ((v - peak) / peak * 100.0) if peak else 0.0])
    return out


def _ma_stats(history, value):
    """1년 일별 종가로 200일 이동평균·52주 고점 대비 하락률을 계산한다."""
    closes = [float(v) for _, v in history if v is not None]
    if not closes:
        return {}
    window = closes[-200:]
    ma200 = sum(window) / len(window)
    hi = max(closes)
    mdd = (value - hi) / hi * 100.0 if hi else None
    gap = (value / ma200 - 1) * 100.0 if ma200 else None
    return {
        "ma200": round(ma200, 4),
        "ma200_gap_pct": None if gap is None else round(gap, 2),
        "mdd_pct": None if mdd is None else round(mdd, 2),
        "closes200": [round(x, 4) for x in window],
    }


def _fallback(spec, prev_metric):
    """What to show when a source failed: last good snapshot from the previous file."""
    if prev_metric and prev_metric.get("value") is not None:
        m = dict(prev_metric)
        m["stale"] = True
        m["ok"] = True
        return m
    m = dict(spec)
    m.update({"value": None, "history": [], "ok": False, "stale": True})
    return m


def _base(spec):
    m = dict(spec)
    m.update(
        {
            "value": None,
            "change": None,
            "change_pct": None,
            "ref_day": None,
            "as_of": None,
            "hi52": None,
            "lo52": None,
            "ma200": None,
            "ma200_gap_pct": None,
            "mdd_pct": None,
            "closes200": [],
            "history": [],
            "ok": False,
            "stale": False,
        }
    )
    return m


def build_payload(prev_payload=None):
    prev = {}
    if prev_payload:
        for m in prev_payload.get("metrics", []):
            if m.get("id"):
                prev[m["id"]] = m
    prev_comps = (prev_payload or {}).get("cnn_components")

    out = {}
    lock = threading.Lock()
    errors = {}

    def run(name, fn):
        try:
            val = fn()
        except Exception as exc:  # noqa: BLE001 - fall back to previous value
            val = None
            with lock:
                errors[name] = f"{type(exc).__name__}: {exc}"
        with lock:
            out[name] = val

    jobs = [
        ("usdkrw", lambda: yahoo("KRW=X")),
        ("vix", lambda: yahoo("^VIX")),
        ("kospi", lambda: yahoo("^KS11")),
        ("sp500", lambda: yahoo("^GSPC")),
        ("ndx", lambda: yahoo("^NDX")),
        ("sox", lambda: yahoo("^SOX")),
        ("tnx", lambda: yahoo("^TNX")),
        ("irx", lambda: yahoo("^IRX")),
        ("oil", lambda: yahoo("CL=F")),
        ("dxy", lambda: yahoo("DX-Y.NYB")),
        ("hyg", lambda: yahoo("HYG")),
        ("kr_rate", naver_kr3y),
        ("naver_std", naver_standard_rates),
        ("fear_greed", cnn_fear_greed),
    ]
    threads = [threading.Thread(target=run, args=(n, f), daemon=True) for n, f in jobs]
    for t in threads:
        t.start()
    deadline = time.time() + 25.0
    for t in threads:
        t.join(max(0.05, deadline - time.time()))

    metrics = []
    as_days = []

    for spec in SPECS:
        mid = spec["id"]
        if mid == "yield_spread":
            tnx, irx = out.get("tnx"), out.get("irx")
            if not tnx or not irx:
                metrics.append(_fallback(spec, prev.get(mid)))
                continue
            value = round(tnx["value"] - irx["value"], 3)
            chg = None
            pct = None
            ref_day = None
            if tnx.get("prev") is not None and irx.get("prev") is not None:
                p = tnx["prev"] - irx["prev"]
                chg = round(value - p, 3)
                ref_day = tnx.get("prev_day")
                if p:
                    pct = round(chg / abs(p) * 100, 1)
            td = dict(tnx["history"])
            idd = dict(irx["history"])
            common = sorted(set(td) & set(idd))
            hist = [[d, td[d] - idd[d]] for d in common]
            m = _base(spec)
            svals = [v for _, v in hist]
            m.update(
                {
                    "value": value,
                    "change": chg,
                    "change_pct": pct,
                    "ref_day": ref_day,
                    "as_of": tnx.get("cur_day"),
                    "hi52": round(max(svals), 3) if svals else None,
                    "lo52": round(min(svals), 3) if svals else None,
                    "history": _spark(hist),
                    "ok": True,
                    "ten_year": round(tnx["value"], 3),
                    "three_month": round(irx["value"], 3),
                }
            )
            as_days.append(tnx.get("cur_day"))
            metrics.append(m)
            continue

        d = out.get(SOURCE_KEY.get(mid, mid))
        if not d:
            metrics.append(_fallback(spec, prev.get(mid)))
            continue
        value = d["value"]
        chg = None if d.get("prev") is None else value - d["prev"]
        pct = None if not d.get("prev") else (value / d["prev"] - 1) * 100
        m = _base(spec)
        m.update(
            {
                "value": round(value, 4),
                "change": None if chg is None else round(chg, 4),
                "change_pct": None if pct is None else round(pct, 2),
                "ref_day": d.get("prev_day"),
                "as_of": d.get("cur_day"),
                "hi52": round(d["hi"], 4),
                "lo52": round(d["lo"], 4),
                "history": _spark(d["history"]),
                "ok": True,
            }
        )
        if spec.get("ma_stats"):
            m.update(_ma_stats(d["history"], value))
            if spec.get("judge") == "mdd":
                m["history"] = _spark(_mdd_history(d["history"]))
        if mid == "fear_greed":
            m.update(
                {
                    "rating": d.get("rating"),
                    "rating_ko": d.get("rating_ko"),
                    "week": None if d.get("week") is None else round(float(d["week"]), 1),
                    "month": None if d.get("month") is None else round(float(d["month"]), 1),
                    "ref_day": None,
                }
            )
        if mid in ("us_short", "kr_rate"):
            std = out.get("naver_std") or {}
            pr = std.get("USA" if mid == "us_short" else "KOR")
            if pr:
                m["policy_rate"] = round(float(pr["value"]), 3)
                m["policy_rate_date"] = pr.get("date")
        as_days.append(d.get("cur_day"))
        metrics.append(m)

    comps = None
    fg = out.get("fear_greed")
    if fg:
        comps = fg.get("comps")
    if not comps:
        comps = prev_comps

    as_of = max([d for d in as_days if d], default=None)
    now_kst = datetime.now(ZoneInfo("Asia/Seoul"))
    payload = {
        "as_of": as_of,
        "generated_at": now_kst.isoformat(timespec="seconds"),
        "metrics": metrics,
        "cnn_components": comps or [],
    }
    return payload, errors


def load_prev(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--allow-empty", action="store_true",
                    help="성공한 지표가 하나도 없어도 파일을 덮어쓴다")
    args = ap.parse_args()

    prev = load_prev(args.out)
    payload, errors = build_payload(prev)
    live = sum(1 for m in payload["metrics"] if m.get("ok") and not m.get("stale"))
    print(f"live metrics: {live}/{len(payload['metrics'])}  as_of={payload['as_of']}")
    for k, v in errors.items():
        print(f"  ! {k}: {v}", file=sys.stderr)
    if live == 0 and not args.allow_empty:
        print("no live metric fetched; keeping previous data/market.json", file=sys.stderr)
        return 1
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    tmp = args.out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, args.out)
    print("wrote", args.out, os.path.getsize(args.out), "bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
