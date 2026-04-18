"""
Restaurant Competitor Checker
==============================
Checks each restaurant in No_Delivery_Service_Restaurants.xlsx against:
  - Trendyol Go
  - Getir Yemek
  - Migros Yemek
  - Yemeksepeti (for different-branch detection)

Output: original data + boolean columns:
  On_TrendyolGo | On_Getir | On_MigrosYemek | Different_Branch_on_YS

Requirements:
    pip install pandas openpyxl requests beautifulsoup4 thefuzz python-Levenshtein selenium webdriver-manager

Usage:
    python restaurant_competitor_checker.py
    python restaurant_competitor_checker.py --input my_file.xlsx --output results.xlsx
    python restaurant_competitor_checker.py --mode selenium   # for JS-heavy pages
"""

import argparse
import time
import re
import logging
from pathlib import Path

import pandas as pd
import requests
from bs4 import BeautifulSoup
from thefuzz import fuzz

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)s  %(message)s")
log = logging.getLogger(__name__)

# ── Tunables ──────────────────────────────────────────────────────────────────
FUZZY_THRESHOLD   = 80   # 0–100; lower = more lenient matching
REQUEST_DELAY     = 1.5  # seconds between HTTP requests (be polite)
REQUEST_TIMEOUT   = 10   # seconds
MAX_RESULTS       = 5    # how many search results to compare per query

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


# ── Helpers ───────────────────────────────────────────────────────────────────

def normalise(text: str) -> str:
    """Lowercase, remove punctuation/extra spaces for fairer comparison."""
    if not isinstance(text, str):
        return ""
    text = text.lower()
    text = re.sub(r"[^\w\s]", " ", text, flags=re.UNICODE)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def fuzzy_match(query: str, candidates: list[str], threshold: int = FUZZY_THRESHOLD) -> bool:
    """Return True if any candidate is a fuzzy match for query."""
    q = normalise(query)
    for c in candidates:
        score = fuzz.token_set_ratio(q, normalise(c))
        if score >= threshold:
            log.debug("  ✓ matched '%s' ↔ '%s'  (score=%d)", query, c, score)
            return True
    return False


def get_soup(url: str, session: requests.Session) -> BeautifulSoup | None:
    """Fetch URL and return BeautifulSoup or None on error."""
    try:
        r = session.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT)
        r.raise_for_status()
        return BeautifulSoup(r.text, "html.parser")
    except requests.RequestException as e:
        log.warning("  HTTP error for %s: %s", url, e)
        return None


# ── Platform searchers ────────────────────────────────────────────────────────

def search_trendyol_go(name: str, session: requests.Session) -> bool:
    """
    Trendyol Go restaurant search via their JSON API.
    Endpoint discovered via browser DevTools (may need updating if Trendyol changes API).
    """
    query = name.split()[0]  # use first word to maximise results
    url = (
        f"https://public.trendyol.com/discovery-web-searchgw-service/api/v2/search/ty-go"
        f"?q={requests.utils.quote(query)}&pi=0&pricingGroupId=1"
    )
    try:
        r = session.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT)
        r.raise_for_status()
        data = r.json()
        # Results are typically under data.result.products or similar; adapt to actual schema
        products = data.get("result", {}).get("products", [])
        candidates = [p.get("name", "") for p in products[:MAX_RESULTS]]
        return fuzzy_match(name, candidates)
    except Exception as e:
        log.warning("  Trendyol Go API error for '%s': %s", name, e)
        # Fallback: scrape the web search page
        return _trendyol_scrape_fallback(name, session)


def _trendyol_scrape_fallback(name: str, session: requests.Session) -> bool:
    url = f"https://www.trendyol.com/sr?q={requests.utils.quote(name)}&boutiqueId=&merchantId="
    soup = get_soup(url, session)
    if not soup:
        return False
    # Product/restaurant name elements on Trendyol listing pages
    cards = soup.select(".prdct-desc-cntnr-name, .product-name, [data-id]")
    candidates = [c.get_text(strip=True) for c in cards[:MAX_RESULTS]]
    return fuzzy_match(name, candidates)


def search_getir(name: str, session: requests.Session) -> bool:
    """
    Getir Yemek search. Getir's frontend is React/Next.js; we hit their
    internal search API directly.
    """
    url = (
        f"https://getir.com/yemek/restoran/"
        f"?searchText={requests.utils.quote(name)}"
    )
    soup = get_soup(url, session)
    if not soup:
        return False
    # Getir renders restaurant names in <h3> or <p> inside restaurant cards
    cards = soup.select("h3, [class*='restaurantName'], [class*='restaurant-name']")
    candidates = [c.get_text(strip=True) for c in cards[:MAX_RESULTS]]
    if candidates:
        return fuzzy_match(name, candidates)

    # API fallback (discovered via DevTools; update city slug as needed)
    try:
        api_url = f"https://listing-external.getirapi.com/restaurants?q={requests.utils.quote(name)}&limit={MAX_RESULTS}"
        r = session.get(api_url, headers=HEADERS, timeout=REQUEST_TIMEOUT)
        r.raise_for_status()
        data = r.json()
        restaurants = data.get("data", data.get("restaurants", []))
        candidates = [res.get("name", "") for res in restaurants]
        return fuzzy_match(name, candidates)
    except Exception as e:
        log.warning("  Getir API fallback error for '%s': %s", name, e)
        return False


def search_migros_yemek(name: str, session: requests.Session) -> bool:
    """
    Migros Yemek restaurant search.
    """
    url = f"https://www.migrosyemek.com.tr/restoran-listesi?search={requests.utils.quote(name)}"
    soup = get_soup(url, session)
    if not soup:
        return False
    # Restaurant name selectors on Migros Yemek listing
    cards = soup.select(
        "[class*='restaurantName'], [class*='restaurant-name'], "
        "[class*='RestaurantCard'] h2, [class*='RestaurantCard'] h3"
    )
    candidates = [c.get_text(strip=True) for c in cards[:MAX_RESULTS]]
    return fuzzy_match(name, candidates)


def search_yemeksepeti(name: str, session: requests.Session) -> list[dict]:
    """
    Returns list of {name, address} dicts found on Yemeksepeti for a brand name.
    Used to detect same brand / different branch.
    """
    url = f"https://www.yemeksepeti.com/search?query={requests.utils.quote(name)}"
    soup = get_soup(url, session)
    results = []
    if not soup:
        return results

    # Yemeksepeti result cards — selectors may need tuning
    for card in soup.select(
        "[class*='RestaurantCard'], [class*='restaurant-card'], [data-testid*='restaurant']"
    )[:MAX_RESULTS * 2]:
        card_name = (
            card.select_one("[class*='name'], h3, h2, strong") or card
        ).get_text(strip=True)
        card_addr = (
            card.select_one("[class*='address'], [class*='Address'], [class*='location']") or ""
        )
        card_addr = card_addr.get_text(strip=True) if card_addr else ""
        results.append({"name": card_name, "address": card_addr})

    return results


def check_different_branch_ys(name: str, street: str, session: requests.Session) -> bool:
    """
    True if the brand name exists on Yemeksepeti but at a DIFFERENT address.
    Logic:
      1. Search YS for the brand name.
      2. If any result fuzzy-matches the name → brand is on YS.
      3. If none of those results fuzzy-matches the input street → different branch flag.
    """
    results = search_yemeksepeti(name, session)
    matching_brand = [r for r in results if fuzzy_match(name, [r["name"]])]
    if not matching_brand:
        return False  # brand not on YS at all

    # Check whether any matching brand result shares the same street
    same_street = any(
        fuzzy_match(street, [r["address"]], threshold=70)
        for r in matching_brand
        if r["address"]
    )
    return not same_street  # True = brand exists but on a different street


# ── Selenium fallback (optional, for heavily JS-rendered sites) ───────────────

def make_selenium_driver():
    """Create a headless Chrome driver. Only imported/called when --mode selenium."""
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from webdriver_manager.chrome import ChromeDriverManager
    from selenium.webdriver.chrome.service import Service

    opts = Options()
    opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument(f"user-agent={HEADERS['User-Agent']}")
    driver = webdriver.Chrome(
        service=Service(ChromeDriverManager().install()), options=opts
    )
    driver.implicitly_wait(5)
    return driver


def selenium_get_text(driver, url: str) -> str:
    driver.get(url)
    time.sleep(2)
    return driver.page_source


# ── Main pipeline ─────────────────────────────────────────────────────────────

def process_row(row: pd.Series, session: requests.Session, selenium_driver=None) -> dict:
    name   = str(row.get("Company / Account", "")).strip()
    street = str(row.get("Street", "")).strip()

    log.info("Processing: %s | %s", name, street)

    result = {
        "On_TrendyolGo":        False,
        "On_Getir":             False,
        "On_MigrosYemek":       False,
        "Different_Branch_on_YS": False,
    }

    try:
        result["On_TrendyolGo"]  = search_trendyol_go(name, session);     time.sleep(REQUEST_DELAY)
        result["On_Getir"]       = search_getir(name, session);            time.sleep(REQUEST_DELAY)
        result["On_MigrosYemek"] = search_migros_yemek(name, session);     time.sleep(REQUEST_DELAY)
        result["Different_Branch_on_YS"] = check_different_branch_ys(name, street, session)
        time.sleep(REQUEST_DELAY)
    except Exception as e:
        log.error("  Unexpected error for '%s': %s", name, e)

    return result


def run(input_path: str, output_path: str, mode: str = "requests"):
    df = pd.read_excel(input_path)

    # Normalise phone to string (avoid float formatting)
    if "Phone" in df.columns:
        df["Phone"] = df["Phone"].apply(
            lambda x: str(int(x)) if pd.notna(x) and str(x).replace(".0","").isdigit() else str(x)
        )

    log.info("Loaded %d rows from %s", len(df), input_path)

    session = requests.Session()
    session.headers.update(HEADERS)

    driver = make_selenium_driver() if mode == "selenium" else None

    records = []
    for _, row in df.iterrows():
        records.append(process_row(row, session, driver))

    if driver:
        driver.quit()

    result_df = pd.concat([df, pd.DataFrame(records, index=df.index)], axis=1)

    result_df.to_excel(output_path, index=False)
    log.info("✅  Results saved to %s", output_path)

    # Quick summary
    print("\n── Summary ──────────────────────────────────────")
    for col in ["On_TrendyolGo", "On_Getir", "On_MigrosYemek", "Different_Branch_on_YS"]:
        n = result_df[col].sum()
        print(f"  {col:<30} {n:>4} / {len(result_df)}")
    print("─────────────────────────────────────────────────\n")


# ── CLI ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Restaurant Competitor Checker")
    parser.add_argument("--input",  default="No_Delivery_Service_Restaurants.xlsx")
    parser.add_argument("--output", default="restaurant_results.xlsx")
    parser.add_argument(
        "--mode", choices=["requests", "selenium"], default="requests",
        help="'requests' uses BS4 (fast, ~2 req/s). 'selenium' uses headless Chrome for JS pages."
    )
    parser.add_argument("--fuzzy-threshold", type=int, default=FUZZY_THRESHOLD,
                        help="Fuzzy match score 0-100 (default 80)")
    args = parser.parse_args()

    FUZZY_THRESHOLD = args.fuzzy_threshold
    run(args.input, args.output, args.mode)
