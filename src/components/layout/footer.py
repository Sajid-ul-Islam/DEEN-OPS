import base64
import os

import streamlit as st


@st.cache_data(show_spinner=False)
def _load_footer_logo_b64(path: str, mtime: float) -> str:
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode()


def render_footer():
    """Renders a persistent semantic branding footer with cached logo."""
    logo_src = "https://logo.clearbit.com/deencommerce.com"
    try:
        logo_jpg = os.path.join("assets", "deen_logo.jpg")
        if os.path.exists(logo_jpg):
            b64 = _load_footer_logo_b64(logo_jpg, os.path.getmtime(logo_jpg))
            logo_src = f"data:image/jpeg;base64,{b64}"
    except OSError:
        pass

    st.markdown(
        f"""
            <footer class="hub-footer" role="contentinfo">
                <div class="footer-inner" style="width:100%; text-align:center;">
                    <span>&copy; 2026 <a href="https://github.com/saajiidi" target="_blank" rel="noopener noreferrer">Sajid Islam</a>. All rights reserved.</span>
                    <span class="footer-separator" aria-hidden="true" style="margin:0 12px; opacity:0.65;">|</span>
                    <a href="https://deencommerce.com/" target="_blank" rel="noopener noreferrer" style="text-decoration:none;">
                        <b>Powered by </b>
                        <img src="{logo_src}" width="20" alt="DEEN Commerce Logo" class="deen-logo-small" onerror="this.style.display='none'" style="margin:0 4px;">
                        <b>DEEN Commerce Ltd.</b>
                    </a>
                </div>
            </footer>
        """,
        unsafe_allow_html=True,
    )
