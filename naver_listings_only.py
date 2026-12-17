import json
import re
import sys
import time

try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HOME_URL = "https://fin.land.naver.com/"

# (검색어, 동 힌트, 매칭 토큰, 표시명/저장명)
TARGET_COMPLEXES = [
    ("목동센트럴아이파크위브", "신월동", ["목동센트럴아이파크위브", "센트럴아이파크위브", "목센아"], "목센아"),
    ("서리풀e편한세상", "방배동", ["서리풀", "e편한세상"], "서리풀e편한세상"),
    ("잠실트리지움", "잠실동", ["트리지움"], "잠실트리지움"),
    ("잠실레이크팰리스", "잠실동", ["레이크팰리스"], "잠실레이크팰리스"),
    ("방배현대1차", "방배동", ["방배현대1차", "현대1차", "현대홈타운1차"], "방배현대1차"),
    ("방배현대홈타운2차", "방배동", ["현대홈타운2차", "현대홈타운 2차"], "방배현대홈타운2차"),
    ("방배롯데캐슬아르떼", "방배동", ["롯데캐슬아르떼", "아르떼"], "방배롯데캐슬아르떼"),
]

# 가격순 버튼 클릭을 생략할 단지 (표시명 기준)
NO_PRICE_SORT_COMPLEXES = {
    "서리풀e편한세상",
}

# 면적 팝업 없이 조회 후 DOM에서 필터링할 단지 (표시명 기준)
NO_POPUP_AREA_COMPLEXES = {
    "목센아",
    "서리풀e편한세상",
}

# 특정 면적(공급㎡ 또는 세대수 키워드)이 고정된 단지 (표시명 기준)
COMPLEX_AREA_KEYWORDS = {
    "잠실트리지움": ("110", "2402"),
    "잠실레이크팰리스": ("114", "1012"),
}

DEFAULT_30PY_SUPPLY_SQM = {
    "목센아": 110.0,
    "잠실트리지움": 110.0,
    "잠실레이크팰리스": 114.8,
    "방배현대1차": 109.0,
    "방배현대홈타운2차": 108.0,
    "서리풀e편한세상": 115.0,
    "방배롯데캐슬아르떼": 115.0,
}

MAX_MATCHED_ARTICLES = 20


def extract_price_display(text: str) -> str:
    """
    '매매 25억 9,000', '25억 9,000만', '26억', '26억 5,000' 같은 문자열에서
    억 + 천/만 단위까지 끊기지 않고 추출합니다.
    """
    if not text:
        return ""
    m = re.search(r"(\d+\s*억(?:\s*[\d,]+(?:\s*만)?)?)", text)
    if m:
        raw_p = re.sub(r"\s+", " ", m.group(1)).strip()
        if re.search(r"\d+\s*억\s+[\d,]+$", raw_p) and not raw_p.endswith("만"):
            return f"{raw_p}만"
        return raw_p

    m_man = re.search(r"([\d,]+)\s*만?", text)
    if m_man:
        return f"{m_man.group(1)}만"
    return ""


def parse_price_to_won(price_str: str) -> int:
    if not price_str:
        return 10**15
    s = str(price_str).strip()
    m = re.search(r"(\d+)\s*억\s*([\d,]+)?", s)
    if m:
        eok = int(m.group(1))
        man = int(m.group(2).replace(",", "")) if m.group(2) else 0
        return eok * 100_000_000 + man * 10_000
    digits = "".join(ch for ch in s if ch.isdigit())
    if not digits:
        return 10**15
    val = int(digits)
    if 10_000 <= val < 1_000_000:
        return val * 10_000
    return val


def is_target_listing(supply_sqm: float, exclusive_sqm: float, display_name: str = "") -> bool:
    """
    목센아는 33평대(공급 109~111㎡, <112.0 / 또는 공급 누락 시 전용 84~86㎡ 미만)만 필터링합니다.
    그 외 단지는 공급 30평대(100~129㎡) 또는 전용 84㎡대(80~89㎡)를 확인합니다.
    """
    if display_name == "목센아":
        if supply_sqm > 0:
            return 109.0 <= supply_sqm < 112.0
        if exclusive_sqm > 0:
            return 84.0 <= exclusive_sqm < 86.0
        return False

    if 100.0 <= supply_sqm < 130.0:
        return True
    if 80.0 <= exclusive_sqm < 90.0 and (supply_sqm == 0.0 or supply_sqm < 130.0):
        return True
    return False


def maximize_browser_window(page):
    try:
        cdp = page.context.new_cdp_session(page)
        win = cdp.send("Browser.getWindowForTarget")
        window_id = win.get("windowId")
        if window_id is not None:
            cdp.send(
                "Browser.setWindowBounds",
                {
                    "windowId": window_id,
                    "bounds": {"windowState": "maximized"},
                },
            )
            print(f"       window maximized (windowId={window_id})")
    except Exception as e:
        print(f"       [WARN] window maximize fallback: {e}")


def click_search_area(page) -> bool:
    sels = [
        "button:has-text('단지, 주소, 지하철, 초등학교 검색')",
        "[class*='SearchCapsule-module_article']",
        "text=단지, 주소, 지하철, 초등학교 검색",
    ]
    for sel in sels:
        try:
            loc = page.locator(sel).first
            if loc.is_visible(timeout=2000):
                box = loc.bounding_box()
                loc.click(timeout=5000)
                time.sleep(0.6)
                if box:
                    page.mouse.click(box["x"] + box["width"] * 0.45, box["y"] + box["height"] * 0.5)
                    time.sleep(0.5)
                return True
        except Exception:
            pass

    page.mouse.click(339, 32)
    time.sleep(0.6)
    return True


def click_top_sale_summary_button(page) -> bool:
    sale_summary = page.evaluate("""() => {
        const cands = [];
        for (const el of document.querySelectorAll('button, a, div, span, li')) {
            const r = el.getBoundingClientRect();
            if (r.x < 10 || r.x > 700 || r.y < 180 || r.y > 700) continue;
            if (r.width < 25 || r.width > 260 || r.height < 18 || r.height > 100) continue;
            const txt = (el.innerText || '').trim().replace(/\\s+/g, ' ');
            if (/^매매\\s*\\d+$/.test(txt)) {
                cands.push({
                    area: r.width * r.height,
                    x: Math.round(r.x + r.width / 2),
                    y: Math.round(r.y + r.height / 2),
                    txt
                });
            }
        }
        cands.sort((a, b) => a.area - b.area);
        return cands[0] || null;
    }""")
    if sale_summary:
        print(f"       clicking top sale button: '{sale_summary['txt']}' @ ({sale_summary['x']}, {sale_summary['y']})")
        page.mouse.click(sale_summary["x"], sale_summary["y"])
        return True
    return False


def find_top_area_button(page, expected_keys=()) -> dict | None:
    return page.evaluate("""(keys) => {
        const cands = [];
        for (const el of document.querySelectorAll('button, a, div, span')) {
            const r = el.getBoundingClientRect();
            if (r.width <= 0 || r.height <= 0) continue;
            if (r.x < 80 || r.x > 650 || r.y < 180 || r.y > 375) continue;
            if (r.width < 24 || r.width > 220 || r.height < 16 || r.height > 65) continue;
            const txt = (el.innerText || '').trim().replace(/\\s+/g, ' ');
            if (!txt || txt.length > 30) continue;
            if (/매매|억|만|동|층|향|세대|인테리어|전체동|가격|전세|월세|랭킹|최신순|인기순/.test(txt)) continue;

            const norm = txt.replace(/,/g, '');
            const matchedKey = keys.some(k => norm.includes(k));
            const is30sSqm = /10\\d㎡|11\\d㎡|12\\d㎡|\\(84\\)/.test(norm);
            const isAreaBtn = txt.includes('전체면적') || (txt.includes('면적') && (txt.includes('∨') || txt.includes('∧')));
            if (isAreaBtn || matchedKey || is30sSqm) {
                const hasChildMatch = Array.from(el.children || []).some(ch => {
                    const cr = ch.getBoundingClientRect();
                    const ct = (ch.innerText || '').trim().replace(/\\s+/g, ' ');
                    return cr.width > 0 && cr.height > 0 && (ct.includes('전체면적') || ct.includes('면적') || ct.includes('㎡'));
                });
                if (!hasChildMatch) {
                    cands.push({
                        area: r.width * r.height,
                        x: Math.round(r.x + r.width / 2),
                        y: Math.round(r.y + r.height / 2),
                        txt
                    });
                }
            }
        }
        cands.sort((a, b) => a.area - b.area);
        return cands[0] || null;
    }""", list(expected_keys))


def is_area_popup_open(page) -> bool:
    return bool(page.evaluate("""() => {
        for (const el of document.querySelectorAll('button, label, div, span, li')) {
            const r = el.getBoundingClientRect();
            if (r.width <= 0 || r.height <= 0) continue;
            const txt = (el.innerText || '').trim().replace(/\\s+/g, ' ');
            if (txt.includes('유사면적 묶기') || txt.includes('공급면적 기준')) {
                return true;
            }
        }
        return false;
    }"""))


def click_area_filter_open(page, expected_keys) -> bool:
    for attempt in range(1, 4):
        btn = find_top_area_button(page, expected_keys)
        if btn:
            print(f"       [AREA] 시도#{attempt} 상단 면적 버튼 클릭: '{btn['txt']}' @ ({btn['x']}, {btn['y']})")
            page.mouse.click(btn["x"], btn["y"])
            time.sleep(0.9)
            if is_area_popup_open(page):
                print("       [AREA] 팝업 열림 확인!")
                return True
        try:
            loc = page.locator("button:has-text('전체면적')").first
            if loc.is_visible(timeout=800):
                box = loc.bounding_box()
                if box and 80 <= box["x"] <= 650 and 180 <= box["y"] <= 375:
                    loc.click(timeout=2000)
                    time.sleep(0.9)
                    if is_area_popup_open(page):
                        print("       [AREA] locator 클릭으로 팝업 열림 확인!")
                        return True
        except Exception:
            pass
    print("       [WARN] 전체면적 팝업이 열리지 않았습니다.")
    return False


def click_similar_area_bundle(page) -> bool:
    similar_btn = page.evaluate("""() => {
        const cands = [];
        for (const el of document.querySelectorAll('button, label, div, span, li')) {
            const r = el.getBoundingClientRect();
            if (r.width <= 0 || r.height <= 0) continue;
            if (r.width < 30 || r.width > 320 || r.height < 14 || r.height > 90) continue;
            const txt = (el.innerText || '').trim().replace(/\\s+/g, ' ');
            if (txt.includes('유사면적 묶기')) {
                cands.push({
                    area: r.width * r.height,
                    x: Math.round(r.x + r.width / 2),
                    y: Math.round(r.y + r.height / 2),
                    txt
                });
            }
        }
        cands.sort((a, b) => a.area - b.area);
        return cands[0] || null;
    }""")
    if similar_btn:
        print(f"       [AREA] '유사면적 묶기' 클릭: '{similar_btn['txt']}' @ ({similar_btn['x']}, {similar_btn['y']})")
        page.mouse.click(similar_btn["x"], similar_btn["y"])
        time.sleep(0.9)
        return True

    print("       [WARN] '유사면적 묶기' 버튼을 찾지 못했습니다.")
    return False


def get_area_rows_in_popup(page) -> list[dict]:
    return page.evaluate("""() => {
        const rows = [];
        for (const el of document.querySelectorAll('button, li, label, div')) {
            const r = el.getBoundingClientRect();
            if (r.width <= 0 || r.height <= 0) continue;
            if (r.x < 100 || r.x > 800 || r.y < 320 || r.y > 950) continue;
            if (r.width < 120 || r.width > 520 || r.height < 28 || r.height > 90) continue;
            const txt = (el.innerText || '').trim().replace(/\\s+/g, ' ');
            if (!txt || txt.length > 50) continue;
            if (
                txt.includes('세대') &&
                (txt.startsWith('전체면적') || txt.includes('㎡'))
            ) {
                const hasChildRow = Array.from(el.children || []).some(ch => {
                    const cr = ch.getBoundingClientRect();
                    const ct = (ch.innerText || '').trim().replace(/\\s+/g, ' ');
                    return cr.height >= 28 && ct.includes('세대') && (ct.startsWith('전체면적') || ct.includes('㎡'));
                });
                if (!hasChildRow) {
                    rows.push({
                        txt,
                        norm: txt.replace(/,/g, ''),
                        x: Math.round(r.x + r.width / 2),
                        y: Math.round(r.y + r.height / 2),
                        w: Math.round(r.width),
                        h: Math.round(r.height)
                    });
                }
            }
        }
        return rows;
    }""")


def close_area_popup_and_verify(page, expected_keys) -> bool:
    for attempt in range(1, 4):
        top_btn = find_top_area_button(page, expected_keys)
        if not top_btn:
            print("       [WARN] 팝업 닫기용 상단 면적 버튼을 찾지 못했습니다.")
            return False

        print(f"       [AREA] 닫기 시도#{attempt} 상단 버튼 클릭: '{top_btn['txt']}' @ ({top_btn['x']}, {top_btn['y']})")
        page.mouse.click(top_btn["x"], top_btn["y"])
        time.sleep(1.0)

        popup_still_open = is_area_popup_open(page)
        after_btn = find_top_area_button(page, expected_keys)
        after_txt = after_btn["txt"] if after_btn else ""
        print(f"       [AREA] 닫기 후 팝업 열림={popup_still_open}, 상단 버튼 문구='{after_txt}'")

        if not popup_still_open and "전체면적" not in after_txt:
            print(f"       [AREA] 팝업 닫힘 및 상단 면적 표시 전환 확인 완료 ('{after_txt}')!")
            return True

    print("       [WARN] 상단 버튼 클릭 후 팝업이 닫히거나 대상 면적으로 바뀌지 않았습니다.")
    return False


def select_target_area_in_popup(page, display_name: str) -> bool:
    if display_name in NO_POPUP_AREA_COMPLEXES:
        print(f"       [AREA] {display_name}: 면적 팝업 생략 -> 스크롤 수집 후 조건에 맞게 필터링")
        return True

    expected_keys = COMPLEX_AREA_KEYWORDS.get(display_name, ())
    if not click_area_filter_open(page, expected_keys):
        return False

    click_similar_area_bundle(page)

    rows = get_area_rows_in_popup(page)
    print(f"       [AREA] 팝업 내 면적 행 개수: {len(rows)}")
    for r in rows:
        print(f"              - '{r['txt']}' @ ({r['x']}, {r['y']})")

    all_row = next((r for r in rows if r["txt"].startswith("전체면적")), None)
    if all_row:
        print(f"       [AREA] '전체면적' 클릭해 전체 해제: '{all_row['txt']}' @ ({all_row['x']}, {all_row['y']})")
        page.mouse.click(all_row["x"], all_row["y"])
        time.sleep(0.7)

    rows_after = get_area_rows_in_popup(page)
    target_rows = []

    if expected_keys:
        target_rows = [r for r in rows_after if any(k in r["norm"] for k in expected_keys)]
    else:
        for r in rows_after:
            if r["txt"].startswith("전체면적"):
                continue
            m_sqm = re.search(r"(\d+(?:\.\d+)?)\s*㎡", r["norm"])
            sqm_val = float(m_sqm.group(1)) if m_sqm else 0.0
            if (100.0 <= sqm_val < 130.0) or "(84)" in r["norm"]:
                target_rows.append(r)

    if not target_rows:
        print(f"       [WARN] {display_name}의 30평대 면적 항목을 찾지 못해 팝업을 닫고 전체에서 필터링합니다.")
        top_btn = find_top_area_button(page, expected_keys)
        if top_btn:
            page.mouse.click(top_btn["x"], top_btn["y"])
            time.sleep(0.8)
        return False

    chosen_keys = []
    for chosen in target_rows:
        print(f"       [AREA] 대상 면적 선택 클릭: '{chosen['txt']}' @ ({chosen['x']}, {chosen['y']})")
        page.mouse.click(chosen["x"], chosen["y"])
        time.sleep(0.7)
        m_num = re.search(r"(\d+)\s*㎡", chosen["norm"])
        if m_num:
            chosen_keys.append(m_num.group(1))

    verify_keys = expected_keys if expected_keys else tuple(chosen_keys)
    return close_area_popup_and_verify(page, verify_keys)


def click_price_sort_button(page) -> bool:
    sort_cand = page.evaluate("""() => {
        const cands = [];
        for (const el of document.querySelectorAll('button, a, span, li, div')) {
            const r = el.getBoundingClientRect();
            if (r.width < 18 || r.height < 12 || r.width > 220 || r.height > 80) continue;
            if (r.x > 750 || r.y < 240 || r.y > 750) continue;
            const txt = (el.innerText || '').trim().replace(/\\s+/g, '');
            if (txt === '가격순' || txt === '가격순↓' || txt.includes('낮은가격순')) {
                cands.push({
                    area: r.width * r.height,
                    x: Math.round(r.x + r.width / 2),
                    y: Math.round(r.y + r.height / 2),
                    txt
                });
            }
        }
        cands.sort((a, b) => a.area - b.area);
        return cands[0] || null;
    }""")
    if not sort_cand:
        print("       [WARN] '가격순' 버튼을 찾지 못했습니다.")
        return False

    print(f"       clicking sort: '{sort_cand['txt']}' @ ({sort_cand['x']}, {sort_cand['y']})")
    page.mouse.click(sort_cand["x"], sort_cand["y"])
    time.sleep(1.5)
    return True


def read_visible_dom_articles(page, display_name: str) -> list[dict]:
    raw_cards = page.evaluate("""() => {
        const cards = [];
        for (const el of document.querySelectorAll('li, a, div')) {
            const r = el.getBoundingClientRect();
            if (r.width < 220 || r.width > 700 || r.height < 75 || r.height > 260) continue;
            if (r.x < 10 || r.x > 720 || r.y < 260 || r.y > 1100) continue;
            const txt = (el.innerText || '').trim();
            if (!txt || txt.length > 260) continue;
            if (!txt.includes('매매')) continue;
            if (!txt.includes('억') && !txt.includes('만')) continue;

            const hasSmallerCard = Array.from(el.querySelectorAll('li, a, div')).some(ch => {
                const cr = ch.getBoundingClientRect();
                const ct = (ch.innerText || '').trim();
                return ch !== el && cr.height >= 75 && cr.width >= 220 && ct.includes('매매') && (ct.includes('억') || ct.includes('만'));
            });
            if (!hasSmallerCard) {
                cards.push({
                    y: Math.round(r.y),
                    text: txt.replace(/\\s+/g, ' ')
                });
            }
        }
        cards.sort((a, b) => a.y - b.y);
        return cards;
    }""")

    parsed = []
    for c in raw_cards:
        t = c["text"]
        dong_m = re.search(r"(\d+동)", t)
        dong_name = dong_m.group(1).replace("동", "") if dong_m else ""

        price_str = extract_price_display(t)

        sqm_m = re.search(r"(\d+(?:\.\d+)?)\s*㎡", t)
        supply_sqm = float(sqm_m.group(1)) if sqm_m else 0.0

        ex_m = re.search(r"전용\s*(\d+(?:\.\d+)?)", t)
        exclusive_sqm = float(ex_m.group(1)) if ex_m else 0.0

        if not is_target_listing(supply_sqm, exclusive_sqm, display_name):
            continue

        if supply_sqm == 0.0 and 80.0 <= exclusive_sqm < 90.0:
            supply_sqm = DEFAULT_30PY_SUPPLY_SQM.get(display_name, 110.0)

        supply_py = round(supply_sqm / 3.305785, 2) if supply_sqm > 0 else 0.0
        exclusive_py = round(exclusive_sqm / 3.305785, 2) if exclusive_sqm > 0 else 0.0

        floor_m = re.search(r"([저고중\d]+/\d+층)", t)
        dir_m = re.search(r"([남북동서]+향)", t)
        floor_dir = " / ".join([x for x in [floor_m.group(1) if floor_m else "", dir_m.group(1) if dir_m else ""] if x])

        reg_m = re.search(r"((?:20)?\d{2}[.\-/]\d{1,2}[.\-/]\d{1,2}\.?)", t)
        if not reg_m:
            reg_m = re.search(r"(?:확인매물|등록|확인)\s*(\d{1,2}[.\-/]\d{1,2}\.?)", t)
        reg_date = reg_m.group(1).rstrip(".") if reg_m else ""

        parsed.append({
            "query": display_name,
            "complexName": display_name,
            "complexNumber": None,
            "articleNumber": "",
            "tradeType": "A1",
            "dongName": dong_name,
            "floor_dir": floor_dir,
            "supply_sqm": supply_sqm,
            "exclusive_sqm": exclusive_sqm,
            "supply_py": supply_py,
            "exclusive_py": exclusive_py,
            "price": price_str,
            "regDate": reg_date,
            "_raw": t,
        })
    return parsed


def collect_dom_articles_with_scroll(page, display_name: str) -> list[dict]:
    collected = []
    seen = set()
    max_down_steps = 16 if display_name == "목센아" else 10

    def harvest(tag: str):
        items = read_visible_dom_articles(page, display_name)
        added = 0
        for it in items:
            sig = f"{it['dongName']}|{it['price']}|{it['supply_sqm']}|{it['floor_dir']}|{it['_raw'][:45]}"
            if sig not in seen:
                seen.add(sig)
                clean = {k: v for k, v in it.items() if k != "_raw"}
                collected.append(clean)
                added += 1
                print(
                    f"       [DOM:{tag}] #{len(collected):02d} {clean['complexName']} | {clean['dongName']}동 | "
                    f"가격:{clean['price'] or '-'} | {clean['floor_dir'] or '-'} | "
                    f"공급 {clean['supply_py']}평({clean['supply_sqm']}㎡) / 전용 {clean['exclusive_py']}평({clean['exclusive_sqm']}㎡)"
                )
        return added

    harvest("TOP0")

    for step in range(1, max_down_steps):
        page.evaluate("""() => {
            for (const el of document.querySelectorAll('div, section, ul')) {
                const r = el.getBoundingClientRect();
                if (r.x > 720 || r.width < 200 || r.height < 200) continue;
                const style = window.getComputedStyle(el);
                if ((style.overflowY === 'auto' || style.overflowY === 'scroll') && el.scrollHeight > el.clientHeight + 20) {
                    el.scrollTop = Math.min(el.scrollHeight, el.scrollTop + 700);
                }
            }
        }""")
        page.mouse.move(280, 650)
        page.mouse.wheel(0, 700)
        time.sleep(1.2)
        harvest(f"DOWN#{step}")
        if len(collected) >= MAX_MATCHED_ARTICLES + 10:
            break

    print("       [DOM:UP] 상단으로 다시 스크롤하며 누락 매물 재확인...")
    for up_step in range(1, 10):
        page.evaluate("""() => {
            for (const el of document.querySelectorAll('div, section, ul')) {
                const r = el.getBoundingClientRect();
                if (r.x > 720 || r.width < 200 || r.height < 200) continue;
                const style = window.getComputedStyle(el);
                if ((style.overflowY === 'auto' || style.overflowY === 'scroll') && el.scrollHeight > el.clientHeight + 20) {
                    el.scrollTop = Math.max(0, el.scrollTop - 800);
                }
            }
        }""")
        page.mouse.move(280, 650)
        page.mouse.wheel(0, -800)
        time.sleep(1.1)
        harvest(f"UP#{up_step}")

    collected.sort(key=lambda x: parse_price_to_won(x.get("price", "")))
    return collected[:MAX_MATCHED_ARTICLES]


def pick_best_candidate(cands: list[dict], query: str, dong_hint: str) -> dict | None:
    q_compact = query.replace(" ", "")
    phase_match = re.search(r"(\d+차)", q_compact)
    req_phase = phase_match.group(1) if phase_match else ""

    scored = []
    for c in cands:
        if c["tag"] not in ("button", "li"):
            continue
        txt_compact = c["txt"].replace(" ", "")
        if req_phase and req_phase not in txt_compact:
            continue
        score = 0
        if dong_hint and dong_hint in c["txt"]:
            score += 10
        if req_phase and req_phase in txt_compact:
            score += 20
        if any(w in txt_compact for w in ("목동센트럴", "아이파크위브", "현대", "현대홈타운", "트리지움", "레이크팰리스", "서리풀", "e편한세상", "아르떼")):
            score += 5
        scored.append((score, c))

    if scored:
        scored.sort(key=lambda item: item[0], reverse=True)
        return scored[0][1]

    for c in cands:
        if c["tag"] in ("button", "li") and dong_hint in c["txt"]:
            return c
    return next((c for c in cands if c["tag"] in ("button", "li")), cands[0] if cands else None)


def collect_for_complex(page, query: str, dong_hint: str, name_tokens: list[str], display_name: str) -> list[dict]:
    click_search_area(page)
    page.keyboard.press("Control+A")
    page.keyboard.press("Backspace")
    page.keyboard.type(query, delay=100)
    time.sleep(2.4)

    cands = page.evaluate("""(q) => {
        const out = [];
        for (const el of document.querySelectorAll('button, li, a, div')) {
            const r = el.getBoundingClientRect();
            if (r.width < 50 || r.height < 20) continue;
            const txt = (el.innerText || '').trim().replace(/\\s+/g, ' ');
            if (!txt || txt.length > 100) continue;
            if (r.y > 65 && r.y < 320 && (txt.includes('아파트') || txt.includes('주상복합') || txt.includes(q.slice(0, 4)))) {
                out.push({
                    tag: el.tagName.toLowerCase(),
                    txt: txt.slice(0, 70),
                    x: Math.round(r.x + r.width / 2),
                    y: Math.round(r.y + r.height / 2)
                });
            }
        }
        return out;
    }""", query)

    target = pick_best_candidate(cands, query, dong_hint)

    if target:
        print(f"       selecting: {target['txt'][:45]} ({target['x']}, {target['y']})")
        page.mouse.click(target["x"], target["y"])
        time.sleep(2.8)
    else:
        print(f"       no candidate for '{query}', pressing Enter")
        page.keyboard.press("Enter")
        time.sleep(2.8)

    if click_top_sale_summary_button(page):
        time.sleep(2.4)

    if display_name in NO_PRICE_SORT_COMPLEXES:
        print(f"       [SORT] {display_name}: 가격순 버튼 생략 -> 매매 전체 스크롤 수집 후 30평대 필터링")
    else:
        click_price_sort_button(page)

    select_target_area_in_popup(page, display_name)
    time.sleep(1.2)

    return collect_dom_articles_with_scroll(page, display_name)


def save_outputs(all_rows: list[dict]):
    with open("listings_30pyeong.json", "w", encoding="utf-8") as f:
        json.dump(all_rows, f, ensure_ascii=False, indent=2)


def run_all(playwright_browser):
    all_filtered = []

    ua = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    )
    context = playwright_browser.new_context(
        user_agent=ua,
        locale="ko-KR",
        viewport=None,
    )
    init_js = (
        "Object.defineProperty(navigator, 'webdriver', "
        "{ get: () => undefined });"
    )
    context.add_init_script(init_js)
    page = context.new_page()

    try:
        print("   [1] Opening home...")
        page.goto(HOME_URL, wait_until="domcontentloaded", timeout=30000)
        maximize_browser_window(page)
        time.sleep(2.5)

        for idx, (query, dong_hint, tokens, display_name) in enumerate(TARGET_COMPLEXES, start=1):
            mode_desc = "33평(109~111㎡)만" if display_name == "목센아" else "공급 30평대"
            print(f"\n   [{idx}/{len(TARGET_COMPLEXES)}] Collecting 매매 ({mode_desc}, 최대 {MAX_MATCHED_ARTICLES}개): {display_name} / 검색어={query} ({dong_hint})")
            rows = collect_for_complex(page, query, dong_hint, tokens, display_name)
            print(f"       -> {len(rows)} listings selected")
            for r in rows:
                print(
                    f"          * {r['complexName']} | {r['dongName']}동 | "
                    f"가격:{r['price'] or '-'} | {r['floor_dir'] or '-'} | "
                    f"공급 {r['supply_py']}평({r['supply_sqm']}㎡) / 전용 {r['exclusive_py']}평({r['exclusive_sqm']}㎡)"
                )
            all_filtered.extend(rows)
            time.sleep(1.0)

        save_outputs(all_filtered)
        print(f"\n   [DONE] Total saved 매매 listings: {len(all_filtered)}")
        print("   [SAVED] listings_30pyeong.json")

    except Exception as e:
        print(f"   [ERR] {type(e).__name__}: {e}")
    finally:
        time.sleep(1.5)
        context.close()


def main():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        print(f"[ERROR] playwright import failed: {e}")
        return

    with sync_playwright() as p:
        args = [
            "--disable-blink-features=AutomationControlled",
            "--start-maximized",
            "--window-position=0,0",
        ]
        try:
            browser = p.chromium.launch(
                headless=False,
                channel="chrome",
                args=args,
            )
        except Exception:
            browser = p.chromium.launch(
                headless=False,
                args=args,
            )

        try:
            run_all(browser)
        finally:
            browser.close()
    print("[INFO] Done.")


if __name__ == "__main__":
    main()
