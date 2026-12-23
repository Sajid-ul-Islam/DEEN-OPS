"""WordPress / WooCommerce login gate UI component.

Provides an enterprise-styled, responsive authentication screen allowing
administrators and shop managers to log in using WordPress credentials,
WordPress Application Passwords, or WooCommerce API credentials.
"""

from __future__ import annotations

import base64
import os
import streamlit as st

from src.components.ui.styles import inject_base_styles
from src.config.settings import get_secret_section
from src.services.auth.wordpress_auth import (
    authenticate_wordpress_user,
    create_session_token,
    is_user_authenticated,
)


@st.cache_data(show_spinner=False)
def _load_logo_b64(path: str, mtime: float) -> str:
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def render_login_gate() -> None:
    """Render the full-page WordPress & WooCommerce authentication screen."""
    # If already authenticated, do nothing
    if is_user_authenticated(st.session_state.get("auth_user")):
        return

    inject_base_styles()

    # Theme-aware WCAG 2.2 AA styling for the login card
    st.markdown(
        """
        <style>
        .login-card {
            background: var(--bg-surface, #131926);
            border-radius: 16px;
            padding: 32px 28px;
            box-shadow: var(--card-shadow, 0 10px 25px -5px rgba(0, 0, 0, 0.3));
            border: 1px solid var(--card-border, rgba(255, 255, 255, 0.14));
            max-width: 440px;
            margin: 40px auto 20px auto;
        }
        .login-header {
            text-align: center;
            margin-bottom: 24px;
        }
        .login-logo {
            width: 72px;
            height: 72px;
            border-radius: 14px;
            object-fit: cover;
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.18);
            outline: 1px solid rgba(255, 255, 255, 0.14);
            outline-offset: -1px;
        }
        .login-title {
            font-size: 22px;
            font-weight: 800;
            color: var(--text-main, #f8fafc);
            margin-top: 12px;
            letter-spacing: -0.02em;
            text-wrap: balance;
        }
        .login-sub {
            font-size: 13px;
            color: var(--text-secondary, #94a3b8);
            margin-top: 4px;
            text-wrap: pretty;
        }
        .login-badge {
            display: inline-block;
            background: rgba(16, 185, 129, 0.14);
            color: #34d399;
            font-size: 11px;
            font-weight: 600;
            padding: 4px 12px;
            border-radius: 9999px;
            margin-top: 10px;
            border: 1px solid rgba(52, 211, 153, 0.35);
        }
        html[data-theme="light"] .login-logo,
        html.light .login-logo {
            outline-color: rgba(0, 0, 0, 0.1);
        }
        html[data-theme="light"] .login-badge,
        html.light .login-badge {
            background: #ecfdf5;
            color: #047857;
            border-color: #a7f3d0;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    logo_path = os.path.join("assets", "deen_logo.jpg")
    logo_html = '<div style="font-size: 48px;" aria-hidden="true">🛡️</div>'
    if os.path.exists(logo_path):
        try:
            b64 = _load_logo_b64(logo_path, os.path.getmtime(logo_path))
            logo_html = (
                f'<img src="data:image/jpeg;base64,{b64}" '
                f'alt="DEEN-OPS Logo" class="login-logo">'
            )
        except Exception:
            pass

    _, col_center, _ = st.columns([1, 1.8, 1])

    with col_center:
        st.markdown(
            f"""
            <div class="login-card" role="region" aria-label="DEEN-OPS Terminal Sign In">
                <div class="login-header">
                    {logo_html}
                    <h1 class="login-title">DEEN-OPS Terminal</h1>
                    <div class="login-sub">AI-Assisted Operations &amp; Dispatch Workspace</div>
                    <div class="login-badge">WordPress &amp; WooCommerce Admin</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        with st.form("wp_admin_login_form", clear_on_submit=False):
            username = st.text_input(
                "Username or Email",
                placeholder="e.g. admin or ops@deencommerce.com",
                key="wp_auth_user_input",
                autocomplete="username",
                help="Your WordPress administrator or shop manager username",
            ).strip()

            password = st.text_input(
                "Password",
                type="password",
                placeholder="WordPress account or Application Password",
                key="wp_auth_pass_input",
                autocomplete="current-password",
                help="Your WordPress password or generated Application Password",
            ).strip()

            submitted = st.form_submit_button(
                "Sign In to DEEN-OPS",
                icon=":material/lock_open:",
                type="primary",
                use_container_width=True,
            )

        if submitted:
            if not username or not password:
                st.error("Please enter both username and password.")
            else:
                with st.spinner("Verifying WordPress administrator credentials..."):
                    success, auth_user, msg = authenticate_wordpress_user(
                        username=username,
                        password=password,
                    )

                if success and auth_user:
                    user_dict = auth_user.to_dict()
                    st.session_state["auth_user"] = user_dict
                    token = create_session_token(user_dict)
                    if token:
                        st.session_state["_pending_auth_cookie"] = token
                    st.session_state.pop("_clear_auth_cookie", None)
                    st.toast(f"✅ Welcome, {auth_user.display_name}!")
                    st.success(f"Authenticated as **{auth_user.display_name}**.")
                    st.rerun()
                else:
                    st.error(f"❌ Authentication failed: {msg}")

        # Helpful guidance expander
        with st.expander("Login Instructions & Application Passwords", expanded=False):
            st.markdown(
                """
                **Authentication Options:**
                1. **Standard WordPress Password**: Enter your regular WordPress admin username and password.
                2. **WordPress Application Password** *(Recommended)*:
                   - Log into **WordPress Admin** (`/wp-admin`).
                   - Go to **Users > Profile**.
                   - Scroll down to **Application Passwords**.
                   - Enter `DEEN OPS` as the new name and click **Add New Application Password**.
                   - Use your WordPress username with the generated 24-character code.
                3. **WooCommerce API Key**: You can also use your WooCommerce `Consumer Key` as the username and `Consumer Secret` as the password.
                """
            )

        # Check if Google OIDC is also configured as an alternative
        auth_sec = get_secret_section("auth")
        if (
            auth_sec
            and auth_sec.get("google")
            and hasattr(st, "login")
            and callable(st.login)
        ):
            st.divider()
            st.caption("Or authenticate with company Google workspace:")
            if st.button(
                "Log in with Google", use_container_width=True, type="secondary"
            ):
                st.login()

        from src.config.settings import is_unauthenticated_access_allowed

        if is_unauthenticated_access_allowed():
            st.divider()
            if st.button(
                "Continue as Guest (Development Bypass)",
                icon=":material/developer_mode:",
                use_container_width=True,
                type="secondary",
            ):
                st.session_state["_bypass_auth"] = True
                st.rerun()

    st.stop()
