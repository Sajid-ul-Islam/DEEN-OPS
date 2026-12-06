"""Unit tests for everyday product-wise shipped/completed order list export."""

import pandas as pd
from datetime import date
import pytest

from src.processing.completed_analytics import filter_shipped_order_items
from src.services.exports.excel_exporter import export_to_styled_excel


@pytest.fixture
def sample_orders_df():
    return pd.DataFrame(
        [
            # Order 1: Shipped today (2 distinct products)
            {
                "Order ID": 1001,
                "Order Status": "shipped",
                "Item Name": "Premium Panjabi Black",
                "SKU": "PAN-BLK-M",
                "Quantity": 2,
                "Item Cost": 1500.0,
                "mod_dt_parsed": "2026-09-12 11:30:00",
                "dt_parsed": "2026-09-12 09:00:00",
                "Full Name (Billing)": "Customer One",
                "Phone (Billing)": "01711111111",
                "Shipping City": "Dhaka",
                "Order Source": "Online",
            },
            {
                "Order ID": 1001,
                "Order Status": "shipped",
                "Item Name": "Cotton Pajama White",
                "SKU": "PAJ-WHT-L",
                "Quantity": 1,
                "Item Cost": 600.0,
                "mod_dt_parsed": "2026-09-12 11:30:00",
                "dt_parsed": "2026-09-12 09:00:00",
                "Full Name (Billing)": "Customer One",
                "Phone (Billing)": "01711111111",
                "Shipping City": "Dhaka",
                "Order Source": "Online",
            },
            # Order 2: Shipped yesterday (1 product)
            {
                "Order ID": 1002,
                "Order Status": "wc-shipped",
                "Item Name": "Silk Attar 12ml",
                "SKU": "ATR-SLK-12",
                "Quantity": 3,
                "Item Cost": 450.0,
                "mod_dt_parsed": "2026-09-11 16:20:00",
                "dt_parsed": "2026-09-11 10:00:00",
                "Full Name (Billing)": "Customer Two",
                "Phone (Billing)": "01822222222",
                "Shipping City": "Chittagong",
                "Order Source": "Outlet",
            },
            # Order 3: Processing (should be excluded from shipped export)
            {
                "Order ID": 1003,
                "Order Status": "processing",
                "Item Name": "Prayer Cap Navy",
                "SKU": "CAP-NVY-S",
                "Quantity": 1,
                "Item Cost": 250.0,
                "mod_dt_parsed": "2026-09-12 12:00:00",
                "dt_parsed": "2026-09-12 08:30:00",
                "Full Name (Billing)": "Customer Three",
                "Phone (Billing)": "01933333333",
                "Shipping City": "Sylhet",
                "Order Source": "Online",
            },
            # Order 4: Cancelled (should be excluded)
            {
                "Order ID": 1004,
                "Order Status": "cancelled",
                "Item Name": "Kufi White",
                "SKU": "KUF-WHT-M",
                "Quantity": 1,
                "Item Cost": 200.0,
                "mod_dt_parsed": "2026-09-12 10:00:00",
                "dt_parsed": "2026-09-12 07:00:00",
                "Full Name (Billing)": "Customer Four",
                "Phone (Billing)": "01644444444",
                "Shipping City": "Khulna",
                "Order Source": "Online",
            },
            # Order 5: Completed today (must be excluded from shipped export)
            {
                "Order ID": 1005,
                "Order Status": "completed",
                "Item Name": "Excluded Completed Cap",
                "SKU": "CAP-EXC-L",
                "Quantity": 2,
                "Item Cost": 350.0,
                "mod_dt_parsed": "2026-09-12 13:00:00",
                "dt_parsed": "2026-09-12 09:30:00",
                "Full Name (Billing)": "Customer Five",
                "Phone (Billing)": "01755555555",
                "Shipping City": "Dhaka",
                "Order Source": "Online",
            },
        ]
    )


def test_filter_shipped_order_items_product_wise(sample_orders_df):
    """Verify that multiple line items for the same order are all preserved (product-wise)."""
    target_d = date(2026, 9, 12)
    filtered = filter_shipped_order_items(
        sample_orders_df, start_date=target_d, end_date=target_d
    )

    # Order 1001 has 2 items on 2026-09-12; Order 1003 is processing (excluded); Order 1004 is cancelled (excluded)
    assert len(filtered) == 2
    assert set(filtered["SKU"]) == {"PAN-BLK-M", "PAJ-WHT-L"}
    assert filtered["Order ID"].nunique() == 1
    assert filtered["Quantity"].sum() == 3


def test_filter_shipped_order_items_date_filtering(sample_orders_df):
    """Verify single date and date range selection."""
    # Yesterday only
    y_filtered = filter_shipped_order_items(
        sample_orders_df, start_date=date(2026, 9, 11), end_date=date(2026, 9, 11)
    )
    assert len(y_filtered) == 1
    assert y_filtered.iloc[0]["Order ID"] == 1002
    assert y_filtered.iloc[0]["SKU"] == "ATR-SLK-12"

    # 2-day date range (Sept 11 to Sept 12)
    range_filtered = filter_shipped_order_items(
        sample_orders_df, start_date=date(2026, 9, 11), end_date=date(2026, 9, 12)
    )
    assert len(range_filtered) == 3
    assert set(range_filtered["Order ID"]) == {1001, 1002}


def test_filter_shipped_order_items_source_filter(sample_orders_df):
    """Verify filtering by Online vs Outlet order source."""
    online_items = filter_shipped_order_items(
        sample_orders_df,
        start_date=date(2026, 9, 11),
        end_date=date(2026, 9, 12),
        source_filter="Online",
    )
    assert len(online_items) == 2
    assert all(online_items["Order ID"] == 1001)

    outlet_items = filter_shipped_order_items(
        sample_orders_df,
        start_date=date(2026, 9, 11),
        end_date=date(2026, 9, 12),
        source_filter="Outlet",
    )
    assert len(outlet_items) == 1
    assert outlet_items.iloc[0]["Order ID"] == 1002


def test_export_to_styled_excel_with_shipped_items(sample_orders_df):
    """Verify styled Excel export produces valid bytes with grouping by Order ID."""
    target_d = date(2026, 9, 12)
    filtered = filter_shipped_order_items(
        sample_orders_df, start_date=target_d, end_date=target_d
    )
    excel_bytes = export_to_styled_excel(
        {"Shipped Items": filtered}, group_by_col="Order ID"
    )
    assert isinstance(excel_bytes, bytes)
    assert len(excel_bytes) > 1000


def test_classify_order_source_checkout_vs_pos():
    """Verify that Online filter strictly isolates website checkout orders and excludes POS/outlet counter orders."""
    from src.processing.completed_analytics import classify_order_source

    # Website checkout orders
    online_row1 = pd.Series(
        {"Payment Method Title": "Cash on delivery", "Order ID": "15001"}
    )
    online_row2 = pd.Series(
        {
            "Payment Method Title": "Pay Online(Credit/Debit Card/MobileBanking/NetBanking/bKash)",
            "Order ID": "15002",
        }
    )
    online_row3 = pd.Series(
        {
            "Created via": "checkout",
            "Payment Method Title": "bKash",
            "Order ID": "15003",
        }
    )
    online_row4 = pd.Series({"Payment Method Title": "Ecom", "Order ID": "15004"})

    assert classify_order_source(online_row1) == "Online"
    assert classify_order_source(online_row2) == "Online"
    assert classify_order_source(online_row3) == "Online"
    assert classify_order_source(online_row4) == "Online"

    # Outlet / POS orders
    pos_row1 = pd.Series({"Payment Method Title": "Cash", "Order ID": "14248"})
    pos_row2 = pd.Series({"Payment Method Title": "UCB", "Order ID": "14241"})
    pos_row3 = pd.Series({"Payment Method Title": "City Bank", "Order ID": "14058"})
    pos_row4 = pd.Series(
        {"Payment Method Title": "Split: bKash + Cash", "Order ID": "14022"}
    )
    pos_row5 = pd.Series(
        {"Order ID": "15005 c", "Payment Method Title": "Cash on delivery"}
    )  # Cumilla outlet order ID
    pos_row6 = pd.Series({"Created via": "pos", "Order ID": "15006"})

    assert classify_order_source(pos_row1) == "Outlet"
    assert classify_order_source(pos_row2) == "Outlet"
    assert classify_order_source(pos_row3) == "Outlet"
    assert classify_order_source(pos_row4) == "Outlet"
    assert classify_order_source(pos_row5) == "Outlet"
    assert classify_order_source(pos_row6) == "Outlet"

    # Walk-in Customer orders are ALWAYS Outlet even if payment method is Ecom or COD
    walkin_row1 = pd.Series(
        {"Full Name (Billing)": "Walk-in Customer", "Payment Method Title": "Ecom"}
    )
    walkin_row2 = pd.Series(
        {
            "Customer Name": "Walk In Customer",
            "Payment Method Title": "Cash on delivery",
        }
    )
    walkin_row3 = pd.Series({"Customer": "walk-in", "Created via": "checkout"})
    walkin_row4 = pd.Series({"Full Name": "Walkin", "Payment Method Title": "bKash"})
    walkin_row5 = pd.Series({"name": "walkin customer"})

    assert classify_order_source(walkin_row1) == "Outlet"
    assert classify_order_source(walkin_row2) == "Outlet"
    assert classify_order_source(walkin_row3) == "Outlet"
    assert classify_order_source(walkin_row4) == "Outlet"
    assert classify_order_source(walkin_row5) == "Outlet"

    # Orders with present but blank phone number are Outlet orders (counter sales)
    blank_phone_row1 = pd.Series(
        {
            "Phone (Billing)": "",
            "Full Name (Billing)": "Some Name",
            "Payment Method Title": "Ecom",
        }
    )
    blank_phone_row2 = pd.Series(
        {
            "Phone": "   ",
            "Full Name (Billing)": "Another Name",
            "Payment Method Title": "bKash",
        }
    )
    blank_phone_row3 = pd.Series(
        {
            "Customer Phone": None,
            "Payment Method Title": "Cash on delivery",
        }
    )
    assert classify_order_source(blank_phone_row1) == "Outlet"
    assert classify_order_source(blank_phone_row2) == "Outlet"
    assert classify_order_source(blank_phone_row3) == "Outlet"

    # Non-checkout Created via (admin, rest-api, wepos, manual) are Outlet
    admin_row = pd.Series({"Created via": "admin", "Phone (Billing)": "01711111111"})
    api_row = pd.Series({"Created via": "rest-api", "Phone (Billing)": "01711111111"})
    wepos_row = pd.Series({"Created via": "wepos", "Phone (Billing)": "01711111111"})
    assert classify_order_source(admin_row) == "Outlet"
    assert classify_order_source(api_row) == "Outlet"
    assert classify_order_source(wepos_row) == "Outlet"


def test_order_placed_any_date_shipped_target_date_exported():
    """Verify that an order placed on any past date is exported if it was shipped/completed on the target date."""
    backlog_order = pd.DataFrame(
        [
            {
                "Order ID": 8888,
                "Order Status": "shipped",
                "Item Name": "Classic Panjabi",
                "SKU": "PAN-CLS-L",
                "Quantity": 1,
                "Item Cost": 1800.0,
                # Placed 10 days ago:
                "dt_parsed": "2026-09-02 14:00:00",
                # Shipped today:
                "mod_dt_parsed": "2026-09-12 11:30:00",
                "Payment Method Title": "Cash on delivery",
            }
        ]
    )

    # 1. When querying for Today (2026-09-12), it MUST be included because it was shipped today
    today_export = filter_shipped_order_items(
        backlog_order, start_date=date(2026, 9, 12), end_date=date(2026, 9, 12)
    )
    assert len(today_export) == 1
    assert today_export.iloc[0]["Order ID"] == 8888
    assert today_export.iloc[0]["SKU"] == "PAN-CLS-L"

    # 2. When querying for the day it was placed (2026-09-02), it must NOT be included as shipped on that day
    placed_day_export = filter_shipped_order_items(
        backlog_order, start_date=date(2026, 9, 2), end_date=date(2026, 9, 2)
    )
    assert len(placed_day_export) == 0


def test_kpi_card_matches_product_wise_export():
    """Verify that KPI card metrics (Orders, Units, Revenue) match the product-wise export 100%."""
    from src.processing.data_processing import (
        filter_live_dashboard_view,
        prepare_granular_data,
    )

    # Dataset with orders of varying statuses and line items
    test_df = pd.DataFrame(
        [
            # Shipped Today: Order 1, Item A
            {
                "Order ID": 101,
                "Order Status": "shipped",
                "Product Name": "Panjabi Red",
                "SKU": "PAN-RED",
                "Quantity": 2,
                "Item Cost": 1200.0,
                "dt_parsed": "2026-09-12 10:00:00",
                "mod_dt_parsed": "2026-09-12 14:00:00",
            },
            # Shipped Today: Order 1, Item B (same order, multi-item)
            {
                "Order ID": 101,
                "Order Status": "shipped",
                "Product Name": "Attar Oudh",
                "SKU": "ATR-ODH",
                "Quantity": 1,
                "Item Cost": 800.0,
                "dt_parsed": "2026-09-12 10:00:00",
                "mod_dt_parsed": "2026-09-12 14:00:00",
            },
            # Shipped Today: Order 2 (single item)
            {
                "Order ID": 102,
                "Order Status": "wc-shipped",
                "Product Name": "Pajama Black",
                "SKU": "PAJ-BLK",
                "Quantity": 3,
                "Item Cost": 500.0,
                "dt_parsed": "2026-09-11 18:00:00",
                "mod_dt_parsed": "2026-09-12 15:00:00",
            },
            # Completed Today: Order 4 (excluded from both KPI and export)
            {
                "Order ID": 104,
                "Order Status": "completed",
                "Product Name": "Excluded Completed Item",
                "SKU": "EXC-CMP",
                "Quantity": 2,
                "Item Cost": 900.0,
                "dt_parsed": "2026-09-12 11:00:00",
                "mod_dt_parsed": "2026-09-12 15:30:00",
            },
            # Processing: Order 3 (NOT shipped, should be excluded from both)
            {
                "Order ID": 103,
                "Order Status": "processing",
                "Product Name": "Cap White",
                "SKU": "CAP-WHT",
                "Quantity": 1,
                "Item Cost": 300.0,
                "dt_parsed": "2026-09-12 12:00:00",
                "mod_dt_parsed": "2026-09-12 12:00:00",
            },
        ]
    )

    target_d = date(2026, 9, 12)

    # 1. KPI View path
    df_kpi_view = filter_live_dashboard_view(
        test_df, "Today Shipped", reference_date=target_d
    )
    mapping = {
        "name": "Product Name",
        "cost": "Item Cost",
        "qty": "Quantity",
        "date": "dt_parsed",
        "order_id": "Order ID",
        "sku": "SKU",
    }
    std_kpi, _ = prepare_granular_data(df_kpi_view, mapping)
    kpi_orders = std_kpi["Order ID"].nunique()
    kpi_units = std_kpi["Quantity"].sum()
    kpi_revenue = std_kpi["Total Amount"].sum()

    # 2. Product-wise Export path
    df_export = filter_shipped_order_items(
        test_df, start_date=target_d, end_date=target_d
    )
    exp_orders = df_export["Order ID"].nunique()
    exp_units = df_export["Quantity"].sum()
    exp_revenue = (df_export["Quantity"] * df_export["Item Cost"]).sum()

    # 3. Assert exact synchronization
    assert kpi_orders == exp_orders == 2
    assert kpi_units == exp_units == 6
    assert kpi_revenue == exp_revenue == 4700.0


def test_saturday_kpi_card_matches_product_wise_export_with_friday():
    """Verify that on Saturday, the KPI card and product-wise export with Friday off-day include 100% matched orders."""
    from datetime import timedelta
    from src.processing.data_processing import (
        filter_live_dashboard_view,
        prepare_granular_data,
    )

    saturday = date(2026, 9, 19)
    assert saturday.weekday() == 5
    friday = saturday - timedelta(days=1)

    # Dataset with 1 order shipped Friday and 1 order shipped Saturday
    df = pd.DataFrame(
        [
            # Friday shipment (off-day)
            {
                "Order ID": 14946,
                "Order Status": "shipped",
                "Product Name": "Shirt Blue",
                "SKU": "SHT-BLU",
                "Quantity": 1,
                "Item Cost": 1200.0,
                "dt_parsed": "2026-09-16 22:00:00",
                "mod_dt_parsed": "2026-09-18 11:30:00",
            },
            # Friday completed (must be excluded from both KPI and export)
            {
                "Order ID": 14947,
                "Order Status": "completed",
                "Product Name": "Excluded Friday Item",
                "SKU": "EXC-FRI",
                "Quantity": 1,
                "Item Cost": 1000.0,
                "dt_parsed": "2026-09-18 10:00:00",
                "mod_dt_parsed": "2026-09-18 12:00:00",
            },
            # Saturday shipment
            {
                "Order ID": 15100,
                "Order Status": "shipped",
                "Product Name": "Pants Khaki",
                "SKU": "PNT-KHK",
                "Quantity": 2,
                "Item Cost": 1500.0,
                "dt_parsed": "2026-09-19 10:00:00",
                "mod_dt_parsed": "2026-09-19 12:00:00",
            },
        ]
    )

    # 1. KPI View path on Saturday includes Friday + Saturday
    df_kpi_view = filter_live_dashboard_view(
        df, "Today Shipped", reference_date=saturday
    )
    mapping = {
        "name": "Product Name",
        "cost": "Item Cost",
        "qty": "Quantity",
        "date": "dt_parsed",
        "order_id": "Order ID",
        "sku": "SKU",
    }
    std_kpi, _ = prepare_granular_data(df_kpi_view, mapping)
    kpi_orders = std_kpi["Order ID"].nunique()

    # 2. Product-wise Export path for Saturday 'Today' preset (start_date=friday, end_date=saturday)
    df_export = filter_shipped_order_items(df, start_date=friday, end_date=saturday)
    exp_orders = df_export["Order ID"].nunique()

    # 3. Assert exact synchronization (both should be 2 orders)
    assert kpi_orders == exp_orders == 2


def test_filter_online_orders_isolates_checkout():
    """Verify filter_online_orders excludes physical outlet/POS orders and keeps checkout orders."""
    from src.processing.completed_analytics import filter_online_orders

    df = pd.DataFrame(
        [
            # Online COD
            {
                "Order ID": 201,
                "Payment Method Title": "Cash on delivery",
                "Created via": "checkout",
                "Phone (Billing)": "01711111111",
            },
            # Online Pay Online
            {
                "Order ID": 202,
                "Payment Method Title": "Pay Online(bKash)",
                "Created via": "checkout",
                "Phone (Billing)": "01722222222",
            },
            # Outlet Cash counter
            {"Order ID": 203, "Payment Method Title": "Cash", "Created via": ""},
            # Outlet Card terminal
            {"Order ID": 204, "Payment Method Title": "UCB", "Created via": ""},
            # Outlet suffix
            {
                "Order ID": "205 c",
                "Payment Method Title": "Cash on delivery",
                "Created via": "",
            },
            # Walk-in Customer (must be filtered out even if payment method is Ecom)
            {
                "Order ID": 206,
                "Payment Method Title": "Ecom",
                "Full Name (Billing)": "Walk-in Customer",
                "Phone (Billing)": "",
            },
            # Blank phone number order (must be filtered out)
            {
                "Order ID": 207,
                "Payment Method Title": "Cash on delivery",
                "Full Name (Billing)": "Anonymous",
                "Phone (Billing)": "",
            },
        ]
    )

    online_df = filter_online_orders(df)
    assert set(online_df["Order ID"]) == {201, 202}


def test_walkin_and_blank_phone_excluded_from_customer_mix():
    """Verify that walk-in customers and orders with blank phone numbers are excluded from customer mix."""
    from src.utils.customer_registry import compute_new_vs_returning_counts

    orders_df = pd.DataFrame(
        [
            # Real online customer 1
            {
                "Order ID": 301,
                "Date": "2026-09-14 10:00:00",
                "Full Name (Billing)": "John Doe",
                "Phone (Billing)": "01711111111",
                "Billing Email": "john@example.com",
            },
            # Real online customer 2
            {
                "Order ID": 302,
                "Date": "2026-09-14 11:00:00",
                "Full Name (Billing)": "Jane Smith",
                "Phone (Billing)": "01822222222",
                "Billing Email": "jane@example.com",
            },
            # Walk-in Customer (should be excluded from customer mix)
            {
                "Order ID": 303,
                "Date": "2026-09-14 12:00:00",
                "Full Name (Billing)": "Walk-in Customer",
                "Phone (Billing)": "",
                "Billing Email": "",
            },
            # Another Walk-in variation
            {
                "Order ID": 304,
                "Date": "2026-09-14 12:30:00",
                "Full Name (Billing)": "Walk In Customer",
                "Phone (Billing)": "01933333333",
                "Billing Email": "",
            },
            # Blank phone order
            {
                "Order ID": 305,
                "Date": "2026-09-14 13:00:00",
                "Full Name (Billing)": "No Phone User",
                "Phone (Billing)": "",
                "Billing Email": "",
            },
        ]
    )

    new_cnt, ret_cnt = compute_new_vs_returning_counts(orders_df, orders_df)
    # Only the 2 real customers should be counted
    assert new_cnt + ret_cnt == 2


def test_live_dashboard_manual_override():
    """Verify that manual upload override feeds both _get_dashboard_source and _get_live_combined_source."""
    import streamlit as st
    from src.pages.live_dashboard import _get_dashboard_source
    from src.components.dashboard.live_components import _get_live_combined_source

    mock_manual = pd.DataFrame(
        [
            {
                "Order ID": 901,
                "Payment Method Title": "Cash on delivery",
                "Order Status": "shipped",
            },
            {
                "Order ID": 902,
                "Payment Method Title": "Cash",
                "Order Status": "shipped",
            },  # Outlet
        ]
    )

    st.session_state["live_manual_override_df"] = mock_manual
    try:
        # With online_only=True (default), outlet order 902 is filtered out
        dash_online = _get_dashboard_source(online_only=True)
        assert list(dash_online["Order ID"]) == [901]

        combined_online = _get_live_combined_source(online_only=True)
        assert list(combined_online["Order ID"]) == [901]

        # With online_only=False, both orders are retained
        dash_all = _get_dashboard_source(online_only=False)
        assert set(dash_all["Order ID"]) == {901, 902}
    finally:
        st.session_state.pop("live_manual_override_df", None)


def test_saturday_counts_friday_and_compares_with_thursday():
    """Verify operational rule:
    1. get_previous_working_day on Saturday returns Thursday (skips Friday).
    2. On Saturday, Today Shipped counts both Friday and Saturday.
    3. On Saturday, Last Day Shipped counts Thursday.
    """
    from datetime import date
    from src.processing.data_processing import (
        get_previous_working_day,
        filter_live_dashboard_view,
        compute_live_filter_counts,
    )

    saturday = date(2026, 9, 12)  # Saturday
    assert saturday.weekday() == 5

    # 1. get_previous_working_day returns Thursday 2026-09-10
    prev_day = get_previous_working_day(saturday)
    assert prev_day == date(2026, 9, 10)
    assert prev_day.weekday() == 3  # Thursday

    # Test dataset across Thursday, Friday, and Saturday
    df = pd.DataFrame(
        [
            # Thursday shipment (1 order)
            {
                "Order ID": 10,
                "Order Status": "shipped",
                "dt_parsed": "2026-09-10 10:00:00",
                "mod_dt_parsed": "2026-09-10 12:00:00",
            },
            # Friday shipment (1 order - off day dispatch)
            {
                "Order ID": 11,
                "Order Status": "shipped",
                "dt_parsed": "2026-09-11 11:00:00",
                "mod_dt_parsed": "2026-09-11 15:00:00",
            },
            # Saturday shipment (2 orders)
            {
                "Order ID": 12,
                "Order Status": "shipped",
                "dt_parsed": "2026-09-12 09:00:00",
                "mod_dt_parsed": "2026-09-12 11:00:00",
            },
            {
                "Order ID": 13,
                "Order Status": "wc-shipped",
                "dt_parsed": "2026-09-12 10:00:00",
                "mod_dt_parsed": "2026-09-12 14:00:00",
            },
            # Saturday completed (excluded from shipped views)
            {
                "Order ID": 14,
                "Order Status": "completed",
                "dt_parsed": "2026-09-12 10:30:00",
                "mod_dt_parsed": "2026-09-12 14:30:00",
            },
        ]
    )

    # 2. On Saturday, Today Shipped includes Friday (Order 11) + Saturday (Orders 12, 13) = 3 orders
    today_shipped = filter_live_dashboard_view(
        df, "Today Shipped", reference_date=saturday
    )
    assert set(today_shipped["Order ID"]) == {11, 12, 13}

    # 3. On Saturday, Last Day Shipped includes Thursday (Order 10)
    last_day_shipped = filter_live_dashboard_view(
        df, "Last Day Shipped", reference_date=saturday
    )
    assert set(last_day_shipped["Order ID"]) == {10}

    # 4. Count badges match
    counts = compute_live_filter_counts(df, reference_date=saturday)
    assert counts["Today Shipped"] == 3
    assert counts["Last Day Shipped"] == 1


def test_has_blank_address_detection():
    """Verify has_blank_address handles missing, empty, and valid addresses accurately."""
    from src.processing.completed_analytics import has_blank_address

    # 1. Blank variations
    assert has_blank_address({"Shipping Address 1": ""}) is True
    assert has_blank_address({"Shipping Address 1": "   "}) is True
    assert has_blank_address({"Shipping Address 1": None}) is True
    assert has_blank_address({"Shipping Address 1": float("nan")}) is True
    assert has_blank_address({"Shipping Address 1": "nan"}) is True
    assert has_blank_address({"Shipping Address 1": "none"}) is True
    assert has_blank_address({"Shipping Address 1": "Address Not Provided"}) is True
    assert has_blank_address({"Address": "missing"}) is True
    assert has_blank_address({"RecipientAddress(*)": "unknown"}) is True
    assert has_blank_address({"Billing Address 1": "n/a"}) is True

    # 2. Multiple columns where all are blank
    assert (
        has_blank_address(
            {"Shipping Address 1": "", "Billing Address 1": "Address Missing"}
        )
        is True
    )

    # 3. Valid address present
    assert (
        has_blank_address({"Shipping Address 1": "House 10, Road 4, Mirpur, Dhaka"})
        is False
    )
    assert (
        has_blank_address(
            {"Shipping Address 1": "", "Billing Address 1": "Dhanmondi 27, Dhaka"}
        )
        is False
    )
    assert (
        has_blank_address({"Address 1&2 (Shipping)": "GEC Circle, Chittagong"}) is False
    )
    assert (
        has_blank_address({"RecipientAddress(*)": "House 1, Block A, Uttara"}) is False
    )

    # 4. No address columns present in dict/row (fixture compatibility)
    assert has_blank_address({"Order ID": 101, "Phone": "01711111111"}) is False


def test_orders_without_address_classified_as_outlet():
    """Verify that orders without customer address are classified as Outlet even if payment/channel looks online."""
    from src.processing.completed_analytics import (
        classify_order_source,
        filter_online_orders,
    )

    orders = pd.DataFrame(
        [
            # 1. Genuine online checkout order with address
            {
                "Order ID": 401,
                "Payment Method Title": "Cash on delivery",
                "Created via": "checkout",
                "Phone (Billing)": "01711111111",
                "Shipping Address 1": "House 12, Road 5, Mirpur, Dhaka",
            },
            # 2. Genuine online checkout order with billing address only
            {
                "Order ID": 402,
                "Payment Method Title": "Pay Online(bKash)",
                "Created via": "checkout",
                "Phone (Billing)": "01722222222",
                "Shipping Address 1": "",
                "Billing Address 1": "Dhanmondi, Dhaka",
            },
            # 3. Outlet order: has customer name & phone, but NO address (walk-in outlet purchase)
            {
                "Order ID": 403,
                "Payment Method Title": "Cash on delivery",
                "Created via": "checkout",
                "Full Name (Billing)": "Outlet Walkin",
                "Phone (Billing)": "01733333333",
                "Shipping Address 1": "",
                "Billing Address 1": "",
            },
            # 4. Outlet order: Payment is online but address is placeholder "Address Not Provided"
            {
                "Order ID": 404,
                "Payment Method Title": "Cash on delivery",
                "Created via": "checkout",
                "Phone (Billing)": "01744444444",
                "Shipping Address 1": "Address Not Provided",
            },
            # 5. Outlet counter cash order
            {
                "Order ID": 405,
                "Payment Method Title": "Cash",
                "Created via": "",
                "Shipping Address 1": "",
            },
        ]
    )

    # Test individual classification
    assert classify_order_source(orders.iloc[0]) == "Online"
    assert classify_order_source(orders.iloc[1]) == "Online"
    assert classify_order_source(orders.iloc[2]) == "Outlet"
    assert classify_order_source(orders.iloc[3]) == "Outlet"
    assert classify_order_source(orders.iloc[4]) == "Outlet"

    # Test filter_online_orders keeps only orders with address
    online_only = filter_online_orders(orders)
    assert set(online_only["Order ID"]) == {401, 402}


def test_orders_without_address_excluded_from_customer_mix():
    """Verify that orders without addresses are excluded from customer mix counts."""
    from src.utils.customer_registry import compute_new_vs_returning_counts

    orders_df = pd.DataFrame(
        [
            # Real online customer with address
            {
                "Order ID": 501,
                "Date": "2026-09-14 10:00:00",
                "Full Name (Billing)": "Alice Real",
                "Phone (Billing)": "01711111111",
                "Billing Email": "alice@example.com",
                "Shipping Address 1": "House 1, Road 2, Banani",
            },
            # Outlet customer with phone but NO address
            {
                "Order ID": 502,
                "Date": "2026-09-14 11:00:00",
                "Full Name (Billing)": "Bob Outlet",
                "Phone (Billing)": "01822222222",
                "Billing Email": "bob@example.com",
                "Shipping Address 1": "",
                "Billing Address 1": "",
            },
        ]
    )

    new_cnt, ret_cnt = compute_new_vs_returning_counts(orders_df, orders_df)
    # Only Alice should be counted; Bob has no address (outlet) and must be excluded
    assert new_cnt + ret_cnt == 1
