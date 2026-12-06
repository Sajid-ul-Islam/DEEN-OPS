"""7-Day Dispatch History Timeline & Operational Reporting Engine.

Ports rolling dispatch history aggregation from DEEN Sales Analysis (liveOpsProcessor.ts).
Constructs an authoritative 7-day operational timeline with shipped/completed order counts,
exchange tags, and revenue performance for quick one-click historical audits.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any
import pandas as pd

from src.config.constants import bd_today
from src.processing.orders.date_utils import (
    get_previous_working_day,
    safe_coerce_datetime_naive,
)


@dataclass
class DayTimelineSummary:
    date_iso: str  # YYYY-MM-DD
    date_label: str  # e.g. "Monday, Nov 9"
    day_name: str  # e.g. "Monday"
    day_short: str  # e.g. "Mon"
    is_today: bool = False
    is_prev_day: bool = False
    order_count: int = 0
    regular_order_count: int = 0
    item_count: int = 0
    revenue: float = 0.0
    aov: float = 0.0
    exchange_count: int = 0
    orders: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class Timeline7dReport:
    days: list[DayTimelineSummary] = field(default_factory=list)
    avg_7d_revenue: float = 0.0
    avg_7d_orders: float = 0.0
    avg_7d_regular_orders: float = 0.0
    avg_7d_items: float = 0.0
    avg_7d_aov: float = 0.0
    total_7d_revenue: float = 0.0
    total_7d_orders: int = 0
    total_7d_regular_orders: int = 0


_SHIPPED_DATE_PRIORITY_COLS = (
    "mod_dt_parsed",
    "Order Date Modified",
    "date_modified",
    "date_modified_gmt",
    "Date Completed",
    "date_completed",
    "date_completed_gmt",
)


def _resolve_effective_shipped_date(df: pd.DataFrame) -> pd.Series:
    """Coalesce authoritative shipped timestamps in strict priority order.

    Precedence: mod_dt_parsed -> Order Date Modified / date_modified -> Date Completed.
    Never falls back to creation date so past orders only count on their shipped date.
    """
    if df.empty:
        return pd.Series(dtype="object")

    resolved = pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns]")
    for col in _SHIPPED_DATE_PRIORITY_COLS:
        if col in df.columns:
            candidate = safe_coerce_datetime_naive(df[col])
            resolved = resolved.fillna(candidate)
    return resolved.dt.date


def build_7day_dispatch_timeline(
    full_orders_df: pd.DataFrame,
    reference_date: date | None = None,
) -> Timeline7dReport:
    """Aggregate the rolling 7-day dispatch history from orders data.

    Only orders explicitly marked shipped on that day are counted (excludes completed).

    Args:
        full_orders_df: DataFrame of orders across recent dates.
        reference_date: Reference calendar date (defaults to bd_today()).

    Returns:
        Timeline7dReport containing daily summaries and rolling 7-day averages.
    """
    ref_d = reference_date or bd_today()
    if hasattr(ref_d, "date") and callable(ref_d.date):
        ref_d = ref_d.date()

    prev_work_d = get_previous_working_day(ref_d)

    # Generate recent 7 days (walk backwards 6 days from ref_d)
    date_range = [ref_d - timedelta(days=i) for i in range(6, -1, -1)]

    df = (
        full_orders_df.copy()
        if full_orders_df is not None and not full_orders_df.empty
        else pd.DataFrame()
    )

    # 1. Filter out physical outlet/POS orders (only online dispatches count)
    if not df.empty:
        try:
            from src.processing.completed_analytics import filter_online_orders

            df = filter_online_orders(df)
        except Exception:
            pass

    # 2. Strict Status Whitelist: only shipped orders count as dispatches (excludes completed)
    status_col = next(
        (c for c in ["Order Status", "status", "Status"] if c in df.columns),
        None,
    )
    if status_col and not df.empty:
        from src.config.constants import SHIPPED_STATUSES

        shipped_vals = {s.lower() for s in SHIPPED_STATUSES}
        status_s = df[status_col].astype(str).str.lower().str.strip()
        df = df[status_s.isin(shipped_vals)].copy()

    order_id_col = next(
        (c for c in ["Order ID", "order_id", "Order Number"] if c in df.columns), None
    )
    qty_col = next(
        (c for c in ["Quantity", "quantity", "Total Qty"] if c in df.columns), None
    )

    if not df.empty:
        df["_effective_date"] = _resolve_effective_shipped_date(df)
    else:
        df["_effective_date"] = pd.Series(dtype="object")

    daily_summaries: list[DayTimelineSummary] = []

    for d in date_range:
        d_iso = d.strftime("%Y-%m-%d")
        d_name = d.strftime("%A")
        d_short = d.strftime("%a")
        d_label = f"{d_name}, {d.strftime('%b %d')}"
        is_today = d == ref_d
        is_prev = d == prev_work_d

        day_subset = df[df["_effective_date"] == d] if not df.empty else pd.DataFrame()

        if day_subset.empty:
            daily_summaries.append(
                DayTimelineSummary(
                    date_iso=d_iso,
                    date_label=d_label,
                    day_name=d_name,
                    day_short=d_short,
                    is_today=is_today,
                    is_prev_day=is_prev,
                    order_count=0,
                    regular_order_count=0,
                    item_count=0,
                    revenue=0.0,
                    aov=0.0,
                    exchange_count=0,
                )
            )
            continue

        # Count unique orders
        unique_orders = (
            int(day_subset[order_id_col].nunique()) if order_id_col else len(day_subset)
        )

        # Count units sold
        items_cnt = (
            int(day_subset[qty_col].sum())
            if qty_col and pd.notna(day_subset[qty_col].sum())
            else len(day_subset)
        )

        from src.processing.revenue import (
            compute_revenue_breakdown,
            count_exchange_orders,
        )

        rev_info = compute_revenue_breakdown(day_subset)
        rev = float(rev_info["gross"])
        ex_count = count_exchange_orders(day_subset, order_id_col=order_id_col)
        reg_orders = max(0, unique_orders - ex_count)
        aov = (
            (rev / reg_orders)
            if reg_orders > 0
            else ((rev / unique_orders) if unique_orders > 0 else 0.0)
        )

        daily_summaries.append(
            DayTimelineSummary(
                date_iso=d_iso,
                date_label=d_label,
                day_name=d_name,
                day_short=d_short,
                is_today=is_today,
                is_prev_day=is_prev,
                order_count=unique_orders,
                regular_order_count=reg_orders,
                item_count=items_cnt,
                revenue=round(rev, 2),
                aov=round(aov, 2),
                exchange_count=ex_count,
            )
        )

    # Compute 7-day rolling statistics
    tot_rev = sum(s.revenue for s in daily_summaries)
    tot_ord = sum(s.order_count for s in daily_summaries)
    tot_reg_ord = sum(s.regular_order_count for s in daily_summaries)
    tot_items = sum(s.item_count for s in daily_summaries)
    active_days = max(1, len(daily_summaries))

    avg_rev = tot_rev / active_days
    avg_ord = tot_ord / active_days
    avg_reg_ord = tot_reg_ord / active_days
    avg_items = tot_items / active_days
    avg_aov = (
        (tot_rev / tot_reg_ord)
        if tot_reg_ord > 0
        else ((tot_rev / tot_ord) if tot_ord > 0 else 0.0)
    )

    return Timeline7dReport(
        days=daily_summaries,
        avg_7d_revenue=round(avg_rev, 2),
        avg_7d_orders=round(avg_ord, 1),
        avg_7d_regular_orders=round(avg_reg_ord, 1),
        avg_7d_items=round(avg_items, 1),
        avg_7d_aov=round(avg_aov, 2),
        total_7d_revenue=round(tot_rev, 2),
        total_7d_orders=tot_ord,
        total_7d_regular_orders=tot_reg_ord,
    )


def filter_orders_to_date(
    df: pd.DataFrame,
    target_date: date | str,
    *,
    shipped_only: bool = True,
    online_only: bool = True,
) -> pd.DataFrame:
    """Filter orders DataFrame to records marked shipped on target_date (BDT).

    Strictly honors authoritative shipped date (mod_dt_parsed / date_modified -> date_completed).

    Args:
        df: Input orders DataFrame.
        target_date: Target calendar date (date object or ISO YYYY-MM-DD string).
        shipped_only: Whether to restrict to SHIPPED_STATUSES (default True).
        online_only: Whether to exclude outlet/POS walk-in orders (default True).

    Returns:
        Filtered orders DataFrame matching the target date.
    """
    if df is None or df.empty:
        return pd.DataFrame()

    res = df.copy()

    # 1. Online only filter
    if online_only:
        try:
            from src.processing.completed_analytics import filter_online_orders

            res = filter_online_orders(res)
        except Exception:
            pass

    # 2. Strict status whitelist for shipped orders
    if shipped_only:
        from src.config.constants import SHIPPED_STATUSES

        status_col = next(
            (c for c in ["Order Status", "Status", "order_status"] if c in res.columns),
            None,
        )
        if status_col:
            status_lower = res[status_col].astype(str).str.lower().str.strip()
            res = res[status_lower.isin([s.lower() for s in SHIPPED_STATUSES])]

    # 3. Resolve authoritative shipment date
    eff_date = _resolve_effective_shipped_date(res)

    if isinstance(target_date, str):
        target_d = pd.to_datetime(target_date).date()
    elif hasattr(target_date, "date") and callable(target_date.date):
        target_d = target_date.date()
    else:
        target_d = target_date

    return res[eff_date == target_d].copy()
