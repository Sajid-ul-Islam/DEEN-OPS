"""Plotly data visualization standard based on Atlassian Labs data-visualization-skill.

Generates clean, publication-quality Plotly charts with a consistent color palette,
a single editable style preamble, and a creation date annotation.
"""

from __future__ import annotations

from typing import Any
import plotly.graph_objects as go

from src.config.constants import bd_now

# =============================================================================
# STYLE SETTINGS: Atlassian / MoMAColors "Lupi" palette
# =============================================================================

# Palette: "Lupi" from the MoMAColors R package (MIT)
chart_colours = [
    "#2E92A2",
    "#FFB651",
    "#AA3F5D",
    "#98A54F",
    "#D85A44",
    "#61BEA4",
    "#DAA5AC",
]

# Semantic colours
COLOUR_POSITIVE = "#2E92A2"
COLOUR_NEGATIVE = "#D85A44"
COLOUR_TOTAL = "#444444"
COLOUR_WARNING = "#FFB651"
COLOUR_HIGHLIGHT = "#AA3F5D"
COLOUR_MUTED = "#A0A0A0"  # de-emphasised series, connectors, reference lines

# Text, grid and background
COLOUR_TEXT = "#222222"
COLOUR_GRID = "lightgray"
COLOUR_BACKGROUND = "white"
FONT_FAMILY = "Helvetica Neue, Helvetica, Arial, sans-serif"

# Continuous colour scales (heatmaps)
SEQUENTIAL_SCALE = [[0.0, "#E9F7F4"], [0.5, "#61BEA4"], [1.0, "#1B5E6B"]]
DIVERGING_SCALE = [[0.0, "#D85A44"], [0.5, "#F7F7F7"], [1.0, "#2E92A2"]]

# Default chart size (pixels) and font sizes
CHART_WIDTH = 700
CHART_HEIGHT = 400
TITLE_SIZE = 24
BODY_SIZE = 14


# =============================================================================
# Helpers
# =============================================================================


def series_colours(n: int) -> list[str]:
    """Return n colours from chart_colours, cycling if n exceeds the palette length."""
    return [chart_colours[i % len(chart_colours)] for i in range(n)]


def hex_to_rgba(hex_colour: str, alpha: float) -> str:
    """Convert '#RRGGBB' to an 'rgba(r, g, b, alpha)' string for translucent fills."""
    r, g, b = (int(hex_colour[i : i + 2], 16) for i in (1, 3, 5))
    return f"rgba({r}, {g}, {b}, {alpha})"


def get_layout(**kwargs: Any) -> go.Layout:
    """Return a styled Plotly layout. Pass any go.Layout kwargs to override defaults."""
    defaults = dict(
        colorway=chart_colours,
        autosize=False,
        width=CHART_WIDTH,
        height=CHART_HEIGHT,
        font=dict(family=FONT_FAMILY, size=BODY_SIZE, color=COLOUR_TEXT),
        title=dict(x=0.5, font={"size": TITLE_SIZE}),
        xaxis=dict(
            showgrid=False,
            gridcolor=COLOUR_GRID,
            showline=True,
            linecolor="black",
            automargin=True,
        ),
        yaxis=dict(
            showgrid=True,
            gridcolor=COLOUR_GRID,
            showline=True,
            linecolor="black",
            automargin=True,
        ),
        legend=dict(x=1, y=1, bgcolor="rgba(255, 255, 255, 0.95)"),
        margin=dict(l=50, r=50, b=50, t=50, pad=1),
        showlegend=True,
        paper_bgcolor=COLOUR_BACKGROUND,
        plot_bgcolor=COLOUR_BACKGROUND,
        hoverlabel=dict(
            font=dict(family=FONT_FAMILY, size=12, color=COLOUR_TEXT),
            bgcolor="white",
            bordercolor=COLOUR_TEXT,
        ),
    )
    layout = go.Layout(**defaults)
    layout.update(**kwargs)
    return layout


def add_created_at_annotation(
    fig: go.Figure, *, offset_px: int = 65, bottom_margin_px: int = 100
) -> go.Figure:
    """Add a 'Chart created: YYYY-MM-DD' annotation to the bottom-right of the chart."""
    chart_created_at_str = bd_now().strftime("%Y-%m-%d")
    current_b = fig.layout.margin.b if fig.layout.margin else 0
    fig.update_layout(margin=dict(b=max(current_b or 0, bottom_margin_px)))
    fig.add_annotation(
        text=f"Chart created: {chart_created_at_str}",
        xref="paper",
        yref="paper",
        x=1,
        y=0,
        yshift=-offset_px,
        xanchor="right",
        yanchor="top",
        showarrow=False,
        font=dict(size=12),
    )
    return fig


def apply_visualization_theme(fig: go.Figure) -> go.Figure:
    """Restyle an existing Plotly figure with the publication-quality visualization standard."""
    fig.update_layout(
        colorway=chart_colours,
        font=dict(family=FONT_FAMILY, size=BODY_SIZE, color=COLOUR_TEXT),
        paper_bgcolor=COLOUR_BACKGROUND,
        plot_bgcolor=COLOUR_BACKGROUND,
    )
    add_created_at_annotation(fig)
    return fig
