"""
Date-wise completed order analytics with source filtering (Online/Outlet).
"""

from __future__ import annotations

import re
from typing import Any, Optional

import pandas as pd

from src.config.constants import SHIPPED_STATUSES

WALKIN_CUSTOMER_PATTERN = re.compile(
    r"\bwalk[- ]?in\b|\bwalkin\b|ওয়াক[- ]?ইন|ওয়াকইন", re.IGNORECASE
)


def is_walkin_customer(name: Any) -> bool:
    """Check if customer name represents an anonymous walk-in outlet customer.

    Matches variations such as 'Walk-in Customer', 'Walk In Customer', 'walk-in',
    'Walkin', and Bengali equivalents.
    """
    if not name or pd.isna(name):
        return False
    s = str(name).strip()
    if not s or s.lower() in ("nan", "none", "null", "undefined"):
        return False
    return bool(WALKIN_CUSTOMER_PATTERN.search(s))


def detect_source_column(df: pd.DataFrame) -> Optional[str]:
    """
    Detect which column indicates order source (online vs outlet).
    Checks for common meta keys and column patterns.
    """
    # Direct column matches
    source_candidates = [
        "Order Source",
        "Source",
        "sales_channel",
        "Sales Channel",
        "order_source",
        "OrderSource",
        "fulfillment_source",
        "Fulfillment Source",
    ]
    for col in source_candidates:
        if col in df.columns:
            return col

    # Check for meta_data columns that might contain source
    meta_candidates = [
        "_order_source",
        "_sales_channel",
        "_fulfillment_source",
        "_source",
        "source",
    ]
    for col in meta_candidates:
        if col in df.columns:
            return col

    return None


OUTLET_PAYMENT_METHODS = frozenset(
    {
        "cash",
        "ucb",
        "city bank",
        "ebl",
        "brac",
        "split: bkash + cash",
        "pos",
        "card swipe",
        "counter cash",
        "store cash",
        "retail cash",
    }
)

ONLINE_PAYMENT_KEYWORDS = (
    "cash on delivery",
    "pay online",
    "checkout",
    "ecom",
    "bkash",
    "nagad",
    "rocket",
    "sslcommerz",
    "shurjopay",
    "amaropay",
)


def has_blank_phone(row: Any) -> bool:
    """Check if row/dict has phone column(s) present and all of them are blank/empty."""
    keys = getattr(row, "index", None)
    if keys is None and isinstance(row, dict):
        keys = row.keys()
    if keys is None:
        return False

    candidate_cols = [
        "Phone (Billing)",
        "Billing Phone",
        "Phone",
        "Customer Phone",
        "phone",
        "billing_phone",
        "Phone Number",
        "phone_number",
    ]
    phone_cols = [c for c in candidate_cols if c in keys]
    if not phone_cols:
        return False

    for col in phone_cols:
        val = row.get(col) if hasattr(row, "get") else row[col]
        if pd.notna(val):
            s = str(val).strip()
            if s and s.lower() not in ("nan", "none", "null", "undefined"):
                return False
    return True


BLANK_ADDRESS_STRINGS = frozenset(
    {
        "",
        "nan",
        "none",
        "null",
        "undefined",
        "n/a",
        "na",
        "-",
        "--",
        ".",
        "address not provided",
        "address missing",
        "missing",
        "unknown",
        "no address",
        "not provided",
        "nil",
        "0",
    }
)

CANDIDATE_ADDRESS_COLS = (
    # Shipping address variants
    "Shipping Address 1",
    "Shipping Address 2",
    "Shipping Address",
    "Address 1&2 (Shipping)",
    "Address (Shipping)",
    "shipping_address_1",
    "shipping_address_2",
    "shipping_address",
    "Shipping_Address",
    # Billing address variants
    "Billing Address 1",
    "Billing Address 2",
    "Billing Address",
    "Address 1&2 (Billing)",
    "Address (Billing)",
    "billing_address_1",
    "billing_address_2",
    "billing_address",
    "Billing_Address",
    # Generic / export / courier address variants
    "Address",
    "Address 1",
    "Address 2",
    "address",
    "address_1",
    "address_2",
    "Delivery Address",
    "Customer Address",
    "Street Address",
    "RecipientAddress(*)",
    "Recipient Address",
    "recipient_address",
    "Full Address",
)


def has_blank_address(row: Any) -> bool:
    """Check if row/dict has address column(s) present and all of them are blank/empty/missing.

    If no address columns are present in the row/dict, returns False (backward compatibility
    for minimal synthetic fixtures without address columns).
    """
    keys = getattr(row, "index", None)
    if keys is None and isinstance(row, dict):
        keys = row.keys()
    if keys is None:
        return False

    addr_cols = [c for c in CANDIDATE_ADDRESS_COLS if c in keys]
    if not addr_cols:
        return False

    for col in addr_cols:
        val = row.get(col) if hasattr(row, "get") else row[col]
        if pd.notna(val):
            s = str(val).strip()
            if s and s.lower() not in BLANK_ADDRESS_STRINGS:
                return False
    return True


def classify_order_source(
    row: pd.Series,
    source_col: Optional[str] = None,
) -> str:
    """
    Classify an order as 'Online' (website/ecom checkout) or 'Outlet' (physical store/POS).

    Classification priority:
    0. Walk-in / Blank Phone / Blank Address check: 'Walk-in Customer' orders, orders with blank phone
       numbers, or orders without delivery address are physical outlet sales (online checkout orders require
       both customer phone and delivery address).
    1. Explicit source column ('Order Source', 'Source', 'sales_channel', 'Created via', etc.)
       Only online checkout orders are considered 'Online'; non-checkout channels ('pos', 'admin',
       'rest-api', 'wepos', 'manual') are 'Outlet'.
    2. Order ID / Order Number suffix (e.g. ' c' = Cumilla, ' w' = Wari, ' s' = Sylhet)
    3. Dispatch Suggestion / Warehouse Outlet (e.g. 'Cumilla', 'Wari', 'Sylhet' -> Outlet)
    4. Payment Method Title (e.g. 'Cash', 'UCB', 'City Bank' -> Outlet POS; 'Cash on delivery', 'Pay Online' -> Online checkout)
    """
    # 0. Check Customer Name, Phone Number, & Delivery Address:
    # Walk-in customers, orders with blank phone numbers, or orders with blank/missing
    # addresses are physical outlet sales (online website checkout orders require
    # both customer phone and delivery address).
    customer_name_candidates = [
        "Full Name (Billing)",
        "Customer Name",
        "Customer",
        "Full Name",
        "Billing Name",
        "name",
        "billing_name",
        "first_name",
    ]
    for c_col in customer_name_candidates:
        if c_col in row.index and pd.notna(row[c_col]):
            if is_walkin_customer(row[c_col]):
                return "Outlet"

    if has_blank_phone(row):
        return "Outlet"

    if has_blank_address(row):
        return "Outlet"

    # 1. Check explicit source / created_via column
    candidates = [source_col] if source_col else []
    candidates.extend(
        [
            "Created via",
            "created_via",
            "Order Source",
            "Source",
            "sales_channel",
            "Sales Channel",
            "order_source",
            "OrderSource",
            "fulfillment_source",
        ]
    )

    for col in candidates:
        if col and col in row.index and pd.notna(row[col]):
            val = str(row[col]).strip().lower()
            if not val or val in ("nan", "none", "null"):
                continue
            # Known online website checkout channels
            if val in (
                "checkout",
                "store-api",
                "checkout-draft",
                "online",
                "web",
                "website",
                "ecom",
                "e-commerce",
                "digital",
            ):
                return "Online"
            # Known outlet / POS / admin / API non-checkout channels
            if val in (
                "outlet",
                "store",
                "pos",
                "wepos",
                "physical",
                "retail",
                "offline",
                "admin",
                "manual",
                "rest-api",
                "phone-order",
            ):
                return "Outlet"
            if "checkout" in val or "online" in val or "web" in val:
                return "Online"
            if "pos" in val or "outlet" in val or "store" in val or "admin" in val:
                return "Outlet"
            # Explicit non-checkout created_via channel should not be counted as ecom
            if col in ("Created via", "created_via"):
                return "Outlet"

    # 2. Check Order ID / Order Number suffix conventions
    for col_key in ("Order ID", "Order Number", "order_id", "order_number"):
        if col_key in row.index and pd.notna(row[col_key]):
            o_val = str(row[col_key]).strip().lower()
            if o_val.endswith((" c", " w", " s", "-c", "-w", "-s", "_c", "_w", "_s")):
                return "Outlet"

    # 3. Check Dispatch Suggestion / Warehouse Outlet
    for col_key in ("Dispatch Suggestion", "Warehouse Outlet", "WarehouseOutlet"):
        if col_key in row.index and pd.notna(row[col_key]):
            dispatch = str(row[col_key]).strip().lower()
            if dispatch and dispatch not in (
                "nan",
                "",
                "none",
                "ecom-mirpur",
                "ecom mirpur",
            ):
                if any(
                    outlet in dispatch
                    for outlet in ("wari", "cumilla", "sylhet", "outlet")
                ):
                    return "Outlet"

    # 4. Check Payment Method Title (critical distinction for POS vs Online checkout)
    for col_key in (
        "Payment Method Title",
        "payment_method_title",
        "Payment Method",
        "payment_method",
    ):
        if col_key in row.index and pd.notna(row[col_key]):
            pm = str(row[col_key]).strip().lower()
            if not pm or pm in ("nan", "none", "null"):
                continue
            # Known outlet / POS payment methods
            if pm in OUTLET_PAYMENT_METHODS or any(
                term in pm for term in ("pos", "counter", "outlet", "store cash")
            ):
                return "Outlet"
            # Known online checkout payment methods
            if any(term in pm for term in ONLINE_PAYMENT_KEYWORDS):
                return "Online"

    return "Online"


_CUSTOMER_NAME_CANDIDATES = (
    "Full Name (Billing)",
    "Customer Name",
    "Customer",
    "Full Name",
    "Billing Name",
    "name",
    "billing_name",
    "first_name",
)

_PHONE_COL_CANDIDATES = (
    "Phone (Billing)",
    "Billing Phone",
    "Phone",
    "Customer Phone",
    "phone",
    "billing_phone",
    "Phone Number",
    "phone_number",
)

_ONLINE_EXACT_SOURCES = frozenset(
    {
        "checkout",
        "store-api",
        "checkout-draft",
        "online",
        "web",
        "website",
        "ecom",
        "e-commerce",
        "digital",
    }
)

_OUTLET_EXACT_SOURCES = frozenset(
    {
        "outlet",
        "store",
        "pos",
        "wepos",
        "physical",
        "retail",
        "offline",
        "admin",
        "manual",
        "rest-api",
        "phone-order",
    }
)

_EMPTY_SENTINELS = frozenset({"", "nan", "none", "null", "undefined"})


def classify_order_sources_vectorized(
    df: pd.DataFrame,
    source_col: Optional[str] = None,
) -> pd.Series:
    """Vectorized equivalent of ``classify_order_source`` across a DataFrame.

    Follows the exact same priority chain as ``classify_order_source`` (0: walk-in /
    blank phone / blank address, 1: explicit source / Created via, 2: Order ID suffix,
    3: Dispatch Suggestion / Warehouse Outlet, 4: Payment Method Title, default Online)
    without per-row Python ``df.apply(axis=1)`` overhead.
    """
    if df is None or df.empty:
        return pd.Series(dtype="object", index=df.index if df is not None else None)

    result = pd.Series(pd.NA, index=df.index, dtype="object")

    def _assign_unmatched(mask: pd.Series, label: str) -> None:
        unmatched = result.isna()
        if unmatched.any():
            hit = unmatched & mask
            if hit.any():
                result.loc[hit] = label

    def _clean_str_series(col: str) -> pd.Series:
        s = df[col]
        na_mask = s.isna()
        cleaned = s.astype(str).str.strip().str.lower()
        return cleaned.mask(na_mask, "")

    # 0a. Walk-in customer name check
    for c_col in _CUSTOMER_NAME_CANDIDATES:
        if c_col in df.columns:
            cleaned = _clean_str_series(c_col)
            valid = ~cleaned.isin(_EMPTY_SENTINELS)
            walkin = valid & cleaned.str.contains(
                WALKIN_CUSTOMER_PATTERN, regex=True, na=False
            )
            _assign_unmatched(walkin, "Outlet")

    # 0b. Blank phone check (only when at least one phone column is present)
    present_phones = [c for c in _PHONE_COL_CANDIDATES if c in df.columns]
    if present_phones:
        all_blank_phone = pd.Series(True, index=df.index)
        for col in present_phones:
            cleaned = _clean_str_series(col)
            all_blank_phone &= cleaned.isin(_EMPTY_SENTINELS)
        _assign_unmatched(all_blank_phone, "Outlet")

    # 0c. Blank address check (only when at least one address column is present)
    present_addrs = [c for c in CANDIDATE_ADDRESS_COLS if c in df.columns]
    if present_addrs:
        all_blank_addr = pd.Series(True, index=df.index)
        for col in present_addrs:
            cleaned = _clean_str_series(col)
            all_blank_addr &= cleaned.isin(BLANK_ADDRESS_STRINGS)
        _assign_unmatched(all_blank_addr, "Outlet")

    # 1. Explicit source / created_via columns
    src_candidates: list[str] = []
    if source_col and source_col in df.columns:
        src_candidates.append(source_col)
    for col in (
        "Created via",
        "created_via",
        "Order Source",
        "Source",
        "sales_channel",
        "Sales Channel",
        "order_source",
        "OrderSource",
        "fulfillment_source",
    ):
        if col in df.columns and col not in src_candidates:
            src_candidates.append(col)

    for col in src_candidates:
        if not result.isna().any():
            break
        cleaned = _clean_str_series(col)
        valid = ~cleaned.isin({"", "nan", "none", "null"})
        if not valid.any():
            continue
        is_online = valid & (
            cleaned.isin(_ONLINE_EXACT_SOURCES)
            | cleaned.str.contains("checkout|online|web", regex=True, na=False)
        )
        _assign_unmatched(is_online, "Online")

        is_outlet = valid & (
            cleaned.isin(_OUTLET_EXACT_SOURCES)
            | cleaned.str.contains("pos|outlet|store|admin", regex=True, na=False)
        )
        _assign_unmatched(is_outlet, "Outlet")

        if col in ("Created via", "created_via"):
            _assign_unmatched(valid, "Outlet")

    # 2. Order ID / Order Number suffix conventions
    suffix_pat = r"(?:[ \-_][cws])$"
    for col_key in ("Order ID", "Order Number", "order_id", "order_number"):
        if col_key in df.columns and result.isna().any():
            cleaned = _clean_str_series(col_key)
            _assign_unmatched(
                cleaned.str.contains(suffix_pat, regex=True, na=False), "Outlet"
            )

    # 3. Dispatch Suggestion / Warehouse Outlet
    for col_key in ("Dispatch Suggestion", "Warehouse Outlet", "WarehouseOutlet"):
        if col_key in df.columns and result.isna().any():
            cleaned = _clean_str_series(col_key)
            non_ecom = ~cleaned.isin({"", "nan", "none", "ecom-mirpur", "ecom mirpur"})
            outlet_disp = non_ecom & cleaned.str.contains(
                "wari|cumilla|sylhet|outlet", regex=True, na=False
            )
            _assign_unmatched(outlet_disp, "Outlet")

    # 4. Payment Method Title
    online_pm_pat = "|".join(re.escape(k) for k in ONLINE_PAYMENT_KEYWORDS)
    for col_key in (
        "Payment Method Title",
        "payment_method_title",
        "Payment Method",
        "payment_method",
    ):
        if col_key in df.columns and result.isna().any():
            cleaned = _clean_str_series(col_key)
            valid = ~cleaned.isin({"", "nan", "none", "null"})
            if not valid.any():
                continue
            is_outlet_pm = valid & (
                cleaned.isin(OUTLET_PAYMENT_METHODS)
                | cleaned.str.contains(
                    "pos|counter|outlet|store cash", regex=True, na=False
                )
            )
            _assign_unmatched(is_outlet_pm, "Outlet")
            is_online_pm = valid & cleaned.str.contains(
                online_pm_pat, regex=True, na=False
            )
            _assign_unmatched(is_online_pm, "Online")

    return result.fillna("Online")


def filter_online_orders(df: pd.DataFrame) -> pd.DataFrame:
    """Filter DataFrame to only include online website checkout orders (exclude physical outlet/POS orders)."""
    if df is None or df.empty:
        return df
    source_col = detect_source_column(df)
    sources = classify_order_sources_vectorized(df, source_col)
    return df[sources == "Online"].copy()


def filter_shipped_order_items(
    df: pd.DataFrame,
    start_date,
    end_date=None,
    source_filter: str = "Both",
) -> pd.DataFrame:
    """
    Filter DataFrame to shipped line items within a date range (inclusive),
    preserving product-level granularity (one row per item/SKU).
    Excludes 'completed' / 'wc-completed' statuses.
    """
    if df is None or df.empty:
        return pd.DataFrame()

    status_col = (
        "Order Status"
        if "Order Status" in df.columns
        else "Status"
        if "Status" in df.columns
        else None
    )
    if status_col is None:
        return pd.DataFrame()

    # Filter to shipped statuses only (excluding completed and exchange orders).
    # Exchange orders are replacements, not new shipments, and their
    # mod_dt_parsed may have been bumped to today by the exchange operation.
    status_lower = df[status_col].astype(str).str.lower().str.strip()
    shipped_mask = status_lower.isin([s.lower() for s in SHIPPED_STATUSES])
    from src.processing.orders.date_utils import safe_coerce_datetime_naive
    from src.processing.orders.status_filters import _detect_exchange_mask

    exchange_mask = _detect_exchange_mask(df)
    shipped_df = df[shipped_mask & ~exchange_mask].copy()

    if shipped_df.empty:
        return shipped_df

    # Resolve date column in BDT (Asia/Dhaka) via safe_coerce_datetime_naive
    mod_col = (
        "mod_dt_parsed"
        if "mod_dt_parsed" in shipped_df.columns
        else "Order Date Modified"
        if "Order Date Modified" in shipped_df.columns
        else None
    )
    date_col = (
        "dt_parsed"
        if "dt_parsed" in shipped_df.columns
        else "Order Date"
        if "Order Date" in shipped_df.columns
        else None
    )

    dt_mod = (
        safe_coerce_datetime_naive(shipped_df[mod_col])
        if mod_col
        else pd.Series(pd.NaT, index=shipped_df.index)
    )
    dt_create = (
        safe_coerce_datetime_naive(shipped_df[date_col])
        if date_col
        else pd.Series(pd.NaT, index=shipped_df.index)
    )

    dt_effective = dt_mod.fillna(dt_create)

    # Normalize start_date and end_date
    start_d = start_date.date() if hasattr(start_date, "date") else start_date
    if end_date is None:
        end_d = start_d
    else:
        end_d = end_date.date() if hasattr(end_date, "date") else end_date

    eff_dates = dt_effective.dt.date
    date_mask = (eff_dates >= start_d) & (eff_dates <= end_d)
    result = shipped_df[date_mask].copy()

    if result.empty:
        return result

    # Apply source filter if specified
    source_col = detect_source_column(result)
    if source_filter != "Both":
        result["_order_source"] = classify_order_sources_vectorized(result, source_col)
        result = result[result["_order_source"] == source_filter]

    return result
