import json
import os
from datetime import datetime
import requests

MOLIT_API_KEY = os.environ.get("MOLIT_API_KEY")

TARGETS = [
    {"id": "bangbae_hd1_34", "name": "방배 현대홈타운 1차 (34평)", "lawd_cd": "11650", "apt_name": "방배현대홈타운1차", "area_min": 84, "area_max": 85},
    {"id": "bangbae_hd1_45", "name": "방배 현대홈타운 1차 (45평)", "lawd_cd": "11650", "apt_name": "방배현대홈타운1차", "area_min": 114, "area_max": 115},
    {"id": "bangbae_hd2_34", "name": "방배 현대홈타운 2차 (34평)", "lawd_cd": "11650", "apt_name": "방배현대홈타운2차", "area_min": 84, "area_max": 85},
    {"id": "bangbae_hd2_45", "name": "방배 현대홈타운 2차 (45평)", "lawd_cd": "11650", "apt_name": "방배현대홈타운2차", "area_min": 114, "area_max": 115},
    {"id": "seoripul_ep_30", "name": "서리풀 e편한세상 (30평대)", "lawd_cd": "11650", "apt_name": "서리풀이편한세상", "area_min": 84, "area_max": 85},
    {"id": "jamsil_trizium_30", "name": "잠실 트리지움 (30평대)", "lawd_cd": "11710", "apt_name": "트리지움", "area_min": 84, "area_max": 85},
    {"id": "jamsil_lakepalace_30", "name": "잠실 레이크팰리스 (30평대)", "lawd_cd": "11710", "apt_name": "레이크팰리스", "area_min": 84, "area_max": 85},
]

def fetch_molit_recent_trade(lawd_cd, apt_name, area_min, area_max):
    return None, None

def fetch_current_top5_listings(target):
    return []

def main():
    try:
        with open("data.json", "r", encoding="utf-8") as f:
            db = json.load(f)
    except FileNotFoundError:
        db = {"updated_at": "", "complexes": []}

    today_str = datetime.now().strftime("%m/%d")
    db["updated_at"] = datetime.now().strftime("%Y-%m-%d (%a) %H:%M")

    for target in TARGETS:
        top5 = fetch_current_top5_listings(target)
        trade_price, trade_date = fetch_molit_recent_trade(
            target["lawd_cd"], target["apt_name"], target["area_min"], target["area_max"]
        )

        comp = next((c for c in db["complexes"] if c["id"] == target["id"]), None)
        if not comp:
            comp = {"id": target["id"], "name": target["name"], "history": [], "current_top5": []}
            db["complexes"].append(comp)

        if top5:
            comp["current_top5"] = top5
            min_ask_billion = top5[0]["price_num"]

            comp["history"].append({
                "date": today_str,
                "min_ask": min_ask_billion,
                "trade_price": trade_price,
                "trade_date": trade_date
            })

    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()
