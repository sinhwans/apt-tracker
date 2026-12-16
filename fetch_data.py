import json
import os
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
import requests

MOLIT_API_KEY = os.environ.get("MOLIT_API_KEY", "").strip()
LISTINGS_FEED_URL = os.environ.get("LISTINGS_FEED_URL", "").strip()

MOLIT_ENDPOINTS = [
    "https://apis.data.go.kr/1613000/RTMSDataSvcAptTradeDev/getRTMSDataSvcAptTradeDev",
    "https://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade",
]

TARGETS = [
    {
        "id": "bangbae_hd1_34",
        "name": "방배 현대홈타운 1차 (34평)",
        "short_name": "방배 현대1차 (34평)",
        "color": "#2563eb",
        "is_34": True,
        "lawd_cd": "11650",
        "apt_keywords": ["방배현대홈타운1차", "현대홈타운1차", "방배현대1차"],
        "area_min": 83.0,
        "area_max": 86.0,
    },
    {
        "id": "bangbae_hd1_45",
        "name": "방배 현대홈타운 1차 (45평)",
        "short_name": "방배 현대1차 (45평)",
        "color": "#64748b",
        "is_34": False,
        "lawd_cd": "11650",
        "apt_keywords": ["방배현대홈타운1차", "현대홈타운1차", "방배현대1차"],
        "area_min": 113.0,
        "area_max": 117.0,
    },
    {
        "id": "bangbae_hd2_34",
        "name": "방배 현대홈타운 2차 (34평)",
        "short_name": "방배 현대2차 (34평)",
        "color": "#16a34a",
        "is_34": True,
        "lawd_cd": "11650",
        "apt_keywords": ["방배현대홈타운2차", "현대홈타운2차", "방배현대2차"],
        "area_min": 83.0,
        "area_max": 86.0,
    },
    {
        "id": "bangbae_hd2_45",
        "name": "방배 현대홈타운 2차 (45평)",
        "short_name": "방배 현대2차 (45평)",
        "color": "#94a3b8",
        "is_34": False,
        "lawd_cd": "11650",
        "apt_keywords": ["방배현대홈타운2차", "현대홈타운2차", "방배현대2차"],
        "area_min": 113.0,
        "area_max": 117.0,
    },
    {
        "id": "seoripul_ep_30",
        "name": "서리풀 e편한세상 (30평대)",
        "short_name": "서리풀 e편한 (34평)",
        "color": "#d97706",
        "is_34": True,
        "lawd_cd": "11650",
        "apt_keywords": ["서리풀이편한세상", "서리풀e편한세상", "이편한세상"],
        "area_min": 83.0,
        "area_max": 86.0,
    },
    {
        "id": "jamsil_trizium_30",
        "name": "잠실 트리지움 (30평대)",
        "short_name": "잠실 트리지움 (34평)",
        "color": "#9333ea",
        "is_34": True,
        "lawd_cd": "11710",
        "apt_keywords": ["트리지움"],
        "area_min": 83.0,
        "area_max": 86.0,
    },
    {
        "id": "jamsil_lakepalace_30",
        "name": "잠실 레이크팰리스 (30평대)",
        "short_name": "잠실 레이크 (34평)",
        "color": "#e11d48",
        "is_34": True,
        "lawd_cd": "11710",
        "apt_keywords": ["레이크팰리스"],
        "area_min": 83.0,
        "area_max": 86.0,
    },
]


def format_manwon_to_korean(manwon: int) -> str:
    eok = manwon // 10000
    rem = manwon % 10000
    if eok > 0 and rem > 0:
        return f"{eok}억 {rem:,}"
    if eok > 0:
        return f"{eok}억"
    return f"{rem:,}만"


def parse_price_to_billion(price_val) -> float | None:
    if price_val is None:
        return None
    if isinstance(price_val, (int, float)):
        return float(price_val)
    s = str(price_val).strip()
    m = re.search(r"(\d+)\s*억\s*([\d,]+)?", s)
    if m:
        eok = int(m.group(1))
        man = int((m.group(2) or "0").replace(",", ""))
        return round(eok + man / 10000.0, 4)
    try:
        num = float(s.replace(",", ""))
        if num > 1000:
            return round(num / 10000.0, 4)
        return round(num, 4)
    except ValueError:
        return None


def get_target_months_since_june(now: datetime) -> list[str]:
    months = []
    y, m = 2026, 6
    while (y < now.year) or (y == now.year and m <= now.month):
        months.append(f"{y:04d}{m:02d}")
        m += 1
        if m > 12:
            m = 1
            y += 1
    return months


def _parse_molit_xml_items(xml_text: str, deal_ymd: str) -> list[dict]:
    root = ET.fromstring(xml_text)
    result_code = root.findtext(".//resultCode")
    if result_code and result_code not in ("00", "000"):
        return []

    items = []
    for item in root.findall(".//item"):
        def get_tag(*names):
            for n in names:
                val = item.findtext(n)
                if val is not None and val.strip() != "":
                    return val.strip()
            return ""

        apt_nm = re.sub(r"\s+", "", get_tag("aptNm", "아파트"))
        deal_amt_raw = get_tag("dealAmount", "거래금액").replace(",", "").strip()
        area_raw = get_tag("excluUseAr", "전용면적").strip()
        floor_raw = get_tag("floor", "층").strip()
        year = get_tag("dealYear", "년")
        month = get_tag("dealMonth", "월").zfill(2)
        day = get_tag("dealDay", "일").zfill(2)
        dealing_gbn = get_tag("dealingGbn", "거래유형") or "중개거래"

        try:
            manwon = int(deal_amt_raw)
            area = float(area_raw)
        except ValueError:
            continue

        date_str = f"{year}-{month}-{day}" if year and month and day else deal_ymd
        items.append({
            "apt_nm": apt_nm,
            "date": date_str,
            "price": format_manwon_to_korean(manwon),
            "price_num": round(manwon / 10000.0, 4),
            "area": f"{area:g}㎡",
            "area_num": area,
            "floor": f"{floor_raw}층" if floor_raw else "-",
            "note": dealing_gbn,
        })
    return items


def _request_molit_month(lawd_cd: str, deal_ymd: str, max_retries: int = 3) -> list[dict]:
    if not MOLIT_API_KEY:
        return []
    encoded_key = MOLIT_API_KEY if "%" in MOLIT_API_KEY else urllib.parse.quote(MOLIT_API_KEY, safe="")

    for endpoint in MOLIT_ENDPOINTS:
        url = (
            f"{endpoint}?serviceKey={encoded_key}"
            f"&LAWD_CD={lawd_cd}&DEAL_YMD={deal_ymd}&pageNo=1&numOfRows=1000"
        )
        for attempt in range(1, max_retries + 1):
            try:
                resp = requests.get(url, timeout=25)
                if resp.status_code != 200:
                    raise requests.RequestException(f"HTTP {resp.status_code}")
                text = resp.text.strip()
                if not text.startswith("<"):
                    raise requests.RequestException("Non-XML response")
                return _parse_molit_xml_items(text, deal_ymd)
            except Exception as e:
                if attempt < max_retries:
                    sleep_sec = 1.5 * attempt
                    time.sleep(sleep_sec)
                else:
                    print(f"[WARN] MOLIT request error ({lawd_cd}, {deal_ymd}) after {max_retries} tries: {e}")
        time.sleep(0.5)
    return []


def fetch_molit_trades_since_june(target: dict, months: list[str], district_cache: dict) -> list[dict]:
    lawd_cd = target["lawd_cd"]
    all_rows = []
    for ymd in months:
        cache_key = (lawd_cd, ymd)
        if cache_key not in district_cache:
            district_cache[cache_key] = _request_molit_month(lawd_cd, ymd)
            time.sleep(0.3)
        all_rows.extend(district_cache[cache_key])

    matched = []
    keywords = [re.sub(r"\s+", "", k) for k in target["apt_keywords"]]
    for row in all_rows:
        if not any(kw in row["apt_nm"] for kw in keywords):
            continue
        if not (target["area_min"] <= row["area_num"] <= target["area_max"]):
            continue
        matched.append({
            "date": row["date"],
            "price": row["price"],
            "price_num": row["price_num"],
            "area": row["area"],
            "floor": row["floor"],
            "note": row["note"],
        })
    matched.sort(key=lambda x: x["date"], reverse=True)
    return matched


def load_listings_feed_payload() -> dict:
    if not LISTINGS_FEED_URL:
        return {}
    try:
        resp = requests.get(LISTINGS_FEED_URL, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        return data if isinstance(data, dict) else {}
    except Exception as e:
        print(f"[WARN] External listings feed load error: {e}")
        return {}


def fetch_external_listings_feed(payload: dict, target_id: str, cutoff_30d: str) -> list[dict]:
    raw_list = payload.get(target_id, []) if isinstance(payload, dict) else []
    filtered = []
    for entry in raw_list:
        reg_date = str(entry.get("reg_date", ""))
        if reg_date and reg_date < cutoff_30d:
            continue
        p_num = parse_price_to_billion(entry.get("price_num") or entry.get("price"))
        if p_num is None:
            continue
        filtered.append({
            "price": str(entry.get("price") or f"{p_num:.2f}억"),
            "price_num": p_num,
            "dong": str(entry.get("dong", "-")),
            "floor": str(entry.get("floor", "-")),
            "area": str(entry.get("area", "-")),
            "dir": str(entry.get("dir", "-")),
            "desc": str(entry.get("desc", "-")),
            "reg_date": reg_date or "-",
            "realtor": str(entry.get("realtor", "-")),
        })
    filtered.sort(key=lambda x: x["price_num"])
    top5 = filtered[:5]
    for idx, item in enumerate(top5, start=1):
        item["rank"] = idx
    return top5


def main():
    try:
        with open("data.json", "r", encoding="utf-8") as f:
            db = json.load(f)
    except FileNotFoundError:
        db = {"updated_at": "", "complexes": []}

    now = datetime.now()
    today_str = now.strftime("%m/%d")
    cutoff_30d = (now - timedelta(days=30)).strftime("%Y-%m-%d")
    db["updated_at"] = now.strftime("%Y-%m-%d (%a) %H:%M")

    months = get_target_months_since_june(now)
    district_cache = {}
    feed_payload = load_listings_feed_payload()

    for target in TARGETS:
        all_trades = fetch_molit_trades_since_june(target, months, district_cache)
        top5 = fetch_external_listings_feed(feed_payload, target["id"], cutoff_30d)

        comp = next((c for c in db["complexes"] if c["id"] == target["id"]), None)
        if not comp:
            comp = {
                "id": target["id"],
                "name": target["name"],
                "short_name": target["short_name"],
                "color": target["color"],
                "is_34": target["is_34"],
                "history": [],
                "all_trades": [],
                "active_month_top5": [],
            }
            db["complexes"].append(comp)
        else:
            comp["name"] = target["name"]
            comp["short_name"] = target["short_name"]
            comp["color"] = target["color"]
            comp["is_34"] = target["is_34"]

        if all_trades:
            comp["all_trades"] = all_trades

        if top5:
            comp["active_month_top5"] = top5

        min_ask_billion = top5[0]["price_num"] if top5 else None
        latest_trade = all_trades[0] if all_trades else None

        history_entry = {
            "date": today_str,
            "min_ask": min_ask_billion,
            "trade_price": latest_trade["price_num"] if latest_trade else None,
            "trade_date": latest_trade["date"] if latest_trade else None,
        }

        existing_hist = comp.get("history", [])
        if existing_hist and existing_hist[-1].get("date") == today_str:
            existing_hist[-1] = history_entry
        else:
            existing_hist.append(history_entry)
        comp["history"] = existing_hist

    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=2)

    print("Successfully updated data.json at", db["updated_at"])


if __name__ == "__main__":
    main()
```[cite: 3]
