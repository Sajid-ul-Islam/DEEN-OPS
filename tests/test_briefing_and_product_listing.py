"""Unit tests for executive briefing gross format and product listing summary row."""

import pandas as pd
from src.processing.data_processing import (
    aggregate_product_listing,
    generate_executive_briefing,
)


def test_generate_executive_briefing_gross_only():
    """Executive briefing must use Gross Revenue and exclude cashback/net realized text."""
    report = generate_executive_briefing(
        today_rev=100000,
        today_qty=50,
        today_orders=25,
        today_aov=4000,
        dm={"last_shipped_order": "1001", "last_pathao_print": "1001"},
        top=pd.DataFrame(
            [{"Clean_Product": "Product A", "Total Qty": 10, "Total Amount": 25000}]
        ),
        gross_rev=100000,
        cashback_disc=5000,
    )

    # Must contain Gross Revenue and Avg Basket Value
    assert "Gross Revenue" in report
    assert "Avg Basket Value" in report
    assert "৳100,000" in report

    # Must NOT contain Net Realized or Cashback mentions
    assert "NET REALIZED REVENUE" not in report
    assert "Net Realized" not in report
    assert "Cashback" not in report
    assert "Pre-Discount" not in report
    assert "Post-Cashback" not in report


def test_product_listing_summary_row_structure():
    """Verify summary row calculation logic for product listing."""
    df = pd.DataFrame(
        {
            "Item Name": ["Item 1", "Item 1", "Item 2"],
            "SKU": ["SKU-1", "SKU-1", "SKU-2"],
            "Quantity": [2, 3, 5],
            "Order ID": [101, 102, 103],
            "Order Date": [
                "2026-09-10 10:00:00",
                "2026-09-10 11:00:00",
                "2026-09-11 12:00:00",
            ],
        }
    )

    merged = aggregate_product_listing(
        df,
        item_col="Item Name",
        qty_col="Quantity",
        sku_col="SKU",
    )
    tot_units = int(merged["Quantity"].sum())
    unique_orders = df["Order ID"].nunique()
    last_order = str(
        df.sort_values(by="Order Date", ascending=False)["Order ID"].iloc[0]
    )
    latest_date = pd.to_datetime(df["Order Date"]).max().strftime("%d %b %Y")

    summary_row = {
        "Item Name": f"TOTAL: {unique_orders} Orders | Last Order: #{last_order}",
        "SKU": f"Date: {latest_date}",
        "Quantity": tot_units,
    }
    display_df = pd.concat([merged, pd.DataFrame([summary_row])], ignore_index=True)

    assert tot_units == 10
    last_row = display_df.iloc[-1]
    assert "TOTAL: 3 Orders" in str(last_row["Item Name"])
    assert "#103" in str(last_row["Item Name"])
    assert last_row["Quantity"] == 10


def test_aggregate_product_listing_sorts_item_then_sku():
    """Ensure product listing sorts first item-wise, then SKU-wise regardless of row order or quantities."""
    df = pd.DataFrame(
        {
            "Item Name": [
                "Zebra Pants",
                "Alpha Shirt",
                "Alpha Shirt",
                "Beta Panjabi",
                "Beta Panjabi",
                "Alpha Shirt",
            ],
            "SKU": [
                "ZP-01",
                "AS-XL",
                "AS-M",
                "BP-40",
                "BP-38",
                "AS-L",
            ],
            "Quantity": [100, 5, 20, 15, 30, 2],
        }
    )

    result = aggregate_product_listing(
        df,
        item_col="Item Name",
        qty_col="Quantity",
        sku_col="SKU",
    )

    # Must be sorted: Alpha Shirt (AS-L, AS-M, AS-XL), Beta Panjabi (BP-38, BP-40), Zebra Pants (ZP-01)
    expected_items = [
        "Alpha Shirt",
        "Alpha Shirt",
        "Alpha Shirt",
        "Beta Panjabi",
        "Beta Panjabi",
        "Zebra Pants",
    ]
    expected_skus = ["AS-L", "AS-M", "AS-XL", "BP-38", "BP-40", "ZP-01"]
    expected_qtys = [2, 20, 5, 30, 15, 100]

    assert result["Item Name"].tolist() == expected_items
    assert result["SKU"].tolist() == expected_skus
    assert result["Quantity"].tolist() == expected_qtys


def test_aggregate_product_listing_without_sku():
    """Ensure product listing sorts item-wise when SKU column is omitted or None."""
    df = pd.DataFrame(
        {
            "Item Name": ["Shirt", "Pant", "Panjabi", "Belt"],
            "Quantity": [10, 5, 20, 2],
        }
    )

    result = aggregate_product_listing(
        df,
        item_col="Item Name",
        qty_col="Quantity",
        sku_col=None,
    )

    expected_items = ["Belt", "Panjabi", "Pant", "Shirt"]
    assert result["Item Name"].tolist() == expected_items
    assert result["Quantity"].tolist() == [2, 20, 5, 10]


def test_product_listing_column_auto_detection():
    """Verify that product listing column autodetection identifies standard and variant headers."""
    from src.processing.column_detection import (
        DATE_COL_CANDIDATES,
        ITEM_NAME_COL_CANDIDATES,
        ORDER_ID_COL_CANDIDATES,
        QTY_COL_CANDIDATES,
        SKU_COL_CANDIDATES,
        detect_column,
        find_columns,
    )

    # Standard WooCommerce schema
    wc_df = pd.DataFrame(
        columns=[
            "Order ID",
            "Order Status",
            "Date",
            "Customer Name",
            "Phone (Billing)",
            "Item Name",
            "SKU",
            "Quantity",
            "Item Cost",
            "Total Amount",
        ]
    )
    det = find_columns(wc_df)
    assert (
        detect_column(wc_df, ITEM_NAME_COL_CANDIDATES)
        or det.get("item")
        or det.get("name")
    ) == "Item Name"
    assert (detect_column(wc_df, SKU_COL_CANDIDATES) or det.get("sku")) == "SKU"
    assert (detect_column(wc_df, QTY_COL_CANDIDATES) or det.get("qty")) == "Quantity"
    assert (
        detect_column(wc_df, ORDER_ID_COL_CANDIDATES) or det.get("order_id")
    ) == "Order ID"
    assert (detect_column(wc_df, DATE_COL_CANDIDATES) or det.get("date")) == "Date"

    # Exported warehouse picking CSV with custom header variations
    custom_df = pd.DataFrame(
        columns=[
            "invoice_number",
            "created_date",
            "product_title",
            "barcode",
            "item_quantity",
        ]
    )
    det_custom = find_columns(custom_df)
    assert (
        detect_column(custom_df, ITEM_NAME_COL_CANDIDATES)
        or det_custom.get("item")
        or det_custom.get("name")
    ) == "product_title"
    assert (
        detect_column(custom_df, SKU_COL_CANDIDATES) or det_custom.get("sku")
    ) == "barcode"
    assert (
        detect_column(custom_df, QTY_COL_CANDIDATES) or det_custom.get("qty")
    ) == "item_quantity"
    assert (
        detect_column(custom_df, ORDER_ID_COL_CANDIDATES) or det_custom.get("order_id")
    ) == "invoice_number"
    assert (
        detect_column(custom_df, DATE_COL_CANDIDATES) or det_custom.get("date")
    ) == "created_date"


def test_aggregate_data_and_donut_chart_handles_nan_quantity():
    """Verify that aggregate_data and category charts handle NaNs in Quantity and Total Amount without producing NaN Total Qty."""
    import numpy as np
    from src.processing.data_processing import aggregate_data

    df = pd.DataFrame(
        {
            "Product Name": ["Item A", "Item A", "Item B"],
            "SKU": ["A-1", "A-1", "B-1"],
            "Category": ["Shirt", "Shirt", "Panjabi"],
            "Sub-Category": ["Formal", "Formal", "Panjabi"],
            "Quantity": [2.0, np.nan, 3.0],
            "Total Amount": [2000.0, np.nan, 3500.0],
            "Item Cost": [1000.0, 1000.0, 1166.67],
            "Clean_Product": ["Item A", "Item A", "Item B"],
            "Is_Bundle_Combo": [False, False, False],
        }
    )

    drill, summ, top, basket = aggregate_data(df, {})
    assert summ is not None
    assert not summ["Total Qty"].isna().any(), (
        "Total Qty in summ must not contain any NaN"
    )
    assert not summ["Total Amount"].isna().any(), (
        "Total Amount in summ must not contain any NaN"
    )
    assert summ.loc[summ["Category"] == "Shirt", "Total Qty"].iloc[0] == 2.0
    assert summ.loc[summ["Category"] == "Shirt", "Total Amount"].iloc[0] == 2000.0


def test_product_listing_export_file_sorted_item_then_sku():
    """Verify that export file data is sorted item-wise first, then SKU-wise, and export_to_styled_excel generates valid xlsx."""
    from src.services.exports.excel_exporter import export_to_styled_excel

    raw_data = pd.DataFrame(
        {
            "Item Name": [
                "Pants",
                "Shirt",
                "Shirt",
                "Panjabi",
                "Panjabi",
            ],
            "SKU": [
                "P-32",
                "S-XL",
                "S-M",
                "PJ-42",
                "PJ-40",
            ],
            "Quantity": [1, 2, 3, 4, 5],
        }
    )

    merged = aggregate_product_listing(
        raw_data,
        item_col="Item Name",
        qty_col="Quantity",
        sku_col="SKU",
    )

    summary_row = {
        "Item Name": "TOTAL: 5 Orders",
        "SKU": "Date: 13 Sep 2026",
        "Quantity": 15,
    }
    display_df = pd.concat([merged, pd.DataFrame([summary_row])], ignore_index=True)

    # First row is Panjabi / PJ-40
    assert display_df.iloc[0]["Item Name"] == "Panjabi"
    assert display_df.iloc[0]["SKU"] == "PJ-40"

    # Second row is Panjabi / PJ-42
    assert display_df.iloc[1]["Item Name"] == "Panjabi"
    assert display_df.iloc[1]["SKU"] == "PJ-42"

    # Third row is Pants / P-32
    assert display_df.iloc[2]["Item Name"] == "Pants"
    assert display_df.iloc[2]["SKU"] == "P-32"

    # Fourth row is Shirt / S-M
    assert display_df.iloc[3]["Item Name"] == "Shirt"
    assert display_df.iloc[3]["SKU"] == "S-M"

    # Fifth row is Shirt / S-XL
    assert display_df.iloc[4]["Item Name"] == "Shirt"
    assert display_df.iloc[4]["SKU"] == "S-XL"

    # Summary row at the end
    assert "TOTAL" in display_df.iloc[5]["Item Name"]

    # Export to styled Excel
    excel_bytes = export_to_styled_excel(
        {"Product Listing": display_df},
        group_by_col="Item Name",
    )
    assert isinstance(excel_bytes, bytes)
    assert len(excel_bytes) > 0
    # Valid ZIP header for xlsx
    assert excel_bytes[:2] == b"PK"


def test_generate_executive_briefing_with_selects_split():
    """Verify briefing includes DEEN Selects vs Regular breakdown when stats provided."""
    selects_stats = {
        "total_revenue": 100000.0,
        "total_qty": 50,
        "selects_rev": 30000.0,
        "selects_qty": 15,
        "selects_rev_share": 30.0,
        "regular_rev": 70000.0,
        "regular_qty": 35,
        "regular_rev_share": 70.0,
    }
    report = generate_executive_briefing(
        today_rev=100000,
        today_qty=50,
        today_orders=25,
        today_aov=4000,
        dm={"last_shipped_order": "1001", "last_pathao_print": "1001"},
        top=pd.DataFrame(
            [{"Clean_Product": "Product A", "Total Qty": 10, "Total Amount": 25000}]
        ),
        gross_rev=100000,
        cashback_disc=0.0,
        selects_stats=selects_stats,
    )

    assert "Collection Split:" in report
    assert "DEEN Selects:" in report
    assert "৳30,000" in report
    assert "15 pcs · 30.0%" in report
    assert "DEEN Regular:" in report
    assert "৳70,000" in report
    assert "35 pcs · 70.0%" in report


def test_build_export_data_includes_subcategory_sales():
    """Verify Excel export builder generates Sub-Category Sales tab."""
    from src.components.dashboard.dashboard_output import _build_export_data

    active_df = pd.DataFrame(
        {
            "Category": ["Pants", "Pants", "Shirts"],
            "Sub-Category": ["Cargo Pants", "Jeans", "Polo Shirt"],
            "Quantity": [2, 3, 5],
            "Total Amount": [3000.0, 4500.0, 6000.0],
        }
    )

    export_data = _build_export_data(
        is_operational=True,
        summ=pd.DataFrame(),
        top=pd.DataFrame(),
        active_df=active_df,
        today_rev=13500.0,
        today_qty=10,
        today_orders=5,
        today_aov=2700.0,
        dm={},
        final_report_text="Sample report",
    )

    assert "Sub-Category Sales" in export_data
    sub_df = export_data["Sub-Category Sales"]
    assert "Sub-Category" in sub_df.columns
    assert "Sales Quantity (Units)" in sub_df.columns
    assert "Sales Amount (BDT)" in sub_df.columns
    assert "Revenue Share (%)" in sub_df.columns
    assert len(sub_df) == 3


def test_render_product_listing_tab_smoketest():
    """Verify render_product_listing_tab runs without TypeError or argument mismatches."""
    from unittest.mock import patch
    import streamlit as st
    from src.pages.product_listing import render_product_listing_tab

    with patch.object(st, "session_state", {}):
        with patch.object(st, "radio", return_value="Live WooCommerce Session"):
            with patch.object(st, "markdown"):
                render_product_listing_tab()


def test_filter_live_orders_and_vectorized_search():
    """_filter_live_orders excludes cancelled/completed/outlet rows and _vectorized_search matches across columns."""
    from src.pages.product_listing import (
        _filter_live_orders,
        _resolve_listing_meta,
        _vectorized_search,
    )

    df = pd.DataFrame(
        [
            {
                "Order ID": "18510",
                "Order Status": "processing",
                "Created via": "checkout",
                "Payment Method Title": "Cash on delivery",
                "Item Name": "Royal Panjabi",
                "Order Date": "2026-12-21 10:00:00",
            },
            {
                "Order ID": "18511",
                "Order Status": "shipped",
                "Created via": "checkout",
                "Payment Method Title": "Cash on delivery",
                "Item Name": "Classic Kurta",
                "Order Date": "2026-12-21 10:05:00",
            },
            {
                "Order ID": "18512",
                "Order Status": "cancelled",
                "Created via": "checkout",
                "Payment Method Title": "Cash on delivery",
                "Item Name": "Cancelled Item",
                "Order Date": "2026-12-21 10:10:00",
            },
            {
                "Order ID": "18513",
                "Order Status": "completed",
                "Created via": "checkout",
                "Payment Method Title": "Cash on delivery",
                "Item Name": "Completed Item",
                "Order Date": "2026-12-21 10:15:00",
            },
            {
                "Order ID": "18514",
                "Order Status": "processing",
                "Created via": "pos",
                "Payment Method Title": "Outlet Cash",
                "Item Name": "POS Item",
                "Order Date": "2026-12-21 10:20:00",
            },
        ]
    )

    active_online = _filter_live_orders(df, "Active (Queue + Processing)", "Online")
    assert set(active_online["Order ID"]) == {"18510"}

    shipped_online = _filter_live_orders(df, "Shipped", "Online")
    assert set(shipped_online["Order ID"]) == {"18511"}

    non_cancelled_online = _filter_live_orders(df, "All Non-Cancelled", "Online")
    assert set(non_cancelled_online["Order ID"]) == {"18510", "18511"}

    found = _vectorized_search(df, "kurta")
    assert list(found["Order ID"]) == ["18511"]

    date_val, last_order = _resolve_listing_meta(non_cancelled_online, "Order ID")
    assert date_val == "21 Dec 2026"
    assert last_order == "#18511"


def test_pathao_bulk_honors_manual_column_overrides():
    """generate_pathao_bulk_consignments uses explicit mapped column overrides."""
    from src.processing.sip_outlet_processor import generate_pathao_bulk_consignments

    df = pd.DataFrame(
        [
            {
                "Order ID": "19001",
                "Item Outlet": "Warehouse",
                "Custom_Name": "Tariq Hasan",
                "Custom_Phone": "01711223344",
                "Custom_Addr": "House 10, Mirpur",
                "Custom_City": "Dhaka",
                "Custom_Item": "Winter Jacket",
                "Custom_SKU": "WJ-01",
                "Custom_Qty": 2,
                "Custom_Price": 1200,
                "Order Total Amount": 2450,
            }
        ]
    )

    out = generate_pathao_bulk_consignments(
        df=df,
        order_col="Order ID",
        target_col="Item Outlet",
        sku_col="Custom_SKU",
        name_col="Custom_Name",
        phone_col="Custom_Phone",
        address_col="Custom_Addr",
        city_col="Custom_City",
        cost_col="Custom_Price",
        qty_col="Custom_Qty",
        item_col="Custom_Item",
    )

    assert len(out) == 1
    assert out.loc[0, "RecipientName(*)"] == "Tariq Hasan"
    assert out.loc[0, "RecipientPhone(*)"] == "01711223344"
    assert "Winter Jacket x2" in out.loc[0, "ItemDesc"]
    assert int(out.loc[0, "ItemQuantity"]) == 2


def test_find_picking_stock_shortages():
    """_find_picking_stock_shortages flags SKUs exceeding outlet or total stock."""
    from src.pages.product_listing import _find_picking_stock_shortages

    listing_df = pd.DataFrame(
        [
            {"Item Name": "Jacket", "SKU": "WJ-01", "Quantity": 5},
            {"Item Name": "Panjabi", "SKU": "PJ-02", "Quantity": 2},
        ]
    )
    stock_df = pd.DataFrame(
        [
            {"SKU": "wj-01", "Mirpur": 3, "Ecom-Mirpur": 1, "Total": 4},
            {"SKU": "PJ-02", "Mirpur": 4, "Ecom-Mirpur": 5, "Total": 9},
        ]
    )

    mirpur_shortages = _find_picking_stock_shortages(
        listing_df, stock_df, sku_col="SKU", qty_col="Quantity", outlet_name="Mirpur"
    )
    assert len(mirpur_shortages) == 1
    assert mirpur_shortages[0]["SKU"] == "WJ-01"
    assert mirpur_shortages[0]["Required"] == 5
    assert mirpur_shortages[0]["Available"] == 3
