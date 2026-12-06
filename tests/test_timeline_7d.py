"""Unit tests for the 7-day rolling dispatch timeline generator."""

from datetime import date, timedelta
import pandas as pd

from src.processing.orders.timeline_7d import build_7day_dispatch_timeline


def test_build_7day_dispatch_timeline():
    ref_d = date(2026, 11, 9)  # Monday
    # Create sample orders across past 4 days
    rows = []
    for i in range(4):
        d_str = (ref_d - timedelta(days=i)).strftime("%Y-%m-%d 14:00:00")
        rows.append(
            {
                "Order ID": 1000 + i,
                "Order Status": "shipped",
                "Order Date Modified": d_str,
                "Quantity": 2,
                "Line Total": 2500.0,
            }
        )
    # Add an exchange order on today
    rows.append(
        {
            "Order ID": "D-9999",
            "Order Status": "shipped",
            "Order Date Modified": ref_d.strftime("%Y-%m-%d 15:00:00"),
            "Quantity": 1,
            "Line Total": 0.0,
        }
    )

    df = pd.DataFrame(rows)
    report = build_7day_dispatch_timeline(df, reference_date=ref_d)

    assert len(report.days) == 7
    # First day should be today
    today_summary = next(d for d in report.days if d.is_today)
    assert today_summary.is_today is True
    assert today_summary.order_count == 2  # Order 1000 and D-9999
    assert today_summary.exchange_count == 1
    assert today_summary.revenue == 2500.0
    assert today_summary.date_iso == "2026-11-09"
    assert "Nov 09" in today_summary.date_label

    assert report.total_7d_revenue == 10000.0
    assert report.total_7d_orders == 5


def test_timeline_excludes_completed_and_honors_shipped_date():
    ref_d = date(2026, 11, 9)
    # Order marked shipped 3 days ago (recorded in mod_dt_parsed), plus a completed order today
    shipped_past = (ref_d - timedelta(days=3)).strftime("%Y-%m-%d 11:00:00")
    mod_today = ref_d.strftime("%Y-%m-%d 16:00:00")

    df = pd.DataFrame(
        [
            {
                "Order ID": "17839",
                "Order Status": "shipped",
                "mod_dt_parsed": shipped_past,
                "Order Date Modified": mod_today,
                "Quantity": 1,
                "Line Total": 3500.0,
            },
            {
                "Order ID": "17840",
                "Order Status": "completed",
                "date_completed": mod_today,
                "Order Date Modified": mod_today,
                "Quantity": 2,
                "Line Total": 5000.0,
            },
        ]
    )
    report = build_7day_dispatch_timeline(df, reference_date=ref_d)

    # Completed order must be excluded; shipped order counts on its shipped date (Nov 06)
    today_summary = next(d for d in report.days if d.is_today)
    assert today_summary.order_count == 0
    assert today_summary.revenue == 0.0

    past_summary = next(d for d in report.days if d.date_iso == "2026-11-06")
    assert past_summary.order_count == 1
    assert past_summary.revenue == 3500.0


def test_timeline_status_filtering_excludes_open_and_completed_orders():
    ref_d = date(2026, 11, 9)
    df = pd.DataFrame(
        [
            {
                "Order ID": "1001",
                "Order Status": "processing",  # Should be excluded
                "Order Date Modified": ref_d.strftime("%Y-%m-%d 12:00:00"),
                "Quantity": 1,
                "Line Total": 1500.0,
            },
            {
                "Order ID": "1002",
                "Order Status": "cancelled",  # Should be excluded
                "Order Date Modified": ref_d.strftime("%Y-%m-%d 13:00:00"),
                "Quantity": 1,
                "Line Total": 2000.0,
            },
            {
                "Order ID": "1003",
                "Order Status": "completed",  # Must be excluded under new rule
                "Order Date Modified": ref_d.strftime("%Y-%m-%d 13:30:00"),
                "Quantity": 1,
                "Line Total": 3000.0,
            },
            {
                "Order ID": "1004",
                "Order Status": "wc-completed",  # Must be excluded under new rule
                "Order Date Modified": ref_d.strftime("%Y-%m-%d 13:45:00"),
                "Quantity": 1,
                "Line Total": 1800.0,
            },
            {
                "Order ID": "1005",
                "Order Status": "shipped",  # Should be included
                "Order Date Modified": ref_d.strftime("%Y-%m-%d 14:00:00"),
                "Quantity": 1,
                "Line Total": 2500.0,
            },
        ]
    )
    report = build_7day_dispatch_timeline(df, reference_date=ref_d)
    today_summary = next(d for d in report.days if d.is_today)

    assert today_summary.order_count == 1
    assert today_summary.revenue == 2500.0


def test_filter_orders_to_date():
    from src.processing.orders.timeline_7d import filter_orders_to_date

    df = pd.DataFrame(
        [
            {
                "Order ID": "101",
                "Order Status": "shipped",
                "Order Date Modified": "2026-11-08 14:00:00",
                "Quantity": 2,
                "Line Total": 2000.0,
            },
            {
                "Order ID": "102",
                "Order Status": "wc-shipped",
                "Order Date Modified": "2026-11-09 10:00:00",
                "Quantity": 1,
                "Line Total": 1500.0,
            },
            {
                "Order ID": "103",
                "Order Status": "completed",
                "Order Date Modified": "2026-11-09 11:00:00",
                "Quantity": 1,
                "Line Total": 2200.0,
            },
            {
                "Order ID": "104",
                "Order Status": "cancelled",
                "Order Date Modified": "2026-11-08 14:00:00",
                "Quantity": 1,
                "Line Total": 1000.0,
            },
        ]
    )

    nov8 = filter_orders_to_date(df, "2026-11-08")
    assert len(nov8) == 1
    assert nov8.iloc[0]["Order ID"] == "101"

    nov9 = filter_orders_to_date(df, date(2026, 11, 9))
    assert len(nov9) == 1
    assert nov9.iloc[0]["Order ID"] == "102"


def test_timeline_coalesces_partial_nat_mod_dt_parsed():
    """Rows with NaT in mod_dt_parsed must coalesce to Order Date Modified before Date Completed."""
    from src.processing.orders.timeline_7d import filter_orders_to_date

    ref_d = date(2026, 11, 9)
    df = pd.DataFrame(
        [
            {
                "Order ID": "201",
                "Order Status": "shipped",
                "mod_dt_parsed": "2026-11-09 10:00:00",
                "Order Date Modified": "2026-11-08 10:00:00",
                "Date Completed": "2026-11-07 10:00:00",
                "Quantity": 1,
                "Line Total": 1000.0,
            },
            {
                "Order ID": "202",
                "Order Status": "shipped",
                "mod_dt_parsed": pd.NaT,
                "Order Date Modified": "2026-11-09 12:00:00",
                "Date Completed": "2026-11-07 12:00:00",
                "Quantity": 1,
                "Line Total": 1500.0,
            },
            {
                "Order ID": "203",
                "Order Status": "shipped",
                "mod_dt_parsed": pd.NaT,
                "Order Date Modified": pd.NaT,
                "Date Completed": "2026-11-09 14:00:00",
                "Quantity": 1,
                "Line Total": 2000.0,
            },
        ]
    )

    report = build_7day_dispatch_timeline(df, reference_date=ref_d)
    today_summary = next(d for d in report.days if d.is_today)
    assert today_summary.order_count == 3
    assert today_summary.revenue == 4500.0

    filtered = filter_orders_to_date(df, ref_d)
    assert set(filtered["Order ID"]) == {"201", "202", "203"}
