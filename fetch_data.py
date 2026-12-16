import json
import os
from datetime import datetime, timedelta
import requests

MOLIT_API_KEY = os.environ.get("MOLIT_API_KEY")

TARGETS = [
    {"id": "bangbae_hd1_34", "name": "방배 현대홈타운 1차 (34평)", "short_name": "방배 현대1차 (34평)", "color": "#2563eb", "is_34": True, "lawd_cd": "11650", "apt_name": "방배현대홈타운1차", "area_min": 84, "area_max": 85},
    {"id": "bangbae_hd1_45", "name": "방배 현대홈타운 1차 (45평)", "short_name": "방배 현대1차 (45평)", "color": "#64748b", "is_34": False, "lawd_cd": "11650", "apt_name": "방배현대홈타운1차", "area_min": 114, "area_max": 115},
    {"id": "bangbae_hd2_34", "name": "방배 현대홈타운 2차 (34평)", "short_name": "방배 현대2차 (34평)", "color": "#16a34a", "is_34": True, "lawd_cd": "11650", "apt_name": "방배현대홈타운2차", "area_min": 84, "area_max": 85},
    {"id": "bangbae_hd2_45", "name": "방배 현대홈타운 2차 (45평)", "short_name": "방배 현대2차 (45평)", "color": "#94a3b8", "is_34": False, "lawd_cd": "11650", "apt_name": "방배현대홈타운2차", "area_min": 114, "area_max": 115},
    {"id": "seoripul_ep_30", "name": "서리풀 e편한세상 (30평대)", "short_name": "서리풀 e편한 (34평)", "color": "#d97706", "is_34": True, "lawd_cd": "11650", "apt_name": "서리풀이편한세상", "area_min": 84, "area_max": 85},
    {"id": "jamsil_trizium_30", "name": "잠실 트리지움 (30평대)", "short_name": "잠실 트리지움 (34평)", "color": "#9333ea", "is_34": True, "lawd_cd": "11710", "apt_name": "트리지움", "area_min": 84, "area_max": 85},
    {"id": "jamsil_lakepalace_30", "name": "잠실 레이크팰리스 (30평대)", "short_name": "잠실 레이크 (34평)", "color": "#e11d48", "is_34": True, "lawd_cd": "11710", "apt_name": "레이크팰리스", "area_min": 84, "area_max": 85},
]

def fetch_molit_trades_since_june(lawd_cd, apt_name, area_min, area_max):
    """2026년 6월부터 현재까지의 전체 실거래 내역 리스트 조회"""
    return []

def fetch_active_listings_within_30days(target):
    """현재 시장에 살아있는 매물 중 최근 1개월(30일) 이내 등록/유지 매물 최저가 상위 5개 조회"""
    return []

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

    for target in TARGETS:
        active_listings = fetch_active_listings_within_30days(target)
        all_trades = fetch_molit_trades_since_june(
            target["lawd_cd"], target["apt_name"], target["area_min"], target["area_max"]
        )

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
                "active_month_top5": []
            }
            db["complexes"].append(comp)
        else:
            comp["short_name"] = target["short_name"]
            comp["color"] = target["color"]
            comp["is_34"] = target["is_34"]

        if all_trades:
            comp["all_trades"] = all_trades

        valid_recent = [
            item for item in active_listings
            if item.get("reg_date", "9999-12-31") >= cutoff_30d
        ]
        valid_recent.sort(key=lambda x: x["price_num"])
        top5 = valid_recent[:5]
        for idx, item in enumerate(top5, start=1):
            item["rank"] = idx

        if top5:
            comp["active_month_top5"] = top5
            min_ask_billion = top5[0]["price_num"]
            latest_trade = all_trades[0] if all_trades else None

            comp["history"].append({
                "date": today_str,
                "min_ask": min_ask_billion,
                "trade_price": latest_trade["price_num"] if latest_trade else None,
                "trade_date": latest_trade["date"] if latest_trade else None
            })

    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()
