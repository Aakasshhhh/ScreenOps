"""Modern Incident Operations & Conversational Triage Console for ScreenOps."""

from __future__ import annotations

import base64
import html
import json
import os
import re
from typing import Any

import pandas as pd
import requests
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")
API_BASE = f"{BACKEND_URL}/api/v1"
LOGIN_ID_PATTERN = re.compile(r"^SO-(EMP|TCH|ADM)-\d{4}$")

ROLE_LABELS: dict[str, str] = {
    "employee": "Workspace Member",
    "it_support": "Support Engineer",
    "admin": "System Administrator",
}

st.set_page_config(
    page_title="ScreenOps",
    layout="wide",
    initial_sidebar_state="expanded",
)

BASE_GLOBAL_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@700;800&family=JetBrains+Mono:wght@400;500&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
}

#MainMenu, footer, [data-testid="stDeployButton"], [data-testid="stToolbar"] {
    display: none;
}

header[data-testid="stHeader"] {
    background-color: transparent !important;
}

/* Bold ScreenOps Brand */
.so-brand-wrap {
    display: inline-flex;
    align-items: center;
    gap: 0.7rem;
}

.so-brand-icon {
    width: 36px;
    height: 36px;
    border-radius: 10px;
    background: linear-gradient(135deg, #2563EB 0%, #1D4ED8 100%);
    color: #FFFFFF;
    font-family: 'Plus Jakarta Sans', sans-serif;
    font-weight: 800;
    font-size: 1.15rem;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    box-shadow: 0 4px 12px rgba(37, 99, 235, 0.32);
}

.so-brand-title {
    font-family: 'Plus Jakarta Sans', sans-serif;
    font-size: 1.65rem;
    font-weight: 800;
    letter-spacing: -0.03em;
    line-height: 1.1;
}

/* Soft Status Pills */
.so-pill {
    display: inline-flex;
    align-items: center;
    gap: 0.3rem;
    font-size: 0.76rem;
    font-weight: 600;
    padding: 0.24rem 0.68rem;
    border-radius: 999px;
    margin-right: 0.4rem;
    margin-bottom: 0.35rem;
}

.so-mono {
    font-family: 'JetBrains Mono', Consolas, monospace;
    font-size: 0.8rem;
}
</style>
"""

LOGIN_THEME_CSS = """
<style>
/* Tech Blueprint Grid Background with Dark Foreground Contrast */
.stApp {
    background-color: #E8EEF5 !important;
    background-image:
        radial-gradient(circle at 18% 20%, rgba(37, 99, 235, 0.10) 0%, transparent 42%),
        radial-gradient(circle at 82% 78%, rgba(14, 165, 233, 0.11) 0%, transparent 45%),
        radial-gradient(#94A3B8 1px, transparent 1px),
        linear-gradient(to right, rgba(148, 163, 184, 0.16) 1px, transparent 1px),
        linear-gradient(to bottom, rgba(148, 163, 184, 0.16) 1px, transparent 1px) !important;
    background-size: 100% 100%, 100% 100%, 24px 24px, 96px 96px, 96px 96px !important;
    color: #0F172A !important;
}

section[data-testid="stSidebar"], button[data-testid="collapsedControl"] {
    display: none !important;
}

.block-container {
    padding-top: 3.2rem !important;
    padding-bottom: 2.5rem;
    max-width: 1180px;
}

.so-login-hero {
    text-align: center;
    margin-bottom: 1.25rem;
}

.so-login-hero-caption {
    color: #1E293B;
    font-size: 0.95rem;
    font-weight: 500;
    margin-top: 0.45rem;
}

/* Dark High-Contrast Login Card */
div[data-testid="stForm"] {
    background: linear-gradient(180deg, #0F172A 0%, #162033 100%) !important;
    border: 1px solid #334155 !important;
    border-radius: 16px !important;
    padding: 1.85rem 1.85rem 1.65rem 1.85rem !important;
    box-shadow: 0 20px 45px -12px rgba(15, 23, 42, 0.35), 0 4px 12px rgba(15, 23, 42, 0.15) !important;
}

/* Light Text Inside Dark Login Card */
div[data-testid="stForm"] label,
div[data-testid="stForm"] p,
div[data-testid="stForm"] span {
    color: #F1F5F9 !important;
    font-weight: 500 !important;
}

div[data-testid="stForm"] input {
    background-color: #1E293B !important;
    color: #F8FAFC !important;
    border: 1px solid #475569 !important;
    border-radius: 9px !important;
}

div[data-testid="stForm"] input::placeholder {
    color: #94A3B8 !important;
}

div[data-testid="stForm"] input:focus {
    border-color: #38BDF8 !important;
    box-shadow: 0 0 0 2px rgba(56, 189, 248, 0.25) !important;
}

div[data-testid="stFormSubmitButton"] > button {
    background: linear-gradient(135deg, #2563EB 0%, #1D4ED8 100%) !important;
    color: #FFFFFF !important;
    border: 1px solid #3B82F6 !important;
    border-radius: 9px !important;
    font-weight: 600 !important;
    padding: 0.58rem 1.1rem !important;
    margin-top: 0.35rem !important;
    box-shadow: 0 4px 14px rgba(37, 99, 235, 0.4) !important;
}

div[data-testid="stFormSubmitButton"] > button:hover {
    background: linear-gradient(135deg, #1D4ED8 0%, #1E40AF 100%) !important;
    color: #FFFFFF !important;
}

div[data-testid="stExpander"] {
    background-color: rgba(255, 255, 255, 0.92) !important;
    border: 1px solid #CBD5E1 !important;
    border-radius: 12px !important;
    color: #0F172A !important;
    margin-top: 0.85rem !important;
}

div[data-testid="stExpander"] summary,
div[data-testid="stExpander"] p,
div[data-testid="stExpander"] td,
div[data-testid="stExpander"] th {
    color: #0F172A !important;
}

.so-error-panel {
    background-color: #FEF2F2;
    border: 1px solid #FECACA;
    border-left: 4px solid #DC2626;
    border-radius: 10px;
    padding: 0.85rem 1.05rem;
    margin: 0.6rem 0 1rem 0;
    font-size: 0.86rem;
    color: #991B1B;
}
</style>
"""


def _build_workspace_theme_css(theme: str, is_employee: bool) -> str:
    """Return high-contrast light or dark CSS tokens so text never blends into surfaces."""
    is_dark = theme == "dark"

    if is_dark:
        app_bg = "#0B1120"
        app_bg_img = "radial-gradient(circle at 50% 0%, #162033 0%, #0B1120 72%)"
        surface = "#111827"
        surface_alt = "#1E293B"
        border = "#334155"
        text_primary = "#F8FAFC"
        text_secondary = "#CBD5E1"
        text_muted = "#94A3B8"
        btn_bg = "#1E293B"
        btn_border = "#475569"
        btn_hover_bg = "#263348"
        btn_hover_border = "#60A5FA"
        btn_hover_text = "#93C5FD"
        err_bg = "#2A1215"
        err_border = "#991B1B"
        err_text = "#FCA5A5"
        warn_bg = "#291D0B"
        warn_border = "#B45309"
        warn_text = "#FDE68A"
    else:
        app_bg = "#F1F5F9"
        app_bg_img = "radial-gradient(circle at 50% 0%, #FFFFFF 0%, #F1F5F9 72%)"
        surface = "#FFFFFF"
        surface_alt = "#F8FAFC"
        border = "#CBD5E1"
        text_primary = "#0F172A"
        text_secondary = "#334155"
        text_muted = "#475569"
        btn_bg = "#FFFFFF"
        btn_border = "#CBD5E1"
        btn_hover_bg = "#EFF6FF"
        btn_hover_border = "#2563EB"
        btn_hover_text = "#2563EB"
        err_bg = "#FEF2F2"
        err_border = "#FECACA"
        err_text = "#991B1B"
        warn_bg = "#FFFBEB"
        warn_border = "#FDE68A"
        warn_text = "#78350F"

    sidebar_rule = (
        """
        section[data-testid="stSidebar"], button[data-testid="collapsedControl"] {
            display: none !important;
        }
        .block-container {
            padding-top: 1.75rem !important;
            padding-bottom: 4.5rem !important;
            max-width: 980px !important;
        }
        """
        if is_employee
        else f"""
        section[data-testid="stSidebar"] {{
            background-color: {surface} !important;
            border-right: 1px solid {border} !important;
        }}
        section[data-testid="stSidebar"] .block-container {{
            padding-top: 1.75rem !important;
        }}
        /* Ensure sidebar collapse/expand arrow button stays clearly visible */
        button[data-testid="collapsedControl"],
        [data-testid="stSidebarCollapseButton"] button,
        [data-testid="stExpandSidebarButton"] button {{
            display: inline-flex !important;
            visibility: visible !important;
            opacity: 1 !important;
            background-color: {surface} !important;
            color: {text_primary} !important;
            border: 1px solid {border} !important;
            border-radius: 8px !important;
        }}
        button[data-testid="collapsedControl"] svg,
        [data-testid="stSidebarCollapseButton"] svg,
        [data-testid="stExpandSidebarButton"] svg {{
            fill: {text_primary} !important;
            color: {text_primary} !important;
        }}
        .block-container {{
            padding-top: 2.75rem !important;
            padding-bottom: 3rem !important;
            max-width: 1340px !important;
        }}
        """
    )

    return f"""
    <style>
    .stApp {{
        background-color: {app_bg} !important;
        background-image: {app_bg_img} !important;
        color: {text_primary} !important;
    }}

    {sidebar_rule}

    /* Enforce readable text contrast across Streamlit markdown, labels, captions, and inputs */
    .stApp p, .stApp li, .stApp label, .stApp span, .stApp h1, .stApp h2, .stApp h3, .stApp h4 {{
        color: {text_primary};
    }}

    .stApp [data-testid="stCaptionContainer"] p {{
        color: {text_muted} !important;
    }}

    /* Cards & Drawers */
    .so-card, .so-drawer-card {{
        background-color: {surface} !important;
        border: 1px solid {border} !important;
        border-radius: 14px;
        padding: 1.1rem 1.25rem;
        margin-bottom: 0.9rem;
        color: {text_primary} !important;
        box-shadow: 0 4px 14px rgba(15, 23, 42, 0.06);
    }}

    .so-sidebar-profile {{
        background-color: {surface_alt} !important;
        border: 1px solid {border} !important;
        border-radius: 10px;
        padding: 0.95rem 1rem;
        margin-bottom: 0.85rem;
        color: {text_primary} !important;
    }}

    .so-answer-box {{
        background-color: {surface_alt} !important;
        border: 1px solid {border} !important;
        border-radius: 10px;
        padding: 0.9rem 1.05rem;
        margin: 0.55rem 0 0.75rem 0;
        color: {text_primary} !important;
        font-size: 0.92rem;
        line-height: 1.55;
    }}

    .so-page-title {{
        font-family: 'Plus Jakarta Sans', sans-serif;
        font-size: 1.35rem;
        font-weight: 700;
        color: {text_primary} !important;
        margin-bottom: 0.2rem;
    }}

    .so-page-desc {{
        font-size: 0.88rem;
        color: {text_secondary} !important;
        margin-bottom: 1.1rem;
    }}

    .so-section-label {{
        font-size: 0.78rem;
        font-weight: 600;
        color: {text_muted} !important;
        margin-bottom: 0.45rem;
    }}

    .so-status-row {{
        display: flex;
        align-items: center;
        gap: 0.45rem;
        font-size: 0.78rem;
        font-weight: 500;
        color: {text_secondary} !important;
        margin-top: 0.65rem;
        padding-top: 0.65rem;
        border-top: 1px solid {border};
    }}

    .so-dot-online {{
        width: 8px;
        height: 8px;
        border-radius: 999px;
        background-color: #10B981;
    }}

    .so-dot-offline {{
        width: 8px;
        height: 8px;
        border-radius: 999px;
        background-color: #EF4444;
    }}

    /* Alert Panels */
    .so-error-panel {{
        background-color: {err_bg} !important;
        border: 1px solid {err_border} !important;
        border-left: 4px solid #DC2626 !important;
        border-radius: 10px;
        padding: 0.85rem 1.05rem;
        margin: 0.6rem 0 1rem 0;
        font-size: 0.86rem;
        color: {err_text} !important;
    }}

    .so-warn-panel {{
        background-color: {warn_bg} !important;
        border: 1px solid {warn_border} !important;
        border-left: 4px solid #D97706 !important;
        border-radius: 10px;
        padding: 0.9rem 1.05rem;
        margin: 0.55rem 0 0.85rem 0;
        font-size: 0.88rem;
        color: {warn_text} !important;
    }}

    /* Chat Messages */
    div[data-testid="stChatMessage"] {{
        background-color: {surface} !important;
        border: 1px solid {border} !important;
        border-radius: 16px !important;
        padding: 1.1rem 1.25rem !important;
        margin-bottom: 0.85rem !important;
        color: {text_primary} !important;
    }}

    div[data-testid="stChatMessage"] p,
    div[data-testid="stChatMessage"] li,
    div[data-testid="stChatMessage"] span,
    div[data-testid="stChatMessage"] strong {{
        color: {text_primary} !important;
    }}

    /* File Uploader & Browse Button Fix */
    [data-testid="stFileUploader"] section,
    [data-testid="stFileUploaderDropzone"] {{
        background-color: {surface} !important;
        border: 1px dashed {border} !important;
        border-radius: 12px !important;
        color: {text_primary} !important;
    }}

    [data-testid="stFileUploaderDropzone"] button {{
        background-color: {btn_bg} !important;
        color: {text_primary} !important;
        border: 1px solid {btn_border} !important;
    }}

    [data-testid="stFileUploaderDropzone"] button:hover {{
        background-color: {btn_hover_bg} !important;
        color: {btn_hover_text} !important;
        border-color: {btn_hover_border} !important;
    }}

    [data-testid="stFileUploader"] small,
    [data-testid="stFileUploader"] span,
    [data-testid="stFileUploader"] p {{
        color: {text_secondary} !important;
    }}

    div[data-testid="stChatInput"] {{
        background-color: {surface} !important;
        border: 1px solid {border} !important;
        border-radius: 14px !important;
    }}

    div[data-testid="stChatInput"] textarea {{
        color: {text_primary} !important;
        background-color: {surface} !important;
    }}

    div[data-testid="stChatInput"] textarea::placeholder {{
        color: {text_muted} !important;
    }}

    textarea, input, select {{
        background-color: {surface} !important;
        color: {text_primary} !important;
        border-color: {border} !important;
    }}

    /* Tabs */
    button[data-baseweb="tab"] {{
        font-weight: 600 !important;
        font-size: 0.9rem !important;
        color: {text_secondary} !important;
    }}

    button[data-baseweb="tab"][aria-selected="true"] {{
        color: #2563EB !important;
    }}

    /* Buttons */
    div.stButton > button, div[data-testid="stFormSubmitButton"] > button {{
        border-radius: 10px;
        border: 1px solid {btn_border};
        background-color: {btn_bg};
        color: {text_primary};
        font-weight: 600;
        font-size: 0.84rem;
        padding: 0.44rem 0.9rem;
    }}

    div.stButton > button:hover, div[data-testid="stFormSubmitButton"] > button:hover {{
        border-color: {btn_hover_border};
        color: {btn_hover_text};
        background-color: {btn_hover_bg};
    }}

    div.stButton > button[kind="primary"], div[data-testid="stFormSubmitButton"] > button[kind="primary"] {{
        background-color: #2563EB !important;
        color: #FFFFFF !important;
        border: 1px solid #2563EB !important;
    }}

    div.stButton > button[kind="primary"]:hover, div[data-testid="stFormSubmitButton"] > button[kind="primary"]:hover {{
        background-color: #1D4ED8 !important;
        color: #FFFFFF !important;
    }}

    /* KPI Metrics & Expanders */
    div[data-testid="stMetric"] {{
        background-color: {surface} !important;
        border: 1px solid {border} !important;
        border-radius: 12px;
        padding: 0.9rem 1.05rem;
    }}

    div[data-testid="stMetricLabel"] p {{
        color: {text_muted} !important;
    }}

    div[data-testid="stMetricValue"] div {{
        color: {text_primary} !important;
    }}

    div[data-testid="stExpander"] {{
        background-color: {surface} !important;
        border: 1px solid {border} !important;
        border-radius: 10px !important;
    }}
    </style>
    """


st.markdown(BASE_GLOBAL_CSS, unsafe_allow_html=True)


def _init_session_state() -> None:
    """Ensure expected session state keys exist."""
    defaults: dict[str, Any] = {
        "auth_user": None,
        "last_triage_result": None,
        "login_error": None,
        "ui_theme": "light",
        "emp_account_open": False,
        "emp_history_open": False,
        "emp_chat_messages": [],
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


def _auth_headers() -> dict[str, str]:
    """Build server-verified identity headers from active session."""
    user = st.session_state.get("auth_user")
    if not user:
        return {}
    return {
        "X-User-Id": str(user["user_id"]),
        "X-User-Role": str(user["role"]),
    }


def _parse_api_error(response: requests.Response) -> str:
    """Extract clean human-readable error message from backend JSON response."""
    try:
        payload = response.json()
        err = payload.get("error")
        if isinstance(err, dict):
            return str(err.get("message", response.text))
    except ValueError:
        pass
    return response.text[:240] or f"Request failed (HTTP {response.status_code})."


def _render_error(message: str) -> None:
    """Render a clean inline error notice."""
    safe = html.escape(message)
    st.markdown(f'<div class="so-error-panel">{safe}</div>', unsafe_allow_html=True)


def _pill_style(color_key: str, is_dark: bool = False) -> tuple[str, str, str]:
    """Return (bg_hex, text_hex, border_hex) adapted to light or dark mode."""
    upper = color_key.strip().upper()
    if is_dark:
        if upper in {"AUTO-RESOLVED", "RESOLVED", "ONLINE", "LOW", "EMPLOYEE"}:
            return "#064E3B", "#6EE7B7", "#047857"
        if upper in {"ESCALATED", "MEDIUM", "IT_SUPPORT"}:
            return "#451A03", "#FCD34D", "#B45309"
        if upper in {"CRITICAL", "HIGH", "OFFLINE"}:
            return "#450A0A", "#FCA5A5", "#B91C1C"
        if upper in {"PRIMARY", "INFO"}:
            return "#172554", "#93C5FD", "#1D4ED8"
        return "#1E293B", "#E2E8F0", "#475569"

    if upper in {"AUTO-RESOLVED", "RESOLVED", "ONLINE", "LOW", "EMPLOYEE"}:
        return "#ECFDF5", "#047857", "#A7F3D0"
    if upper in {"ESCALATED", "MEDIUM", "IT_SUPPORT"}:
        return "#FFFBEB", "#B45309", "#FDE68A"
    if upper in {"CRITICAL", "HIGH", "OFFLINE"}:
        return "#FEF2F2", "#B91C1C", "#FECACA"
    if upper in {"PRIMARY", "INFO"}:
        return "#EFF6FF", "#1D4ED8", "#BFDBFE"
    return "#F1F5F9", "#334155", "#CBD5E1"


def _pill_html(label: str, value: str, color_key: str | None = None) -> str:
    """Render a soft rounded pill badge respecting current workspace theme."""
    is_dark = st.session_state.get("ui_theme", "light") == "dark"
    bg, fg, border = _pill_style(color_key if color_key is not None else value, is_dark=is_dark)
    text = f"{label}: {value}" if label else value
    return (
        f'<span class="so-pill" style="background-color:{bg}; color:{fg}; border:1px solid {border};">'
        f"{html.escape(text)}</span>"
    )


def _brand_html(light_text: bool = False) -> str:
    """Render bold ScreenOps brand mark with zero extra subtitles."""
    color = "#F8FAFC" if light_text else "#0F172A"
    return (
        '<div class="so-brand-wrap">'
        '<span class="so-brand-icon">S</span>'
        f'<span class="so-brand-title" style="color:{color};">ScreenOps</span>'
        "</div>"
    )


def _fetch_health() -> tuple[bool, dict[str, Any]]:
    """Query backend health endpoint with short timeout."""
    try:
        resp = requests.get(f"{API_BASE}/health", timeout=3)
        if resp.status_code == 200:
            return True, resp.json()
    except requests.RequestException:
        pass
    return False, {}


def _render_login_view(api_online: bool) -> None:
    """Render textured tech login page with dark high-contrast sign-in card (no theme toggle)."""
    st.markdown(LOGIN_THEME_CSS, unsafe_allow_html=True)

    _, center_col, _ = st.columns([1.15, 1.35, 1.15])
    with center_col:
        st.markdown(
            f'<div class="so-login-hero">'
            f"{_brand_html(light_text=False)}"
            '<div class="so-login-hero-caption">Sign in to diagnose system errors and access verified runbooks</div>'
            "</div>",
            unsafe_allow_html=True,
        )

        if not api_online:
            _render_error(
                f"Backend unreachable at {BACKEND_URL}. Start it with: "
                "uvicorn backend.main:app --reload --port 8000"
            )

        with st.form("screenops_login_form", clear_on_submit=False):
            raw_id = st.text_input("Workspace ID", placeholder="SO-EMP-1001")
            password = st.text_input("Password", type="password", placeholder="Enter your password")
            submitted = st.form_submit_button("Sign In", type="primary", use_container_width=True)

        if submitted:
            clean_id = raw_id.strip().upper()
            if not LOGIN_ID_PATTERN.match(clean_id):
                st.session_state["login_error"] = "Enter a valid Workspace ID (for example, SO-EMP-1001)."
            elif not password:
                st.session_state["login_error"] = "Please enter your password."
            else:
                try:
                    resp = requests.post(
                        f"{API_BASE}/auth/login",
                        json={"user_id": clean_id, "password": password},
                        timeout=6,
                    )
                    if resp.status_code == 200:
                        st.session_state["auth_user"] = resp.json()
                        st.session_state["login_error"] = None
                        st.session_state["last_triage_result"] = None
                        st.session_state["emp_account_open"] = False
                        st.session_state["emp_history_open"] = False
                        st.session_state["emp_chat_messages"] = []
                        st.rerun()
                    else:
                        st.session_state["login_error"] = _parse_api_error(resp)
                except requests.RequestException:
                    st.session_state["login_error"] = f"Unable to connect to {API_BASE}/auth/login."

        if st.session_state.get("login_error"):
            _render_error(str(st.session_state["login_error"]))

        with st.expander("Demo Workspace Accounts"):
            st.markdown(
                "| Role | Workspace ID | Password |\n"
                "|---|---|---|\n"
                "| Workspace Member | `SO-EMP-1001` | `Emp@ScreenOps#1001` |\n"
                "| Support Engineer | `SO-TCH-2001` | `Tech@ScreenOps#2001` |\n"
                "| System Administrator | `SO-ADM-3001` | `Admin@ScreenOps#3001` |"
            )


def _submit_employee_screenshot(
    user: dict[str, Any],
    file_name: str,
    file_bytes: bytes,
    mime_type: str,
    note: str = "",
) -> None:
    """Send an employee screenshot to /api/v1/triage and append user + assistant chat turns."""
    user_b64 = base64.b64encode(file_bytes).decode("ascii")
    st.session_state["emp_chat_messages"].append(
        {
            "role": "user",
            "text": note.strip() or f"Uploaded `{file_name}` for diagnosis.",
            "image_b64": user_b64,
        }
    )

    try:
        files = {"file": (file_name, file_bytes, mime_type or "image/png")}
        data = {"user_id": str(user["user_id"]), "user_role": str(user["role"])}
        resp = requests.post(
            f"{API_BASE}/triage",
            headers=_auth_headers(),
            files=files,
            data=data,
            timeout=35,
        )
        if resp.status_code == 200:
            payload = resp.json()
            st.session_state["last_triage_result"] = payload
            st.session_state["emp_chat_messages"].append(
                {
                    "role": "assistant",
                    "result": payload,
                }
            )
        else:
            st.session_state["emp_chat_messages"].append(
                {
                    "role": "assistant",
                    "error": _parse_api_error(resp),
                }
            )
    except requests.RequestException:
        st.session_state["emp_chat_messages"].append(
            {
                "role": "assistant",
                "error": "Could not reach the ScreenOps diagnosis service. Verify the backend is running.",
            }
        )


def _render_employee_assistant_reply(result: dict[str, Any]) -> None:
    """Render a clean conversational assistant diagnosis message."""
    extraction = result.get("extraction") or {}
    triage = result.get("triage") or {}
    telemetry = result.get("telemetry") or {}
    status = str(result.get("status", "Escalated"))
    ticket_id = str(result.get("ticket_id", ""))
    severity = str(extraction.get("severity", "Medium"))
    cited_sop = str(triage.get("cited_sop", "ESCALATE_TO_IT_SUPPORT"))
    confidence_pct = f"{float(triage.get('confidence', 0.0)) * 100:.0f}% confidence"
    total_sec = f"{int(telemetry.get('total_ms', 0)) / 1000:.1f}s"

    badges = (
        _pill_html("", ticket_id, "NEUTRAL")
        + _pill_html("", status, status)
        + _pill_html("Severity", severity, severity)
        + _pill_html("", confidence_pct, "PRIMARY")
        + _pill_html("Runbook", cited_sop, "PRIMARY")
        + _pill_html("", total_sec, "NEUTRAL")
    )
    st.markdown(f"<div>{badges}</div>", unsafe_allow_html=True)

    if status == "Escalated":
        app_label = html.escape(str(extraction.get("app_name", "Unknown")))
        code_label = html.escape(str(extraction.get("error_code", "N/A")))
        st.markdown(
            f'<div class="so-warn-panel">'
            f"<strong>Escalated to Support Engineering ({html.escape(ticket_id)})</strong><br>"
            f"This issue requires restricted runbooks or elevated permissions. Your capture for "
            f"<strong>{app_label}</strong> (<span class='so-mono'>{code_label}</span>) has been queued for a technician."
            f"</div>",
            unsafe_allow_html=True,
        )

    img_b64 = result.get("annotated_image_b64")
    if img_b64:
        col_img, col_meta = st.columns([1.25, 1.0], gap="medium")
        with col_img:
            st.image(base64.b64decode(img_b64), caption="Detected error region", use_container_width=True)
        with col_meta:
            st.markdown(
                f'<div class="so-answer-box">'
                f"<strong>Root Cause</strong><br>{html.escape(str(triage.get('root_cause', '')))}"
                f"</div>",
                unsafe_allow_html=True,
            )
    else:
        st.markdown(
            f'<div class="so-answer-box">'
            f"<strong>Root Cause</strong><br>{html.escape(str(triage.get('root_cause', '')))}"
            f"</div>",
            unsafe_allow_html=True,
        )

    steps = triage.get("remediation_steps") or []
    if steps:
        st.markdown("**Steps to Resolve**")
        st.markdown("\n".join(f"{idx}. {step}" for idx, step in enumerate(steps, start=1)))

    cli_fix = str(triage.get("executable_command", "")).strip()
    if cli_fix:
        st.markdown("**Run Command**")
        st.code(cli_fix, language="bash")


def _render_employee_workspace(user: dict[str, Any], api_online: bool) -> None:
    """Render conversational chatbot UI with top-right Theme, History, and Account controls."""
    theme = st.session_state.get("ui_theme", "light")
    is_dark = theme == "dark"
    st.markdown(_build_workspace_theme_css(theme=theme, is_employee=True), unsafe_allow_html=True)

    # Top Header Bar: Bold Brand on left; History, Theme Toggle, and Account on top-right
    brand_col, spacer_col, hist_col, theme_col, acct_col = st.columns(
        [2.0, 1.7, 1.15, 1.15, 1.05],
        gap="small",
    )
    with brand_col:
        st.markdown(_brand_html(light_text=is_dark), unsafe_allow_html=True)
    with hist_col:
        hist_label = "Close History" if st.session_state["emp_history_open"] else "History"
        if st.button(hist_label, key="toggle_emp_history", use_container_width=True):
            st.session_state["emp_history_open"] = not st.session_state["emp_history_open"]
            if st.session_state["emp_history_open"]:
                st.session_state["emp_account_open"] = False
            st.rerun()
    with theme_col:
        theme_label = "Light Mode" if is_dark else "Dark Mode"
        if st.button(theme_label, key="toggle_emp_theme", use_container_width=True):
            st.session_state["ui_theme"] = "light" if is_dark else "dark"
            st.rerun()
    with acct_col:
        acct_label = "Close" if st.session_state["emp_account_open"] else "Account"
        if st.button(acct_label, key="toggle_emp_account", use_container_width=True):
            st.session_state["emp_account_open"] = not st.session_state["emp_account_open"]
            if st.session_state["emp_account_open"]:
                st.session_state["emp_history_open"] = False
            st.rerun()

    divider_color = "#334155" if is_dark else "#CBD5E1"
    st.markdown(f"<hr style='margin:0.55rem 0 1rem 0; border-color:{divider_color};'>", unsafe_allow_html=True)

    if not api_online:
        _render_error(
            f"Backend service offline at {BACKEND_URL}. Start it with: "
            "uvicorn backend.main:app --reload --port 8000"
        )

    # Top-Right Account Drawer (only visible when Account is clicked)
    if st.session_state["emp_account_open"]:
        _, drawer_col = st.columns([1.8, 1.1])
        with drawer_col:
            role_label = ROLE_LABELS.get(str(user["role"]), "Workspace Member")
            status_text = "Connected" if api_online else "Offline"
            status_key = "ONLINE" if api_online else "OFFLINE"
            name_color = "#F8FAFC" if is_dark else "#0F172A"
            id_color = "#94A3B8" if is_dark else "#475569"
            st.markdown(
                f'<div class="so-drawer-card">'
                f'<div style="font-size:1rem; font-weight:700; color:{name_color};">{html.escape(str(user["display_name"]))}</div>'
                f'<div class="so-mono" style="color:{id_color}; margin:0.15rem 0 0.55rem 0;">{html.escape(str(user["user_id"]))}</div>'
                f"{_pill_html('', role_label, 'employee')}"
                f"{_pill_html('', status_text, status_key)}"
                f"</div>",
                unsafe_allow_html=True,
            )
            if st.button("Sign Out", key="emp_sign_out_btn", type="primary", use_container_width=True):
                st.session_state["auth_user"] = None
                st.session_state["last_triage_result"] = None
                st.session_state["emp_account_open"] = False
                st.session_state["emp_history_open"] = False
                st.session_state["emp_chat_messages"] = []
                st.rerun()

    # Diagnosis History Drawer (only visible when History is clicked)
    if st.session_state["emp_history_open"]:
        st.markdown('<div class="so-drawer-card">', unsafe_allow_html=True)
        st.markdown("#### Diagnosis History")
        try:
            resp = requests.get(f"{API_BASE}/tickets", headers=_auth_headers(), timeout=6)
            if resp.status_code == 200:
                tickets = resp.json().get("tickets", [])
                if not tickets:
                    st.caption("No past diagnoses found for your account.")
                else:
                    rows = []
                    for item in tickets:
                        ext = item.get("extraction") or {}
                        tri = item.get("triage") or {}
                        rows.append(
                            {
                                "Ticket": item.get("ticket_id", ""),
                                "Date (UTC)": item.get("created_at", ""),
                                "Application": ext.get("app_name", ""),
                                "Error Code": ext.get("error_code", ""),
                                "Status": item.get("status", ""),
                                "Runbook": tri.get("cited_sop", ""),
                            }
                        )
                    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
            else:
                _render_error(_parse_api_error(resp))
        except requests.RequestException:
            _render_error("Unable to load diagnosis history.")
        st.markdown("</div>", unsafe_allow_html=True)

    # Conversational Assistant Thread
    first_name = str(user.get("display_name", "there")).split()[0]
    with st.chat_message("assistant"):
        st.markdown(
            f"Hi **{html.escape(first_name)}** — attach an error screenshot below and press **Enter** in the message bar "
            "to diagnose the issue and get step-by-step resolution instructions."
        )

    for msg in st.session_state["emp_chat_messages"]:
        if msg["role"] == "user":
            with st.chat_message("user"):
                if msg.get("text"):
                    st.markdown(msg["text"])
                if msg.get("image_b64"):
                    st.image(base64.b64decode(msg["image_b64"]), width=420)
        else:
            with st.chat_message("assistant"):
                if msg.get("error"):
                    _render_error(str(msg["error"]))
                elif msg.get("result"):
                    _render_employee_assistant_reply(msg["result"])

    # Bottom Chatbot Upload + Input Dock (compatible with Streamlit 1.42.0)
    st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)
    with st.container():
        bottom_uploader = st.file_uploader(
            "Attach error screenshot (.png, .jpg, .jpeg)",
            type=["png", "jpg", "jpeg"],
            key="emp_bottom_uploader",
        )
        prompt_val = st.chat_input(
            "Add optional context and press Enter to diagnose attached screenshot..."
        )

    if prompt_val is not None:
        user_text = str(prompt_val).strip()
        if bottom_uploader is not None:
            with st.spinner("Analyzing screenshot..."):
                _submit_employee_screenshot(
                    user=user,
                    file_name=bottom_uploader.name,
                    file_bytes=bottom_uploader.getvalue(),
                    mime_type=bottom_uploader.type or "image/png",
                    note=user_text,
                )
            st.rerun()
        elif user_text:
            st.session_state["emp_chat_messages"].append({"role": "user", "text": user_text})
            st.session_state["emp_chat_messages"].append(
                {
                    "role": "assistant",
                    "error": "Please select an error screenshot (.png, .jpg, .jpeg) in the uploader above before sending.",
                }
            )
            st.rerun()


# --- Staff (IT Support & Admin) Workspace Views ---

def _render_staff_sidebar(user: dict[str, Any], api_online: bool) -> None:
    """Render sidebar with Light/Dark theme switcher for IT Support and Admin roles."""
    theme = st.session_state.get("ui_theme", "light")
    is_dark = theme == "dark"
    name_color = "#F8FAFC" if is_dark else "#0F172A"
    id_color = "#94A3B8" if is_dark else "#64748B"

    with st.sidebar:
        st.markdown(_brand_html(light_text=is_dark), unsafe_allow_html=True)
        st.markdown("<div style='height:0.9rem;'></div>", unsafe_allow_html=True)

        role_code = str(user["role"])
        human_role = ROLE_LABELS.get(role_code, role_code.replace("_", " ").title())
        dot_cls = "so-dot-online" if api_online else "so-dot-offline"
        status_label = "Workspace connected" if api_online else "Backend offline"

        st.markdown(
            f'<div class="so-sidebar-profile">'
            f'<div style="font-size:0.95rem; font-weight:700; color:{name_color};">'
            f'{html.escape(str(user["display_name"]))}</div>'
            f'<div class="so-mono" style="color:{id_color}; font-size:0.78rem; margin:0.15rem 0 0.55rem 0;">'
            f'{html.escape(str(user["user_id"]))}</div>'
            f"{_pill_html('', human_role, role_code)}"
            f'<div class="so-status-row"><span class="{dot_cls}"></span><span>{status_label}</span></div>'
            f"</div>",
            unsafe_allow_html=True,
        )

        theme_label = "Switch to Light Mode" if is_dark else "Switch to Dark Mode"
        if st.button(theme_label, key="toggle_staff_theme", use_container_width=True):
            st.session_state["ui_theme"] = "light" if is_dark else "dark"
            st.rerun()

        if st.button("Sign Out", key="staff_sign_out_btn", use_container_width=True):
            st.session_state["auth_user"] = None
            st.session_state["last_triage_result"] = None
            st.session_state["login_error"] = None
            st.rerun()


def _render_staff_triage_tab(user: dict[str, Any]) -> None:
    """Render triage view for IT Support and Admin."""
    st.markdown('<div class="so-page-title">Diagnose an Error Screenshot</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="so-page-desc">Upload an error capture to run vision extraction, runbook retrieval, and resolution synthesis.</div>',
        unsafe_allow_html=True,
    )

    up_col, btn_col = st.columns([3.3, 1.0], gap="medium")
    with up_col:
        uploaded_file = st.file_uploader(
            "Upload screenshot (.png, .jpg, .jpeg)",
            type=["png", "jpg", "jpeg"],
            label_visibility="collapsed",
        )
    with btn_col:
        run_clicked = st.button(
            "Analyze Screenshot",
            type="primary",
            use_container_width=True,
            disabled=uploaded_file is None,
        )

    if run_clicked and uploaded_file is not None:
        with st.spinner("Analyzing screenshot..."):
            try:
                files = {
                    "file": (
                        uploaded_file.name,
                        uploaded_file.getvalue(),
                        uploaded_file.type or "image/png",
                    )
                }
                data = {"user_id": str(user["user_id"]), "user_role": str(user["role"])}
                resp = requests.post(
                    f"{API_BASE}/triage",
                    headers=_auth_headers(),
                    files=files,
                    data=data,
                    timeout=35,
                )
                if resp.status_code == 200:
                    st.session_state["last_triage_result"] = resp.json()
                else:
                    _render_error(_parse_api_error(resp))
            except requests.RequestException:
                _render_error("Analysis request failed. Verify the backend service is running.")

    if st.session_state.get("last_triage_result"):
        _render_employee_assistant_reply(st.session_state["last_triage_result"])


def _render_escalation_queue_tab() -> None:
    """Render open escalated tickets, suggested playbook, and resolution workflow."""
    st.markdown('<div class="so-page-title">Escalation Queue</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="so-page-desc">Review incidents requiring engineering permissions or manual investigation.</div>',
        unsafe_allow_html=True,
    )

    try:
        resp = requests.get(
            f"{API_BASE}/tickets",
            params={"status": "Escalated"},
            headers=_auth_headers(),
            timeout=6,
        )
        if resp.status_code != 200:
            _render_error(_parse_api_error(resp))
            return
        tickets = resp.json().get("tickets", [])
    except requests.RequestException:
        _render_error("Unable to load escalated tickets.")
        return

    if not tickets:
        st.markdown(
            '<div class="so-card" style="font-weight:500;">'
            "All caught up — there are zero open escalated incidents right now.</div>",
            unsafe_allow_html=True,
        )
        return

    table_rows = []
    for item in tickets:
        ext = item.get("extraction") or {}
        table_rows.append(
            {
                "Ticket": item.get("ticket_id", ""),
                "Submitted (UTC)": item.get("created_at", ""),
                "Reported By": item.get("user_id", ""),
                "Application": ext.get("app_name", ""),
                "Error Code": ext.get("error_code", ""),
                "Severity": ext.get("severity", ""),
            }
        )
    st.dataframe(pd.DataFrame(table_rows), use_container_width=True, hide_index=True)

    ticket_map = {str(t["ticket_id"]): t for t in tickets}
    selected_id = st.selectbox("Select ticket to review", options=list(ticket_map.keys()))
    ticket = ticket_map[selected_id]
    ext = ticket.get("extraction") or {}
    draft = ticket.get("ai_draft")

    det_left, det_right = st.columns([1.0, 1.2], gap="large")
    with det_left:
        st.markdown('<div class="so-section-label">Incident Screenshot & Metadata</div>', unsafe_allow_html=True)
        shot_b64 = ticket.get("annotated_image_b64")
        if shot_b64:
            st.image(base64.b64decode(shot_b64), use_container_width=True)
        with st.expander("Extracted Event Payload"):
            st.code(json.dumps(ext, indent=2), language="json")

    with det_right:
        st.markdown('<div class="so-section-label">Suggested Support Playbook</div>', unsafe_allow_html=True)
        if isinstance(draft, dict):
            st.markdown(_pill_html("Runbook", str(draft.get("cited_sop", "")), "PRIMARY"), unsafe_allow_html=True)
            st.markdown(f'<div class="so-card">{html.escape(str(draft.get("root_cause", "")))}</div>', unsafe_allow_html=True)
            draft_steps = draft.get("remediation_steps") or []
            if draft_steps:
                st.markdown("\n".join(f"{i}. {s}" for i, s in enumerate(draft_steps, start=1)))
            draft_cmd = str(draft.get("executable_command", "")).strip()
            if draft_cmd:
                st.code(draft_cmd, language="bash")
        notes = st.text_area("Resolution Notes", key=f"resolve_notes_{selected_id}", height=95)
        if st.button("Mark as Resolved", type="primary", key=f"resolve_btn_{selected_id}"):
            if not notes.strip():
                _render_error("Please enter resolution notes before closing this ticket.")
            else:
                res = requests.patch(
                    f"{API_BASE}/tickets/{selected_id}/resolve",
                    headers=_auth_headers(),
                    json={"resolution_notes": notes.strip()},
                    timeout=8,
                )
                if res.status_code == 200:
                    st.rerun()
                else:
                    _render_error(_parse_api_error(res))


def _render_knowledge_base_tab() -> None:
    """Render indexed SOP runbooks, upload/re-index form, and per-document delete controls."""
    st.markdown('<div class="so-page-title">Knowledge Base</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="so-page-desc">Publish and manage Standard Operating Procedures (.md or .pdf) used for incident resolution.</div>',
        unsafe_allow_html=True,
    )
    with st.form("kb_upload_form", clear_on_submit=True):
        f_col, r_col, b_col = st.columns([2.4, 1.1, 1.1], gap="medium")
        with f_col:
            sop_file = st.file_uploader("Runbook Document (.md or .pdf)", type=["md", "pdf"])
        with r_col:
            access_level = st.selectbox(
                "Visibility Scope",
                options=["employee", "it_support"],
                format_func=lambda x: "All Members" if x == "employee" else "Support Engineers Only",
            )
        with b_col:
            st.markdown('<div style="height:1.75rem;"></div>', unsafe_allow_html=True)
            upload_btn = st.form_submit_button("Publish Runbook", type="primary", use_container_width=True)

        if upload_btn:
            if sop_file is None:
                _render_error("Select a .md or .pdf runbook file before publishing.")
            else:
                files = {"file": (sop_file.name, sop_file.getvalue(), sop_file.type or "application/octet-stream")}
                resp = requests.post(
                    f"{API_BASE}/knowledge/upload",
                    headers=_auth_headers(),
                    files=files,
                    data={"access_level": access_level},
                    timeout=20,
                )
                if resp.status_code == 200:
                    st.rerun()
                else:
                    _render_error(_parse_api_error(resp))

    st.markdown('<div class="so-section-label" style="margin-top:0.6rem;">Published Runbooks</div>', unsafe_allow_html=True)
    resp = requests.get(f"{API_BASE}/knowledge", headers=_auth_headers(), timeout=6)
    if resp.status_code == 200:
        for item in resp.json().get("sources", []):
            src = str(item["source"])
            lvl = str(item["access_level"])
            chunks = int(item["chunk_count"])
            c1, c2, c3, c4 = st.columns([2.5, 1.3, 1.0, 0.8], gap="small")
            with c1:
                st.markdown(f"**{html.escape(src)}**")
            with c2:
                st.markdown(_pill_html("", "All Members" if lvl == "employee" else "Support Only", lvl), unsafe_allow_html=True)
            with c3:
                st.caption(f"{chunks} sections")
            with c4:
                if st.button("Remove", key=f"del_sop_{src}", use_container_width=True):
                    requests.delete(f"{API_BASE}/knowledge/{src}", headers=_auth_headers(), timeout=8)
                    st.rerun()


def _render_telemetry_tab() -> None:
    """Render full telemetry analytics: KPIs, latency percentiles, stacked bar chart, escalations, and spans."""
    st.markdown('<div class="so-page-title">System Telemetry</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="so-page-desc">Self-service deflection rate, per-stage latency percentiles, and recent request spans.</div>',
        unsafe_allow_html=True,
    )

    try:
        resp = requests.get(f"{API_BASE}/telemetry", headers=_auth_headers(), timeout=6)
        if resp.status_code != 200:
            _render_error(_parse_api_error(resp))
            return
        data = resp.json()
    except requests.RequestException:
        _render_error("Unable to retrieve telemetry metrics from backend.")
        return

    total = int(data.get("total_tickets", 0))
    deflection = float(data.get("deflection_rate", 0.0))
    auto_cnt = int(data.get("auto_resolved", 0))
    esc_cnt = int(data.get("escalated", 0))
    res_cnt = int(data.get("resolved", 0))
    spans = data.get("spans") or {}
    mean_total = float((spans.get("total_ms") or {}).get("avg", 0.0))

    m1, m2, m3, m4 = st.columns(4, gap="medium")
    m1.metric("Total Incidents", f"{total}")
    m2.metric("Deflection Rate", f"{deflection:.1f}%")
    m3.metric("Auto vs Escalated", f"{auto_cnt} / {esc_cnt + res_cnt}")
    m4.metric("Mean Total Latency", f"{mean_total:.0f} ms")

    st.markdown('<div class="so-section-label" style="margin-top:0.9rem;">Stage Latency Percentiles (ms)</div>', unsafe_allow_html=True)
    span_rows = []
    for stage_key, stage_label in [
        ("vision_ms", "Vision Extraction (OpenCV + Gemini)"),
        ("rag_ms", "Hybrid Retrieval (Chroma + BM25)"),
        ("llm_ms", "Guarded Synthesis (Gemini 2.5 Flash)"),
        ("total_ms", "End-to-End Request"),
    ]:
        stats = spans.get(stage_key) or {}
        span_rows.append(
            {
                "Stage": stage_label,
                "Mean (ms)": stats.get("avg", 0.0),
                "P50 (ms)": stats.get("p50", 0.0),
                "P95 (ms)": stats.get("p95", 0.0),
            }
        )
    st.dataframe(pd.DataFrame(span_rows), use_container_width=True, hide_index=True)

    recent = data.get("recent_requests") or []
    chart_col, esc_col = st.columns([1.65, 1.0], gap="large")

    with chart_col:
        st.markdown('<div class="so-section-label">Per-Request Stage Latency (ms)</div>', unsafe_allow_html=True)
        if recent:
            ordered = list(reversed(recent))
            chart_df = pd.DataFrame(
                [
                    {
                        "Ticket": str(r.get("ticket_id", "")),
                        "vision_ms": int(r.get("vision_ms", 0)),
                        "rag_ms": int(r.get("rag_ms", 0)),
                        "llm_ms": int(r.get("llm_ms", 0)),
                    }
                    for r in ordered
                ]
            ).set_index("Ticket")
            st.bar_chart(
                chart_df,
                color=["#0EA5E9", "#22C55E", "#F59E0B"],
                use_container_width=True,
            )
        else:
            st.caption("No telemetry samples recorded yet.")

    with esc_col:
        st.markdown('<div class="so-section-label">Escalation Breakdown</div>', unsafe_allow_html=True)
        breakdown = data.get("escalation_breakdown") or {}
        if breakdown:
            esc_df = pd.DataFrame(
                [{"Reason": k, "Count": v} for k, v in sorted(breakdown.items())]
            )
            st.dataframe(esc_df, use_container_width=True, hide_index=True)
        else:
            st.caption("No escalated incidents recorded.")

    if recent:
        st.markdown('<div class="so-section-label">Recent Request Spans</div>', unsafe_allow_html=True)
        recent_df = pd.DataFrame(
            [
                {
                    "Ticket ID": r.get("ticket_id"),
                    "User ID": r.get("user_id"),
                    "Status": r.get("status"),
                    "Vision (ms)": r.get("vision_ms"),
                    "RAG (ms)": r.get("rag_ms"),
                    "LLM (ms)": r.get("llm_ms"),
                    "Total (ms)": r.get("total_ms"),
                }
                for r in recent
            ]
        )
        st.dataframe(recent_df, use_container_width=True, hide_index=True)


def main() -> None:
    """Entrypoint routing Login, Employee Conversational Workspace, or Staff Console."""
    _init_session_state()
    api_online, _ = _fetch_health()

    user = st.session_state.get("auth_user")
    if not user:
        _render_login_view(api_online=api_online)
        return

    role = str(user["role"])
    if role == "employee":
        _render_employee_workspace(user=user, api_online=api_online)
        return

    theme = st.session_state.get("ui_theme", "light")
    st.markdown(_build_workspace_theme_css(theme=theme, is_employee=False), unsafe_allow_html=True)
    _render_staff_sidebar(user=user, api_online=api_online)

    tab_labels = (
        ["Diagnose Issue", "Escalation Queue"]
        if role == "it_support"
        else ["Diagnose Issue", "Escalation Queue", "Knowledge Base", "System Telemetry"]
    )
    tabs = st.tabs(tab_labels)
    for label, tab_container in zip(tab_labels, tabs):
        with tab_container:
            if label == "Diagnose Issue":
                _render_staff_triage_tab(user=user)
            elif label == "Escalation Queue":
                _render_escalation_queue_tab()
            elif label == "Knowledge Base":
                _render_knowledge_base_tab()
            elif label == "System Telemetry":
                _render_telemetry_tab()


if __name__ == "__main__":
    main()