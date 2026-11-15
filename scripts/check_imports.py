"""Validate that all src/ modules can be imported without errors."""

import importlib
import os
import sys

# Add project root to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

MODULES = [
    "src.config.settings",
    "src.config.ui_config",
    "src.config.constants",
    "src.utils.text",
    "src.utils.product",
    "src.utils.file_io",
    "src.utils.logging",
    "src.utils.snapshots",
    "src.state.persistence",
    "src.processing.column_detection",
    "src.processing.data_processing",
    "src.processing.orders",
    "src.processing.orders.date_utils",
    "src.processing.orders.status_filters",
    "src.processing.orders.data_aggregators",
    "src.processing.orders.briefing_builder",
    "src.processing.orders.product_aggregator",
    "src.processing.forecasting",
    "src.processing.delivery_parser",
    "src.processing.sip_outlet_processor",
    "src.services.pathao.client",
    "src.services.pathao.orders",
    "src.services.pathao.dispatch_ledger",
    "src.services.woocommerce.client",
    "src.utils.safe_ops",
    "src.utils.display",
    "src.components.ui.clipboard",
    "src.components.custom",
    "src.components.custom.chip_filter",
    "src.components.custom.spark_metric",
    "src.components.ui.styles",
    "src.components.layout.header",
    "src.components.layout.footer",
    "src.components.ui.clock",
    "src.components.ui.bike_animation",
    "src.components.ui.widgets",
    "src.components.ui.calendar_slots",
    "src.components.ui.dataframe_search",
    "src.components.ui.ui_components",
    "src.components.ui.mobile_navbar",
    "src.components.dashboard.svg",
    "src.components.react_kpi",
    "src.pages.live_dashboard",
    "src.pages.sales_ingestion",
    "src.pages.delivery_parser",
    "src.pages.return_analytics",
    "src.components.dashboard.dashboard_metrics",
    "src.components.dashboard.dashboard_charts",
    "src.components.dashboard.dashboard_filters",
    "src.components.dashboard.dashboard_output",
    "src.processing.market_basket",
    "src.components.dashboard.market_basket_view",
    "src.pages.product_listing",
    "src.processing.categorization",
    "src.services.exports.excel_exporter",
    "src.utils.customer_registry",
    "src.utils.http",
    "src.utils.metric_history",
    "src.utils.customer_db",
    "src.services.courier.base",
    "src.services.courier.steadfast",
    "src.services.courier",
    "src.processing.return_processor",
    "src.utils.notifications",
    "src.processing.selects_analytics",
    "src.components.dashboard.selects_analysis_view",
    "src.components.dashboard.dispatch_export_view",
    "src.services.woocommerce.cogs_service",
    "src.services.auth.wordpress_auth",
    "src.services.auth",
    "src.components.auth.login_view",
    "src.components.auth",
    "src.processing.stock_analytics",
    "src.services.woocommerce.stock_service",
    "src.components.dashboard.outlet_stock_view",
    "src.components.ui.visualization_theme",
    "src.utils.agent_skills",
]


def main():
    ok = 0
    fail = 0
    errors = []

    for mod in MODULES:
        try:
            importlib.import_module(mod)
            print(f"  OK  {mod}")
            ok += 1
        except Exception as e:
            print(f"  FAIL  {mod}: {e}")
            errors.append((mod, str(e)))
            fail += 1

    print(f"\n{'=' * 50}")
    print(f"Import verification: {ok} passed, {fail} failed")
    if errors:
        print("\nFailed modules:")
        for mod, err in errors:
            print(f"  - {mod}: {err}")
        sys.exit(1)
    else:
        print("All modules imported successfully.")


if __name__ == "__main__":
    main()
