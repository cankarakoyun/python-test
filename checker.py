"""
Restaurant Competitor Checker — link generator.

Given a DataFrame of restaurants, produces direct search URLs for each
platform. Verification is manual (user clicks each link to check).
"""
from __future__ import annotations

from urllib.parse import quote_plus

import pandas as pd


NAME_COL = "Company / Account"
STREET_COL = "Street"

PLATFORMS = [
    ("TrendyolGo", "Trendyol Go"),
    ("Getir", "Getir Yemek"),
    ("MigrosYemek", "Migros Yemek"),
    ("Yemeksepeti", "Yemeksepeti"),
]


def _google_site_search(name: str, extra_terms: str, site: str) -> str:
    q = f'"{name}" {extra_terms} site:{site}'
    return f"https://www.google.com/search?q={quote_plus(q)}"


def _direct_ys_search(name: str) -> str:
    return f"https://www.yemeksepeti.com/search?q={quote_plus(name)}"


def _direct_ty_search(name: str) -> str:
    return f"https://www.trendyol.com/sr?q={quote_plus(name)}&os=1"


def build_links(name: str, street: str = "") -> dict[str, str]:
    """Return a dict of search URLs for a single restaurant."""
    name = (name or "").strip()
    # Pull city/district hint from street if present (last 2 tokens often hold it)
    city_hint = ""
    if street:
        tail = street.split(",")[-2:]
        city_hint = " ".join(t.strip() for t in tail)

    return {
        "link_TrendyolGo":  _google_site_search(name, f"{city_hint} trendyol go yemek", "trendyol.com"),
        "link_Getir":       _google_site_search(name, f"{city_hint} getir yemek", "getir.com"),
        "link_MigrosYemek": _google_site_search(name, f"{city_hint} migros yemek", "migros.com.tr"),
        "link_Yemeksepeti": _direct_ys_search(name),
    }


def prepare_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """
    Augment the input DataFrame with:
      - link_* columns (search URLs) — one per platform
      - On_* boolean columns (False by default; user fills in)
      - Different_Branch_on_YS boolean
      - Notes column for free-text
    """
    if NAME_COL not in df.columns:
        raise ValueError(
            f"Excel'de '{NAME_COL}' kolonu yok. Mevcut kolonlar: {list(df.columns)}"
        )

    out = df.copy()

    # Normalise Phone to string to avoid float formatting in Excel output
    if "Phone" in out.columns:
        out["Phone"] = out["Phone"].apply(_phone_as_str)

    links = out.apply(
        lambda row: build_links(
            str(row.get(NAME_COL, "")),
            str(row.get(STREET_COL, "")) if STREET_COL in out.columns else "",
        ),
        axis=1,
        result_type="expand",
    )

    out = pd.concat([out, links], axis=1)

    # Default-False result columns
    out["On_TrendyolGo"] = False
    out["On_Getir"] = False
    out["On_MigrosYemek"] = False
    out["On_Yemeksepeti"] = False
    out["Different_Branch_on_YS"] = False
    out["Notes"] = ""
    return out


def _phone_as_str(x) -> str:
    if pd.isna(x):
        return ""
    s = str(x)
    # "9.023238e+11" -> "902323800000" etc.
    try:
        if "e" in s.lower() or s.endswith(".0"):
            return str(int(float(s)))
    except (ValueError, TypeError):
        pass
    return s


def summary(df: pd.DataFrame) -> dict[str, int]:
    """Quick stats on how many restaurants are marked present per platform."""
    return {
        "total": len(df),
        "On_TrendyolGo": int(df.get("On_TrendyolGo", pd.Series(dtype=bool)).sum()),
        "On_Getir": int(df.get("On_Getir", pd.Series(dtype=bool)).sum()),
        "On_MigrosYemek": int(df.get("On_MigrosYemek", pd.Series(dtype=bool)).sum()),
        "On_Yemeksepeti": int(df.get("On_Yemeksepeti", pd.Series(dtype=bool)).sum()),
        "Different_Branch_on_YS": int(
            df.get("Different_Branch_on_YS", pd.Series(dtype=bool)).sum()
        ),
    }
