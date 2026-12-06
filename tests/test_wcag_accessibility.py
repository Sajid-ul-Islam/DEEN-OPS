"""WCAG 2.2 AA Core Standards & UI/UX regression tests.

Verifies:
- SC 1.4.3 / SC 1.4.11: Semantic dark/light color token contrast ratios (>= 4.5:1 text, >= 3:1 focus/UI).
- SC 2.4.7 / SC 2.4.11 / SC 2.4.13: High-contrast :focus-visible rings and scroll-padding/margin so
  keyboard focus is never obscured by the fixed footer or mobile bottom navbar.
- SC 2.5.8: Minimum target size floor (>= 24px general, >= 40px pills/tabs, >= 44px mobile nav).
- SC 2.3.3: Reduced-motion media query disables decorative animations.
- SC 1.1.1 / SC 1.3.1 / SC 3.3.8: Semantic landmarks, alt text, rel="noopener noreferrer",
  autocomplete on auth inputs, and zero transition:all bloat regressions.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS_PATH = ROOT / "assets" / "styles.css"


def _hex_to_rgb(hex_color: str) -> tuple[float, float, float]:
    h = hex_color.lstrip("#")
    return tuple(int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))


def _relative_luminance(hex_color: str) -> float:
    def _lin(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (_lin(c) for c in _hex_to_rgb(hex_color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast_ratio(fg: str, bg: str) -> float:
    l1 = _relative_luminance(fg)
    l2 = _relative_luminance(bg)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def test_wcag22_focus_visible_and_not_obscured():
    """WCAG 2.2 SC 2.4.7, 2.4.11, 2.4.13: visible focus ring + scroll clearance."""
    css = CSS_PATH.read_text(encoding="utf-8")
    assert ":focus-visible" in css
    assert "var(--focus-ring" in css
    assert "scroll-padding-bottom:" in css
    assert "scroll-margin-bottom:" in css


def test_wcag22_target_size_minimum_and_reduced_motion():
    """WCAG 2.2 SC 2.5.8 target size floor + SC 2.3.3 reduced motion."""
    css = CSS_PATH.read_text(encoding="utf-8")
    assert "min-height: 24px;" in css
    assert "min-width: 24px;" in css
    assert "min-height: 44px !important;" in css
    assert "@media (prefers-reduced-motion: reduce)" in css


def test_wcag22_semantic_token_contrast_ratios():
    """WCAG 2.2 SC 1.4.3 (>= 4.5:1 text) and SC 1.4.11 (>= 3:1 focus ring) in dark and light themes."""
    dark_pairs = [
        ("#e2e8f0", "#0b0f19", 4.5),  # primary text on dark canvas
        ("#94a3b8", "#0b0f19", 4.5),  # secondary text on dark canvas
        ("#34d399", "#0b0f19", 4.5),  # emerald accent text on dark canvas
        ("#38bdf8", "#0b0f19", 3.0),  # focus ring on dark canvas
        ("#e2e8f0", "#131926", 4.5),  # primary text on dark card surface
    ]
    light_pairs = [
        ("#0f172a", "#ffffff", 4.5),  # primary text on light surface
        ("#475569", "#ffffff", 4.5),  # secondary text on light surface
        ("#047857", "#ffffff", 4.5),  # emerald accent text on light surface
        ("#047857", "#ecfdf5", 4.5),  # active nav text on emerald tint
        ("#0369a1", "#ffffff", 3.0),  # focus ring on light surface
    ]
    for fg, bg, minimum in dark_pairs + light_pairs:
        ratio = _contrast_ratio(fg, bg)
        assert ratio >= minimum, (
            f"Contrast {fg} on {bg} is {ratio:.2f}:1 (< {minimum}:1)"
        )


def test_css_has_no_transition_all_or_will_change_all():
    """Ensure transition: all and will-change: all never regress into assets/styles.css."""
    css = CSS_PATH.read_text(encoding="utf-8")
    assert not re.search(r"transition\s*:\s*all\b", css)
    assert not re.search(r"will-change\s*:\s*all\b", css)
    assert "-webkit-font-smoothing: antialiased;" in css
    assert "text-wrap: balance;" in css


def test_components_follow_wcag22_semantics_and_theme_adaptivity():
    """Check landmarks, alt text, autocomplete, rel attributes, and dark-mode safe classes."""
    header_src = (ROOT / "src/components/layout/header.py").read_text(encoding="utf-8")
    assert 'role="banner"' in header_src
    assert 'aria-labelledby=":r9:"' not in header_src
    assert 'role="status" aria-live="polite"' in header_src
    assert 'alt=""' in header_src

    footer_src = (ROOT / "src/components/layout/footer.py").read_text(encoding="utf-8")
    assert '<footer class="hub-footer" role="contentinfo">' in footer_src
    assert 'rel="noopener noreferrer"' in footer_src
    assert 'alt="DEEN Commerce Logo"' in footer_src

    login_src = (ROOT / "src/components/auth/login_view.py").read_text(encoding="utf-8")
    assert 'autocomplete="username"' in login_src
    assert 'autocomplete="current-password"' in login_src
    assert 'alt="DEEN-OPS Logo"' in login_src
    assert "var(--bg-surface" in login_src

    timeline_src = (ROOT / "src/components/dashboard/timeline_7d_bar.py").read_text(
        encoding="utf-8"
    )
    assert "timeline-7d-card" in timeline_src
    assert 'aria-current="date"' in timeline_src
    assert 'bg = "#eff6ff" if is_active else "#ffffff"' not in timeline_src

    briefing_src = (
        ROOT / "src/components/dashboard/executive_briefing_card.py"
    ).read_text(encoding="utf-8")
    assert "briefing-chip--revenue" in briefing_src
    assert "#f0fdf4" not in briefing_src
