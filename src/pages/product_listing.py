"""Product Listing & Outlet Dispatch Workspace.

Enables users to upload or sync WooCommerce order exports with SIP outlet data,
automatically map item-wise dispatch locations, generate outlet-specific and global
picking lists with pastel group styling, and export 15-column Pathao Bulk consignments
with automated split-dispatch rules.
"""

from __future__ import annotations

import colorsys
from typing import Optional

import pandas as pd
import streamlit as st

from src.components.ui.ui_components import render_metric_grid, render_premium_header
from src.config.constants import (
    ACTIVE_STATUSES,
    CANCELLED_STATUSES,
    COMPLETED_STATUSES,
    HOLD_WAITING_STATUSES,
    SHIPPED_STATUSES,
    bd_now,
    bd_today,
)
from src.processing.completed_analytics import (
    filter_online_orders,
    classify_order_source,
)
from src.processing.orders.date_utils import safe_coerce_datetime_naive
from src.processing.orders.product_aggregator import aggregate_product_listing
from src.processing.sip_outlet_processor import (
    auto_map_columns,
    compute_sip_stats,
    generate_outlet_product_listing,
    generate_pathao_bulk_consignments,
    is_inside_dhaka,
    process_order_item_outlets,
)
from src.services.exports.excel_exporter import export_to_styled_excel
from src.utils.file_io import read_uploaded, to_excel_bytes

# Role -> (UI label, is the role required to run the mapping)
_ROLE_LABELS = {
    "order": ("Order Identifier", True),
    "sip": ("SIP Routing JSON", True),
    "item": ("Item Name", False),
    "sku": ("SKU", False),
    "qty": ("Quantity", False),
    "name": ("Recipient Name", False),
    "phone": ("Recipient Phone", False),
    "address": ("Recipient Address", False),
    "city": ("Recipient City", False),
    "cost": ("Item Cost", False),
}


def _render_column_mapping_ui(df: pd.DataFrame) -> dict[str, Optional[str]]:
    """Auto-detect columns, render an editable mapping UI, return the mapping."""
    auto = auto_map_columns(df)
    cols = df.columns.tolist()
    choices = ["(not found)"] + cols

    mapping: dict[str, Optional[str]] = {}
    with st.expander(
        "⚙️ Column Mapping (auto-detected — adjust if needed)", expanded=False
    ):
        st.caption(
            "Standard columns are detected automatically from your file headers. "
            "Only the Order Identifier is required; everything else is optional — "
            "missing optional columns degrade gracefully instead of failing."
        )
        n_roles = len(_ROLE_LABELS)
        role_cols = st.columns(min(n_roles, 4))
        for i, (role, (label, _required)) in enumerate(_ROLE_LABELS.items()):
            detected = auto.get(role)
            default = detected if detected is not None else "(not found)"
            if default not in choices:
                default = "(not found)"
            with role_cols[i % len(role_cols)]:
                chosen = st.selectbox(
                    label,
                    choices,
                    index=choices.index(default),
                    key=f"pl_map_{role}",
                    help=(
                        f"Auto-detected: {detected}"
                        if detected is not None
                        else "No matching column found — pick one manually or leave as '(not found)'."
                    ),
                )
            mapping[role] = chosen if chosen != "(not found)" else None

        missing_optional = [
            _ROLE_LABELS[r][0]
            for r, v in mapping.items()
            if v is None and not _ROLE_LABELS[r][1]
        ]
        if missing_optional:
            st.info(
                "ℹ️ Optional columns not found: "
                + ", ".join(missing_optional)
                + ". The tool will continue without them."
            )
    return mapping


def _apply_pastel_colors(
    data_df: pd.DataFrame, color_col: Optional[str] = None
) -> pd.DataFrame:
    """Apply soft pastel color distinction to rows grouped by item/SKU with summary row emphasis."""
    styles = pd.DataFrame("", index=data_df.index, columns=data_df.columns)
    if not color_col or color_col not in data_df.columns:
        return styles
    content_df = data_df.iloc[:-1] if len(data_df) > 1 else data_df
    unique_vals = content_df[color_col].unique()

    color_dict = {}
    for i, val in enumerate(unique_vals):
        hue = (i * 0.618033988749895) % 1.0
        rgb = colorsys.hls_to_rgb(hue, 0.94, 0.45)
        color_dict[val] = "#%02x%02x%02x" % (
            int(rgb[0] * 255),
            int(rgb[1] * 255),
            int(rgb[2] * 255),
        )

    for idx, row in content_df.iterrows():
        val = row.get(color_col)
        hex_c = color_dict.get(val, "#ffffff")
        styles.loc[idx, :] = (
            f"background-color: {hex_c}; color: #0f172a; font-weight: 500;"
        )

    if len(data_df) > 0:
        last_idx = data_df.index[-1]
        styles.loc[last_idx, :] = (
            "background-color: #e2e8f0; color: #0f172a; "
            "font-weight: 800; border-top: 2px solid #475569;"
        )
    return styles


def _filter_live_orders(
    df: pd.DataFrame, status_scope: str, source_scope: str
) -> pd.DataFrame:
    """Filter live WooCommerce rows by operational status and order source."""
    if df is None or df.empty:
        return pd.DataFrame() if df is None else df

    res = df.copy()
    if source_scope == "Online":
        res = filter_online_orders(res)
    elif source_scope == "Outlet":
        src_series = res.apply(classify_order_source, axis=1)
        res = res[src_series == "Outlet"].copy()

    status_col = next(
        (c for c in ["Order Status", "Status", "order_status"] if c in res.columns),
        None,
    )
    if status_col and not res.empty:
        st_lower = res[status_col].astype(str).str.lower().str.strip()
        excluded = {s.lower() for s in CANCELLED_STATUSES} | {
            s.lower() for s in COMPLETED_STATUSES
        }
        if status_scope == "Active (Queue + Processing)":
            allowed = {s.lower() for s in ACTIVE_STATUSES} | {
                s.lower() for s in HOLD_WAITING_STATUSES
            }
            res = res[st_lower.isin(allowed)].copy()
        elif status_scope == "Shipped":
            allowed = {s.lower() for s in SHIPPED_STATUSES}
            res = res[st_lower.isin(allowed)].copy()
        else:
            res = res[~st_lower.isin(excluded)].copy()

    return res


def _vectorized_search(df: pd.DataFrame, query: str) -> pd.DataFrame:
    """Filter a DataFrame by substring match across all columns without row-wise apply."""
    q = query.strip().lower()
    if not q or df.empty:
        return df
    mask = pd.Series(False, index=df.index)
    for col in df.columns:
        mask = mask | df[col].astype(str).str.lower().str.contains(
            q, regex=False, na=False
        )
    return df[mask]


def _resolve_listing_meta(df: pd.DataFrame, order_col: str) -> tuple[str, str]:
    """Resolve (latest_date_str, last_order_display) in BDT for picking list headers."""
    date_val: Optional[str] = None
    for c in ["mod_dt_parsed", "dt_parsed", "Order Date", "Date", "date", "created_at"]:
        if c in df.columns:
            dt_series = safe_coerce_datetime_naive(df[c]).dropna()
            if not dt_series.empty:
                date_val = dt_series.max().strftime("%d %b %Y")
                break
            first_valid = df[c].dropna()
            if not first_valid.empty:
                date_val = str(first_valid.iloc[-1])[:10]
                break
    if not date_val:
        date_val = bd_today().strftime("%d %b %Y")

    last_order_num = "—"
    if order_col in df.columns:
        valid_orders = df.dropna(subset=[order_col])
        if not valid_orders.empty:
            num_ids = pd.to_numeric(valid_orders[order_col], errors="coerce")
            if num_ids.notna().any():
                last_order_num = str(int(num_ids.max()))
            else:
                extracted = pd.to_numeric(
                    valid_orders[order_col]
                    .astype(str)
                    .str.extract(r"(\d+)", expand=False),
                    errors="coerce",
                )
                if extracted.notna().any():
                    last_order_num = str(
                        valid_orders.loc[extracted.idxmax(), order_col]
                    )
                else:
                    last_order_num = str(valid_orders[order_col].iloc[-1])

    last_order_display = (
        f"#{last_order_num}"
        if (last_order_num != "—" and not str(last_order_num).startswith("#"))
        else str(last_order_num)
    )
    return date_val, last_order_display


def _find_picking_stock_shortages(
    listing_df: pd.DataFrame,
    stock_df: Optional[pd.DataFrame],
    *,
    sku_col: Optional[str],
    qty_col: str,
    outlet_name: Optional[str] = None,
) -> list[dict[str, object]]:
    """Compare picking list SKU quantities against outlet_stock_df when available."""
    if (
        listing_df.empty
        or stock_df is None
        or stock_df.empty
        or not sku_col
        or sku_col not in listing_df.columns
        or "SKU" not in stock_df.columns
    ):
        return []

    target_stock_col = "Total"
    if outlet_name and outlet_name not in {"All", "🌐 All Outlets (Global)"}:
        matched_col = next(
            (
                c
                for c in stock_df.columns
                if outlet_name.lower() in str(c).lower()
                or (outlet_name.lower() == "warehouse" and "ecom" in str(c).lower())
            ),
            None,
        )
        if matched_col:
            target_stock_col = matched_col

    if target_stock_col not in stock_df.columns:
        return []

    stock_lookup = (
        stock_df.assign(_sku_key=stock_df["SKU"].astype(str).str.strip().str.upper())
        .groupby("_sku_key")[target_stock_col]
        .sum()
        .to_dict()
    )

    shortages: list[dict[str, object]] = []
    for _, row in listing_df.iterrows():
        sku_val = str(row.get(sku_col, "")).strip().upper()
        if (
            not sku_val
            or sku_val in {"NAN", "NONE", "N/A"}
            or sku_val not in stock_lookup
        ):
            continue
        req_qty = int(pd.to_numeric(row.get(qty_col, 0), errors="coerce") or 0)
        avail_qty = int(pd.to_numeric(stock_lookup[sku_val], errors="coerce") or 0)
        if req_qty > avail_qty:
            shortages.append(
                {
                    "SKU": sku_val,
                    "Required": req_qty,
                    "Available": avail_qty,
                    "Column": target_stock_col,
                }
            )
    return shortages


def _render_picking_list_panel(
    listing_df: pd.DataFrame,
    source_df: pd.DataFrame,
    *,
    order_col: str,
    item_col: str,
    qty_col: str,
    sku_col: Optional[str],
    title: str,
    sheet_name: str,
    download_label: str,
    file_prefix: str,
    show_heading: bool = True,
    outlet_name: Optional[str] = None,
) -> None:
    """Render picking list KPIs, pastel-grouped preview table, and styled Excel download."""
    if listing_df.empty:
        return

    tot_units = int(listing_df[qty_col].sum())
    tot_skus = len(listing_df)
    unique_orders = (
        source_df[order_col].nunique()
        if order_col in source_df.columns
        else len(source_df)
    )
    date_val, last_order_display = _resolve_listing_meta(source_df, order_col)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("📦 Total Units Required", f"{tot_units:,}")
    m2.metric("🏷️ Unique SKUs / Products", f"{tot_skus:,}")
    m3.metric(
        "🛒 Total Orders",
        f"{unique_orders:,}"
        if isinstance(unique_orders, (int, float))
        else f"{unique_orders}",
    )
    m4.metric("📋 Last Order & Date", f"{last_order_display} · {date_val}")

    st.divider()

    shortages = _find_picking_stock_shortages(
        listing_df,
        st.session_state.get("outlet_stock_df"),
        sku_col=sku_col,
        qty_col=qty_col,
        outlet_name=outlet_name,
    )
    if shortages:
        preview = ", ".join(
            f"{s['SKU']} (need {s['Required']}, stock {s['Available']})"
            for s in shortages[:5]
        )
        suffix = f" (+{len(shortages) - 5} more)" if len(shortages) > 5 else ""
        st.warning(
            f"⚠️ **Potential Stock Shortage ({len(shortages)} SKU(s)):** {preview}{suffix}"
        )

    orders_label = (
        f"{unique_orders:,} Orders"
        if isinstance(unique_orders, (int, float))
        else f"{unique_orders}"
    )
    summary_row: dict[str, object] = {}
    if sku_col and sku_col in listing_df.columns:
        summary_row[item_col] = (
            f"TOTAL: {orders_label} | Last Order: {last_order_display}"
        )
        summary_row[sku_col] = f"Date: {date_val}"
    else:
        summary_row[item_col] = (
            f"TOTAL: {orders_label} | Last Order: {last_order_display} | Date: {date_val}"
        )
    summary_row[qty_col] = tot_units

    display_df = pd.concat([listing_df, pd.DataFrame([summary_row])], ignore_index=True)
    export_col = (
        item_col
        if item_col in display_df.columns
        else (sku_col if sku_col and sku_col in display_df.columns else None)
    )

    if show_heading:
        st.markdown(f"### {title}")

    column_cfg = {
        qty_col: st.column_config.NumberColumn("📦 Total Quantity", format="%d"),
        item_col: st.column_config.TextColumn("🛍️ Item Name"),
    }
    st.dataframe(
        display_df.style.apply(
            lambda d: _apply_pastel_colors(d, color_col=export_col),
            axis=None,
        ),
        use_container_width=True,
        height=min(600, max(300, len(display_df) * 35 + 40)),
        column_config=column_cfg,
    )

    excel_styled_bytes = export_to_styled_excel(
        {sheet_name[:31]: display_df},
        group_by_col=export_col,
    )
    st.download_button(
        label=download_label,
        data=excel_styled_bytes,
        file_name=f"{file_prefix}_{bd_now().strftime('%Y%m%d_%H%M%S')}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
        use_container_width=True,
    )


def render_product_listing_tab() -> None:
    """Render the Product Listing & Outlet Dispatch workspace."""
    render_premium_header(
        title="Product Catalog & Outlet Inventory",
        subtitle="Multi-outlet stock matrix, branch replenishment, picking lists, and Pathao bulk dispatch.",
        icon="📋",
    )

    tab_stock, tab_dispatch = st.tabs(
        [
            "Warehouse & Outlet Stock Matrix",
            "Order Dispatch & Picking Lists",
        ]
    )

    with tab_stock:
        from src.components.dashboard.outlet_stock_view import render_outlet_stock_view

        render_outlet_stock_view()

    with tab_dispatch:
        _render_dispatch_workflow()


def _render_dispatch_workflow() -> None:
    """Render the Order Dispatch & Picking Lists workflow."""
    # 1. Data Source Selection
    source_opt = st.radio(
        "Select Data Source:",
        [
            "⚡ Live WooCommerce Session",
            "📁 Upload Order File (Excel/CSV)",
        ],
        horizontal=True,
        key="pl_source_opt",
    )

    df: Optional[pd.DataFrame] = None

    if source_opt == "⚡ Live WooCommerce Session":
        wc_df = st.session_state.get("wc_curr_df")
        if wc_df is None or wc_df.empty:
            wc_df = st.session_state.get("wc_full_df")
        if wc_df is not None and not wc_df.empty:
            c_st, c_src = st.columns(2)
            with c_st:
                live_status_scope = st.radio(
                    "Order Status Scope:",
                    ["Active (Queue + Processing)", "Shipped", "All Non-Cancelled"],
                    index=0,
                    horizontal=True,
                    key="pl_live_status_scope",
                )
            with c_src:
                live_source_scope = st.radio(
                    "Order Source:",
                    ["Online", "Both", "Outlet"],
                    index=0,
                    horizontal=True,
                    key="pl_live_source_scope",
                )
            df = _filter_live_orders(wc_df, live_status_scope, live_source_scope)
            st.info(
                f"Loaded **{len(df):,}** {live_source_scope.lower()} rows "
                f"({live_status_scope}) from live WooCommerce sync."
            )
        else:
            st.warning(
                "No live order data in memory. Please sync orders or upload a file."
            )
    else:
        uploaded_file = st.file_uploader(
            "Upload Customer Order Spreadsheet (Excel or CSV):",
            type=["xlsx", "xls", "csv"],
            key="pl_file_uploader",
        )
        if uploaded_file is not None:
            try:
                df = read_uploaded(uploaded_file)
                st.success(f"Uploaded **{len(df):,}** rows successfully.")
            except Exception as e:
                st.error(f"Error reading file: {e}")

    if df is None or df.empty:
        st.info("💡 Upload an order file or sync live WooCommerce data to proceed.")
        return

    # 2. Column Mapping
    mapping = _render_column_mapping_ui(df)
    order_col = mapping["order"]
    sip_col = mapping["sip"]

    if order_col is None:
        st.error(
            "⚠️ No Order Identifier column detected. Please pick the column that "
            "contains the order number (e.g. 'Order Number', 'Order ID') in the "
            "Column Mapping section above."
        )
        return

    if sip_col is None and "Item Outlet" not in df.columns:
        st.warning(
            "⚠️ No SIP routing column detected — all items will be assigned to the "
            "default outlet (Warehouse). Select the SIP/Outlet JSON column above "
            "if your file has one."
        )

    with st.expander("⚙️ Target Column & Outlet Settings", expanded=False):
        c_set1, c_set2 = st.columns(2)
        with c_set1:
            target_col_name = st.text_input(
                "Outlet Column Name:",
                value="Item Outlet",
                key="pl_target_col_name",
            )
        with c_set2:
            canonical_toggle = st.checkbox(
                "Canonical Outlet Names (e.g. 'mirpur-12' -> 'Mirpur')",
                value=True,
                key="pl_canonical_toggle",
            )

    # 3. Process DataFrame for Outlet Allocation
    with st.spinner("Mapping item outlets..."):
        processed_df = process_order_item_outlets(
            df=df,
            order_col=order_col,
            sip_col=sip_col,
            target_col=target_col_name,
            canonical=canonical_toggle,
        )
        stats = compute_sip_stats(
            df=processed_df,
            order_col=order_col,
            outlet_col=target_col_name,
        )

    # 4. Display Summary KPI Cards
    metrics = [
        {
            "label": "Total Line Items",
            "value": f"{stats['total_items']:,}",
            "icon": "📦",
        },
        {"label": "Unique Orders", "value": f"{stats['total_orders']:,}", "icon": "🧾"},
        {
            "label": "Multi-Item Orders",
            "value": f"{stats['multi_item_orders']:,}",
            "icon": "🛍️",
        },
        {
            "label": "Split Outlet Orders",
            "value": f"{stats['split_orders_count']:,}",
            "icon": "🔀",
        },
    ]
    render_metric_grid(metrics)

    # 5. Outlet Breakdown
    outlet_counts = stats.get("outlet_counts", {})
    if outlet_counts:
        st.markdown("##### 📍 Outlet Allocation Summary")
        cols_b = st.columns(min(len(outlet_counts), 5))
        for idx, (outlet, count) in enumerate(outlet_counts.items()):
            col_target = cols_b[idx % len(cols_b)]
            pct = (count / stats["total_items"] * 100) if stats["total_items"] else 0
            col_target.metric(
                label=outlet, value=f"{count:,} items", delta=f"{pct:.1f}%"
            )

    # 6. Split Orders Warning Card
    if stats["split_orders_count"] > 0:
        with st.expander(
            f"⚠️ Split-Outlet Orders Detected ({stats['split_orders_count']} orders)",
            expanded=False,
        ):
            st.warning(
                "The following orders contain items dispatched from **multiple different outlets**. "
                "These orders will require split fulfillment or partial dispatch:"
            )
            split_rows = []
            for item in stats["split_orders"]:
                order_id = item["order_id"]
                sub = processed_df[processed_df[order_col] == order_id]
                item_names = (
                    sub[mapping["item"]].tolist()
                    if mapping["item"] and mapping["item"] in sub
                    else []
                )
                outlets = sub[target_col_name].tolist()
                items_detail = (
                    " | ".join(
                        [
                            f"{name} ({out})"
                            for name, out in zip(item_names, outlets, strict=True)
                        ]
                    )
                    if item_names
                    else item["summary"]
                )
                split_rows.append(
                    {
                        "Order Number": order_id,
                        "Items Count": item["item_count"],
                        "Outlets": item["summary"],
                        "Details": items_detail,
                    }
                )
            st.dataframe(
                pd.DataFrame(split_rows), use_container_width=True, hide_index=True
            )

    st.divider()

    # 7. Multi-View Tabs
    tab_full, tab_wh_listing, tab_global_listing, tab_pathao = st.tabs(
        [
            "Outlets & Fulfillment Matrix",
            "Outlet-Wise Picking List",
            "Global Product Listing",
            "Pathao Bulk Consignments",
        ]
    )

    with tab_full:
        st.markdown(f"##### 📋 Order Line Items with '{target_col_name}' Column")

        c_filter, c_search = st.columns([2, 2])
        with c_filter:
            avail_outlets = ["All Outlets"] + list(outlet_counts.keys())
            selected_outlet = st.selectbox(
                "Filter by Outlet:", avail_outlets, key="pl_outlet_filter"
            )
        with c_search:
            search_query = st.text_input(
                "Search Order or Item:", "", key="pl_search_query"
            )

        matrix_display_df = processed_df.copy()
        if selected_outlet != "All Outlets":
            matrix_display_df = matrix_display_df[
                matrix_display_df[target_col_name] == selected_outlet
            ]

        if search_query.strip():
            matrix_display_df = _vectorized_search(matrix_display_df, search_query)

        st.caption(
            f"Showing **{len(matrix_display_df):,}** of **{len(processed_df):,}** rows"
        )
        st.dataframe(matrix_display_df, use_container_width=True)

        excel_bytes = to_excel_bytes(processed_df, sheet_name="Order_Item_Outlets")
        st.download_button(
            label=f"Download Enriched Excel with '{target_col_name}'",
            icon=":material/download:",
            data=excel_bytes,
            file_name="orders_with_item_outlets.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            type="secondary",
            use_container_width=True,
        )

    with tab_wh_listing:
        c_pick_out = st.columns([2])[0]
        with c_pick_out:
            listing_outlet_options = (
                ["Warehouse"] + [o for o in outlet_counts if o != "Warehouse"] + ["All"]
            )
            selected_listing_outlet = st.selectbox(
                "Select Outlet for Product Listing:",
                listing_outlet_options,
                index=0,
                key="pl_listing_outlet_choice",
            )

        pl_item_col = mapping["item"]
        pl_sku_col = mapping["sku"]
        pl_qty_col = mapping["qty"]

        if pl_item_col is None:
            st.warning(
                "⚠️ No Item Name column mapped — cannot build the picking list. "
                "Set the 'Item Name' mapping in the Column Mapping section above."
            )
        else:
            filtered_raw = (
                processed_df[processed_df[target_col_name] == selected_listing_outlet]
                if selected_listing_outlet != "All"
                else processed_df
            )

            outlet_listing_df = generate_outlet_product_listing(
                df=processed_df,
                outlet=selected_listing_outlet,
                item_col=pl_item_col,
                qty_col=pl_qty_col,
                sku_col=pl_sku_col,
                outlet_col=target_col_name,
            )

            if outlet_listing_df.empty:
                st.warning(
                    f"No line items found for outlet **{selected_listing_outlet}**."
                )
            else:
                qty_sum_col = (
                    pl_qty_col
                    if pl_qty_col and pl_qty_col in outlet_listing_df.columns
                    else "__qty_placeholder__"
                )
                _render_picking_list_panel(
                    outlet_listing_df,
                    filtered_raw,
                    order_col=order_col,
                    item_col=pl_item_col,
                    qty_col=qty_sum_col,
                    sku_col=pl_sku_col,
                    title=f"📋 Picking List — {selected_listing_outlet}",
                    sheet_name=f"{selected_listing_outlet} Picking List",
                    download_label=f"📥 Download Styled {selected_listing_outlet} Product Listing (Excel)",
                    file_prefix=f"{selected_listing_outlet.lower().replace(' ', '_')}_picking_list",
                    show_heading=True,
                    outlet_name=selected_listing_outlet,
                )

    with tab_global_listing:
        st.markdown("### 📦 Global Product Listing & SKU Aggregator")
        st.caption(
            "Consolidated picking list across all orders and outlets. Groups items and SKUs, "
            "calculates required fulfillment quantities, applies pastel visual grouping, and exports styled Excel."
        )

        c_g_filter, _ = st.columns([2, 2])
        with c_g_filter:
            g_outlet_choices = ["🌐 All Outlets (Global)"] + list(outlet_counts.keys())
            selected_g_outlet = st.selectbox(
                "Filter Scope:",
                g_outlet_choices,
                key="pl_global_outlet_scope",
            )

        g_item_col = mapping["item"]
        g_sku_col = mapping["sku"]
        g_qty_col = mapping["qty"]

        if g_item_col is None:
            st.warning(
                "⚠️ No Item Name column mapped — cannot build the global picking list."
            )
        else:
            g_filtered_df = processed_df.copy()
            if selected_g_outlet != "🌐 All Outlets (Global)":
                g_filtered_df = g_filtered_df[
                    g_filtered_df[target_col_name] == selected_g_outlet
                ]

            if g_qty_col is None or g_qty_col not in g_filtered_df.columns:
                g_filtered_df["_Auto_Qty"] = 1
                effective_qty_col = "_Auto_Qty"
            else:
                effective_qty_col = g_qty_col

            g_merged_df = aggregate_product_listing(
                g_filtered_df,
                item_col=g_item_col,
                qty_col=effective_qty_col,
                sku_col=g_sku_col,
            )

            if g_merged_df.empty:
                st.warning("No records available to aggregate.")
            else:
                _render_picking_list_panel(
                    g_merged_df,
                    g_filtered_df,
                    order_col=order_col,
                    item_col=g_item_col,
                    qty_col=effective_qty_col,
                    sku_col=g_sku_col,
                    title="Global Product Listing",
                    sheet_name="Global Product Listing",
                    download_label="📥 Download Styled Global Product Listing (Excel)",
                    file_prefix="global_product_listing",
                    show_heading=False,
                    outlet_name=selected_g_outlet,
                )

    with tab_pathao:
        st.markdown("### 🚚 Pathao Bulk Upload Consignments")
        st.caption(
            "Auto-generates 15-column Pathao Bulk Upload sheet. Orders with items across multiple outlets are split into separate consignments: "
            "Warehouse & Mirpur dispatch together (default order ID), Cumilla adds ' c', Sylhet adds ' s', and Wari adds ' w'. "
            "Delivery fee (50 Tk inside Dhaka, 90 Tk outside Dhaka) is added to the first dispatch only."
        )

        with st.expander("⚙️ Pathao Consignment Settings", expanded=False):
            pc1, pc2, pc3, pc4 = st.columns(4)
            with pc1:
                store_name_val = st.text_input(
                    "Store Name:", value="DEEN", key="pl_pathao_store_name"
                )
            with pc2:
                in_dhaka_fee = st.number_input(
                    "Inside Dhaka Fee (Tk):", value=50, step=5, key="pl_pathao_in_fee"
                )
            with pc3:
                out_dhaka_fee = st.number_input(
                    "Outside Dhaka Fee (Tk):", value=90, step=5, key="pl_pathao_out_fee"
                )
            with pc4:
                def_weight_val = st.text_input(
                    "Default Weight (kg):", value="0.5", key="pl_pathao_weight"
                )

        pathao_df = generate_pathao_bulk_consignments(
            df=processed_df,
            store_name=store_name_val,
            inside_dhaka_fee=int(in_dhaka_fee),
            outside_dhaka_fee=int(out_dhaka_fee),
            default_weight=def_weight_val,
            order_col=order_col,
            sip_col=sip_col if sip_col else "SIP",
            target_col=target_col_name,
            sku_col=mapping.get("sku"),
            name_col=mapping.get("name"),
            phone_col=mapping.get("phone"),
            address_col=mapping.get("address"),
            city_col=mapping.get("city"),
            cost_col=mapping.get("cost"),
            qty_col=mapping.get("qty"),
            item_col=mapping.get("item"),
        )

        if pathao_df.empty:
            st.warning("No consignments generated.")
        else:
            tot_consignments = len(pathao_df)
            tot_cod = int(
                pd.to_numeric(pathao_df["AmountToCollect(*)"], errors="coerce")
                .fillna(0)
                .sum()
            )
            split_consignments_count = len(
                pathao_df[
                    pathao_df["SpecialInstruction"].str.contains("Split Part", na=False)
                ]
            )
            inside_dhaka_count = sum(
                1
                for _, r in pathao_df.iterrows()
                if is_inside_dhaka(r["RecipientCity(*)"], r["RecipientAddress(*)"])
            )
            outside_dhaka_count = tot_consignments - inside_dhaka_count

            pm1, pm2, pm3, pm4 = st.columns(4)
            pm1.metric("📦 Total Consignments", f"{tot_consignments:,}")
            pm2.metric("🔀 Split Consignments", f"{split_consignments_count:,}")
            pm3.metric("💰 Total Amount to Collect", f"৳{tot_cod:,}")
            pm4.metric(
                "🏙️ Dhaka / Outside",
                f"{inside_dhaka_count} in / {outside_dhaka_count} out",
            )

            st.divider()

            # Filter and search Pathao records
            c_p_filter, c_p_search = st.columns([2, 2])
            with c_p_filter:
                p_outlets = ["All Outlets"] + [
                    o for o in pathao_df["WarehouseOutlet"].dropna().unique() if o
                ]
                selected_p_outlet = st.selectbox(
                    "Filter Consignments by Outlet:",
                    p_outlets,
                    key="pl_pathao_outlet_filter",
                )
            with c_p_search:
                p_search_q = st.text_input(
                    "Search Consignments (ID, Phone, Name):",
                    "",
                    key="pl_pathao_search_q",
                )

            p_display = pathao_df.copy()
            if selected_p_outlet != "All Outlets":
                p_display = p_display[p_display["WarehouseOutlet"] == selected_p_outlet]

            if p_search_q.strip():
                p_display = _vectorized_search(p_display, p_search_q)

            st.caption(
                f"Showing **{len(p_display):,}** of **{len(pathao_df):,}** consignments"
            )
            st.dataframe(p_display, use_container_width=True)

            # Download buttons for Pathao Bulk (Excel and CSV)
            c_d1, c_d2 = st.columns(2)
            with c_d1:
                pathao_excel_bytes = to_excel_bytes(pathao_df, sheet_name="Pathao_Bulk")
                st.download_button(
                    label="Download Pathao Bulk Upload (.xlsx)",
                    icon=":material/download:",
                    data=pathao_excel_bytes,
                    file_name=f"pathao_bulk_upload_{bd_now().strftime('%Y%m%d_%H%M%S')}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    type="primary",
                    use_container_width=True,
                )
            with c_d2:
                pathao_csv_bytes = pathao_df.to_csv(index=False).encode("utf-8-sig")
                st.download_button(
                    label="Download Pathao Bulk Upload (.csv)",
                    icon=":material/download:",
                    data=pathao_csv_bytes,
                    file_name=f"pathao_bulk_upload_{bd_now().strftime('%Y%m%d_%H%M%S')}.csv",
                    mime="text/csv",
                    type="secondary",
                    use_container_width=True,
                )
