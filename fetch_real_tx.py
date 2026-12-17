import json
import os
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime

# 공공데이터포털에서 발급받은 일반 인증키(Decoding/Encoding 키 모두 가능)
SERVICE_KEY = os.environ.get("MOLIT_SERVICE_KEY", "").strip()

# 국토교통부 아파트 매매 실거래가 상세 자료 엔드포인트
API_URL = "https://apis.data.go.kr/1613000/RTMSDataSvcAptTradeDev/getRTMSDataSvcAptTradeDev"

# 조회 대상 단지 (표시명, 법정동 시군구 5자리 코드, 매칭 키워드)
TARGET_COMPLEXES = [
    ("목센아", "11470", ["목동센트럴아이파크위브", "센트럴아이파크위브", "목센아"]),
    ("서리풀e편한세상", "11650", ["서리풀", "e편한세상", "e-편한세상"]),
    ("잠실트리지움", "11710", ["트리지움"]),
    ("잠실레이크팰리스", "11710", ["레이크팰리스"]),
    ("방배현대1차", "11650", ["방배1차현대홈타운", "방배현대1차", "현대1차", "현대홈타운1차"]),
    ("방배현대홈타운2차", "11650", ["방배2차현대홈타운", "방배현대홈타운2차", "현대홈타운2차", "현대2차", "현대홈타운 2차"]),
    ("방배롯데캐슬아르떼", "11650", ["롯데캐슬아르떼", "아르떼"]),
]


def recent_year_months(months_count: int = 6) -> list[str]:
    now = datetime.now()
    y, m = now.year, now.month
    result = []
    for _ in range(months_count):
        result.append(f"{y:04d}{m:02d}")
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    return result


def parse_deal_amount_to_text(raw_amount: str) -> str:
    digits = re.sub(r"[^\d]", "", raw_amount or "")
    if not digits:
        return ""
    man = int(digits)
    eok = man // 10000
    rem = man % 10000
    if eok > 0 and rem > 0:
        return f"{eok}억 {rem:,}만"
    if eok > 0:
        return f"{eok}억"
    return f"{man:,}만"


def fetch_month_items(lawd_cd: str, deal_ymd: str, service_key: str, retries: int = 3) -> list[dict]:
    if not service_key:
        return []
    encoded_key = service_key if "%" in service_key else urllib.parse.quote(service_key, safe="")
    qs = f"serviceKey={encoded_key}&LAWD_CD={lawd_cd}&DEAL_YMD={deal_ymd}&pageNo=1&numOfRows=1000"
    url = f"{API_URL}?{qs}"

    xml_bytes = b""
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                xml_bytes = resp.read()
            break
        except Exception as e:
            if attempt == retries:
                raise e
            print(f"[RETRY {attempt}/{retries}] {lawd_cd}/{deal_ymd} 재시도 중... ({e})")
            time.sleep(1.0)

    root = ET.fromstring(xml_bytes)
    items = []
    for item in root.findall(".//item"):
        def get_txt(tag: str) -> str:
            el = item.find(tag)
            return (el.text or "").strip() if el is not None and el.text else ""

        apt_nm = get_txt("aptNm")
        exclu_use_ar = get_txt("excluUseAr")
        deal_amount = get_txt("dealAmount")
        floor = get_txt("floor")
        umd_nm = get_txt("umdNm")
        cdeal_type = get_txt("cdealType")
        if cdeal_type == "O":
            continue

        deal_year = get_txt("dealYear")
        deal_month = get_txt("dealMonth").zfill(2)
        deal_day = get_txt("dealDay").zfill(2)
        deal_date = f"{deal_year}.{deal_month}.{deal_day}".strip(".")

        try:
            area_val = float(exclu_use_ar)
        except ValueError:
            area_val = 0.0

        # 30평대(전용 약 80~89.9㎡) 위주 필터
        if not (80.0 <= area_val < 90.0):
            continue

        items.append({
            "aptNm": apt_nm,
            "umdNm": umd_nm,
            "floor": floor,
            "exclusive_sqm": area_val,
            "price": parse_deal_amount_to_text(deal_amount),
            "dealDate": deal_date,
            "regDate": deal_date,
        })
    return items


def main():
    if not SERVICE_KEY:
        print("[WARN] MOLIT_SERVICE_KEY 환경변수가 비어 있습니다.")
        if not os.path.exists("real_transactions.json"):
            with open("real_transactions.json", "w", encoding="utf-8") as f:
                json.dump({}, f, ensure_ascii=False, indent=2)
        return

    ym_list = recent_year_months(6)
    cache_by_lawd_ym: dict[tuple[str, str], list[dict]] = {}
    unique_pairs = sorted({(lawd, ym) for _, lawd, _ in TARGET_COMPLEXES for ym in ym_list})

    for lawd, ym in unique_pairs:
        print(f"[MOLIT] 조회 중: 법정동={lawd}, 계약년월={ym}")
        try:
            cache_by_lawd_ym[(lawd, ym)] = fetch_month_items(lawd, ym, SERVICE_KEY)
        except Exception as e:
            print(f"[WARN] {lawd}/{ym} 조회 실패: {e}")
            cache_by_lawd_ym[(lawd, ym)] = []
        time.sleep(0.25)

    output: dict[str, list[dict]] = {}
    for complex_name, lawd, tokens in TARGET_COMPLEXES:
        matched = []
        for ym in ym_list:
            for row in cache_by_lawd_ym.get((lawd, ym), []):
                norm_apt = re.sub(r"\s+", "", row["aptNm"]).lower()
                if any(re.sub(r"\s+", "", t).lower() in norm_apt for t in tokens):
                    matched.append({
                        "price": row["price"],
                        "regDate": row["regDate"],
                        "dealDate": row["dealDate"],
                        "floor": row["floor"],
                        "umdNm": row["umdNm"],
                        "area_info": f"전용 {row['exclusive_sqm']}㎡",
                    })
        matched.sort(key=lambda x: x.get("dealDate", ""), reverse=True)
        output[complex_name] = matched
        print(f"[MOLIT] {complex_name}: {len(matched)}건 매칭")

    with open("real_transactions.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print("[SAVED] real_transactions.json")


if __name__ == "__main__":
    main()
