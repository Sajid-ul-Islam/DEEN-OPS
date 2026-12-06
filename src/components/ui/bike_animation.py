import base64
import os

import streamlit as st

from src.config.constants import PROJECT_ROOT


@st.cache_data(show_spinner=False)
def _load_bike_b64(path: str, mtime: float) -> str:
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def render_bike_animation():
    """
    Renders a full-screen right-to-left overlay animation of a delivery bike.
    This is extracted to a separate file to ensure it can be maintained easily.
    """
    # Load local bike image (cached by mtime to avoid disk reads on reruns)
    bike_uri = "https://cdn-icons-png.flaticon.com/512/2830/2830305.png"  # fallback

    bike_path = os.path.join(PROJECT_ROOT, "assets", "bike.png")

    if os.path.exists(bike_path):
        encoded = _load_bike_b64(bike_path, os.path.getmtime(bike_path))
        bike_uri = f"data:image/png;base64,{encoded}"

    st.markdown(
        f"""
    <div class="full-screen-bike" aria-hidden="true">
        <img src="{bike_uri}" alt="" class="bike-img">
        <div class="smoke-trail">
            <div class="smoke"></div>
            <div class="smoke"></div>
            <div class="smoke"></div>
        </div>
    </div>
    """,
        unsafe_allow_html=True,
    )
