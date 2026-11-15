"""Comprehensive tests for the Atlassian Data Visualization Skill and its Python components.

Validates:
1. Agent Skills specification compliance for .agents/skills/visualization/SKILL.md.
2. Preamble style definitions, helper functions, and layout generators.
3. Execution and compliance of all 22+ chart patterns in references/chart-patterns.md.
4. Python module `src.components.ui.visualization_theme`.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any
import numpy as np
import pandas as pd
import plotly
import plotly.graph_objects as go
from plotly.basedatatypes import BaseFigure
import pytest
import yaml

from src.components.ui.visualization_theme import (
    BODY_SIZE,
    CHART_HEIGHT,
    CHART_WIDTH,
    COLOUR_BACKGROUND,
    COLOUR_HIGHLIGHT,
    COLOUR_MUTED,
    COLOUR_NEGATIVE,
    COLOUR_POSITIVE,
    COLOUR_TOTAL,
    COLOUR_WARNING,
    FONT_FAMILY,
    add_created_at_annotation as module_add_created_at_annotation,
    apply_visualization_theme,
    chart_colours as module_chart_colours,
    get_layout as module_get_layout,
    hex_to_rgba as module_hex_to_rgba,
    series_colours as module_series_colours,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = REPO_ROOT / ".agents" / "skills" / "visualization"
SKILL_MD = SKILL_DIR / "SKILL.md"
PATTERNS_MD = SKILL_DIR / "references" / "chart-patterns.md"

ALLOWED_FRONTMATTER_FIELDS = {
    "name",
    "description",
    "license",
    "compatibility",
    "metadata",
    "allowed-tools",
}

CODE_BLOCK = re.compile(r"^```python\n(.*?)^```", re.S | re.M)
HEADING = re.compile(r"^#{2,3} (.+)$", re.M)

PLOTLY_DEFAULT_COLOURS = {c.lower() for c in plotly.colors.qualitative.Plotly}
RNG = np.random.default_rng(42)


def split_frontmatter(text: str) -> tuple[str, str]:
    """Return (frontmatter_yaml, body) from a Markdown file that starts with a '---' block."""
    match = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    if not match:
        raise ValueError("SKILL.md does not start with a '---' YAML frontmatter block")
    return match.group(1), match.group(2)


def get_preamble_code() -> str:
    """The style preamble: the first Python block in SKILL.md that defines get_layout."""
    for block in CODE_BLOCK.findall(SKILL_MD.read_text(encoding="utf-8")):
        if "def get_layout" in block:
            return block
    raise ValueError("No preamble (def get_layout) found in SKILL.md")


def get_pattern_blocks() -> dict[str, str]:
    """Every Python block in chart-patterns.md, keyed by the nearest heading above it."""
    text = PATTERNS_MD.read_text(encoding="utf-8")
    headings = [(m.start(), m.group(1).strip()) for m in HEADING.finditer(text)]
    blocks = {}
    for match in CODE_BLOCK.finditer(text):
        heading = [title for pos, title in headings if pos < match.start()][-1]
        blocks[heading] = match.group(1)
    return blocks


def _days(n: int = 6) -> pd.DatetimeIndex:
    return pd.date_range("2024-01-01", periods=n, freq="MS")


def _series_over_time() -> pd.DataFrame:
    days = _days()
    return pd.DataFrame(
        {
            "day": np.tile(days.strftime("%Y-%m-%d"), 3),
            "series_col": np.repeat(["North", "South", "West"], len(days)),
            "value_col": RNG.uniform(10, 100, 3 * len(days)).round(1),
        }
    )


def _categories(n: int = 5) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "category_col": [f"Cat {i}" for i in range(n)],
            "value_col": RNG.uniform(10, 100, n).round(1),
        }
    )


def _hierarchy() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "id_col": ["A", "A/x", "A/y", "B"],
            "label_col": ["A", "x", "y", "B"],
            "parent_col": ["", "A", "A", ""],
            "value_col": [30, 10, 20, 15],
        }
    )


SAMPLE_DATA: dict[str, Any] = {
    "1. Bar Chart": lambda: {"df": _categories()},
    "2. Line Chart": lambda: {"df": _series_over_time()},
    "Event annotation (optional add-on)": lambda: {},
    "3. Scatter Plot": lambda: {
        "df": pd.DataFrame(
            {
                "x_col": RNG.uniform(0, 10, 50),
                "y_col": RNG.uniform(0, 10, 50),
            }
        )
    },
    "4. Heatmap": lambda: {
        "df": pd.DataFrame(
            {
                "row_col": np.repeat(["r1", "r2", "r3"], 4),
                "col_col": np.tile(["c1", "c2", "c3", "c4"], 3),
                "value_col": RNG.uniform(0, 1, 12),
            }
        )
    },
    "5. Area Chart": lambda: {"df": _series_over_time()},
    "6. Stacked Bar Chart": lambda: {
        "df": pd.DataFrame(
            {
                "category_col": np.tile(["Q1", "Q2", "Q3"], 2),
                "series_col": np.repeat(["Online", "Retail"], 3),
                "value_col": RNG.uniform(10, 50, 6),
            }
        )
    },
    "7. Bar + Line Combo": lambda: {
        "df": pd.DataFrame(
            {
                "category_col": ["Jan", "Feb", "Mar", "Apr"],
                "bar_value": [120, 135, 150, 160],
                "line_value": [0.42, 0.45, 0.41, 0.48],
            }
        )
    },
    "8. Pie Chart": lambda: {"df": _categories(4)},
    "9. Histogram": lambda: {
        "df": pd.DataFrame({"value_col": RNG.normal(50, 10, 200)})
    },
    "10. Boxplot": lambda: {
        "df": pd.DataFrame(
            {
                "category_col": np.repeat(["A", "B", "C"], 40),
                "value_col": RNG.normal(50, 10, 120),
            }
        )
    },
    "11. Bubble Chart": lambda: {
        "df": pd.DataFrame(
            {
                "x_col": RNG.uniform(0, 10, 20),
                "y_col": RNG.uniform(0, 10, 20),
                "size_col": RNG.uniform(1, 100, 20),
            }
        )
    },
    "12. Violin Plot": lambda: {
        "df": pd.DataFrame(
            {
                "category_col": np.repeat(["A", "B", "C"], 40),
                "value_col": RNG.normal(50, 10, 120),
            }
        )
    },
    "13. Funnel Chart": lambda: {
        "df": pd.DataFrame(
            {
                "stage_col": ["Visit", "Sign up", "Activate", "Pay"],
                "value_col": [1000, 420, 210, 80],
            }
        )
    },
    "Colour overflow": lambda: {
        "df": pd.DataFrame({"series_col": [f"Series {c}" for c in "ABCDEFGHI"]})
    },
    "14. Waterfall Chart": lambda: {
        "df": pd.DataFrame(
            {
                "label_col": ["Start", "Sales", "Refunds", "End"],
                "value_col": [100, 40, -15, 0],
                "measure_col": ["absolute", "relative", "relative", "total"],
            }
        )
    },
    "15. Sankey Diagram": lambda: {
        "df": pd.DataFrame(
            {
                "source_col": ["Trial", "Trial", "Paid", "Paid"],
                "target_col": ["Paid", "Churned", "Renewed", "Cancelled"],
                "value_col": [40, 60, 30, 10],
            }
        )
    },
    "16. Treemap": lambda: {"df": _hierarchy()},
    "17. Sunburst": lambda: {"df": _hierarchy()},
    "18. Indicator / KPI Tile": lambda: {
        "current_value": 1250,
        "previous_value": 1100,
    },
    "KPI grid (multiple indicators)": lambda: {
        "metrics": [
            {"title": "Users", "value": 1250, "previous": 1100},
            {
                "title": "Revenue",
                "value": 52.3,
                "previous": 55.0,
                "format": ".1f",
                "suffix": "k",
            },
        ]
    },
    "19. Horizontal Bar (Ranked)": lambda: {
        "df": pd.DataFrame(
            {
                "label_col": [f"Item {i}" for i in range(8)],
                "value_col": RNG.uniform(10, 100, 8),
            }
        )
    },
    "20. Dumbbell Chart": lambda: {
        "df": pd.DataFrame(
            {
                "label_col": ["A", "B", "C", "D"],
                "before_col": [10, 20, 30, 40],
                "after_col": [15, 18, 38, 41],
            }
        )
    },
    "21. Radar / Spider Chart": lambda: {
        "df": pd.DataFrame(
            {
                "series_col": np.repeat(["Team A", "Team B"], 5),
                "dimension_col": np.tile(
                    ["Speed", "Quality", "Cost", "Scope", "Risk"], 2
                ),
                "value_col": RNG.uniform(20, 90, 10),
            }
        )
    },
    "22. Cohort Retention Heatmap": lambda: {
        "df": pd.DataFrame(
            [
                [100, 62.5, 48.1, 40.0],
                [100, 58.3, 45.2, np.nan],
                [100, 65.0, np.nan, np.nan],
            ],
            index=["2024-01", "2024-02", "2024-03"],
            columns=[0, 1, 2, 3],
        )
    },
    "Semantic colour conventions": lambda: {},
}

NON_CHART_BLOCKS = {
    "Event annotation (optional add-on)",
    "Colour overflow",
    "Semantic colour conventions",
}


@pytest.fixture(autouse=True)
def suppress_fig_show(monkeypatch):
    """Ensure fig.show() does not launch a browser during test execution."""
    monkeypatch.setattr(BaseFigure, "show", lambda self, *args, **kwargs: None)


# ---------------------------------------------------------------------------
# Frontmatter Specification Tests
# ---------------------------------------------------------------------------


def test_frontmatter_specification():
    """Verify that SKILL.md adheres to the Agent Skills standard specification."""
    assert SKILL_MD.exists(), "SKILL.md must exist in .agents/skills/visualization"
    raw_fm, _ = split_frontmatter(SKILL_MD.read_text(encoding="utf-8"))
    data = yaml.safe_load(raw_fm)

    assert isinstance(data, dict), "Frontmatter must parse into a YAML dict"
    extra_fields = set(data) - ALLOWED_FRONTMATTER_FIELDS
    assert not extra_fields, f"Frontmatter contains non-spec fields: {extra_fields}"

    # Name check
    name = data.get("name")
    assert isinstance(name, str) and 1 <= len(name) <= 64
    assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name), f"Invalid skill name: {name}"
    assert name == SKILL_DIR.name, "Skill name must match directory name"

    # Description check
    desc = data.get("description")
    assert isinstance(desc, str) and desc.strip()
    assert len(desc) <= 1024, "Description exceeds 1024 character limit"

    # Metadata check
    metadata = data.get("metadata", {})
    assert isinstance(metadata, dict)
    for k, v in metadata.items():
        assert isinstance(k, str) and isinstance(v, (str, int, float))


# ---------------------------------------------------------------------------
# Preamble Code Execution Tests
# ---------------------------------------------------------------------------


def test_preamble_execution_and_helpers():
    """Verify preamble executes in clean namespace and exports required helpers."""
    code = get_preamble_code()
    ns: dict[str, Any] = {}
    exec(code, ns)

    assert "chart_colours" in ns and len(ns["chart_colours"]) == 7
    assert ns["COLOUR_POSITIVE"] == "#2E92A2"
    assert ns["COLOUR_NEGATIVE"] == "#D85A44"
    assert ns["FONT_FAMILY"] == "Helvetica Neue, Helvetica, Arial, sans-serif"

    # Test series_colours
    sc = ns["series_colours"](10)
    assert len(sc) == 10
    assert sc[0] == ns["chart_colours"][0]
    assert sc[7] == ns["chart_colours"][0]  # cycled

    # Test hex_to_rgba
    rgba = ns["hex_to_rgba"]("#2E92A2", 0.5)
    assert rgba == "rgba(46, 146, 162, 0.5)"

    # Test get_layout
    layout = ns["get_layout"](title=dict(text="Test Title"))
    assert layout.font.family == ns["FONT_FAMILY"]
    assert list(layout.colorway) == ns["chart_colours"]
    assert layout.title.text == "Test Title"

    # Test add_created_at_annotation
    fig = go.Figure(layout=layout)
    ns["add_created_at_annotation"](fig)
    assert len(fig.layout.annotations) == 1
    assert fig.layout.annotations[0].text.startswith("Chart created:")


# ---------------------------------------------------------------------------
# Chart Patterns Execution Tests
# ---------------------------------------------------------------------------


def test_all_patterns_have_sample_data():
    """Verify that all code blocks in chart-patterns.md have test coverage."""
    blocks = get_pattern_blocks()
    missing_data = set(blocks) - set(SAMPLE_DATA)
    assert not missing_data, f"Blocks missing sample data: {missing_data}"


def test_patterns_run_and_follow_standards():
    """Execute each pattern and assert strict styling compliance."""
    preamble = get_preamble_code()
    blocks = get_pattern_blocks()

    for heading, code in blocks.items():
        assert "def get_layout" not in code, f"Pattern '{heading}' re-embeds preamble"

        ns: dict[str, Any] = {}
        exec(preamble, ns)
        sample_gen = SAMPLE_DATA[heading]
        ns.update(sample_gen())

        # Execute pattern
        exec(code, ns)

        if heading in NON_CHART_BLOCKS:
            continue

        fig = ns.get("fig")
        assert isinstance(fig, go.Figure), (
            f"Pattern '{heading}' did not define 'fig' as go.Figure"
        )
        assert len(fig.data) >= 1, f"Pattern '{heading}' has no data traces"

        # Check font and colorway
        assert fig.layout.font.family == ns["FONT_FAMILY"], (
            f"Pattern '{heading}' font mismatch"
        )
        assert list(fig.layout.colorway) == ns["chart_colours"], (
            f"Pattern '{heading}' colorway mismatch"
        )

        # Check created-at annotation
        has_annotation = any(
            (a.text or "").startswith("Chart created:") for a in fig.layout.annotations
        )
        assert has_annotation, (
            f"Pattern '{heading}' is missing 'Chart created:' annotation"
        )

        # Verify no default plotly qualitative colors leaked
        fig_dict = json.loads(fig.to_json())
        fig_dict["layout"].pop("template", None)
        fig_json = json.dumps(fig_dict).lower()
        leaked = {c for c in PLOTLY_DEFAULT_COLOURS if c in fig_json}
        assert not leaked, f"Pattern '{heading}' leaked default Plotly colors: {leaked}"


# ---------------------------------------------------------------------------
# Python Module `src.components.ui.visualization_theme` Tests
# ---------------------------------------------------------------------------


def test_python_module_theme_and_helpers():
    """Verify that the DEEN-OPS Python module matches the skill standard."""
    assert len(module_chart_colours) == 7
    assert module_chart_colours[0] == "#2E92A2"
    assert COLOUR_POSITIVE == "#2E92A2"
    assert COLOUR_NEGATIVE == "#D85A44"
    assert COLOUR_TOTAL == "#444444"
    assert COLOUR_WARNING == "#FFB651"
    assert COLOUR_HIGHLIGHT == "#AA3F5D"
    assert COLOUR_MUTED == "#A0A0A0"
    assert COLOUR_BACKGROUND == "white"
    assert FONT_FAMILY == "Helvetica Neue, Helvetica, Arial, sans-serif"
    assert CHART_WIDTH == 700
    assert CHART_HEIGHT == 400
    assert BODY_SIZE == 14

    # Test helpers
    assert len(module_series_colours(10)) == 10
    assert module_hex_to_rgba("#2E92A2", 0.5) == "rgba(46, 146, 162, 0.5)"

    # Test get_layout
    layout = module_get_layout(title=dict(text="Module Test"))
    assert layout.font.family == FONT_FAMILY
    assert list(layout.colorway) == module_chart_colours
    assert layout.title.text == "Module Test"

    # Test apply_visualization_theme
    raw_fig = go.Figure(data=[go.Bar(x=["A", "B"], y=[10, 20])])
    themed_fig = apply_visualization_theme(raw_fig)
    assert themed_fig.layout.font.family == FONT_FAMILY
    assert list(themed_fig.layout.colorway) == module_chart_colours
    assert any(
        (a.text or "").startswith("Chart created:")
        for a in themed_fig.layout.annotations
    )

    # Test module_add_created_at_annotation
    annotated = module_add_created_at_annotation(go.Figure())
    assert any(
        (a.text or "").startswith("Chart created:")
        for a in annotated.layout.annotations
    )
