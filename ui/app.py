"""Multi-role Streamlit Incident Console for ScreenOps."""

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

st.set_page_config(
    page_title="ScreenOps // Incident Console",
    layout="wide",
    initial_sidebar_state="expanded",
)

INDUSTRIAL_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    background-color: #0B0F19;
    color: #F3F4F6;
}
#MainMenu, footer, [data-testid="stDeployButton"], [data-testid="stToolbar"] {
    display: none;
}
header[data-testid="stHeader"] {
    background-color: transparent !important;
}
.block-container {
    padding-top: 3rem !important;
    padding-bottom: 2.25rem;
    max-width: 1380px;
}
section[data-testid="stSidebar"] {
    background-color: #111827;
    border-right: 1px solid #1F2937;
}
.so-card {
    background-color: #111827;
    border: 1px solid #1F2937;
    border-radius: 6px;
    padding: 0.95rem 1.1rem;
    margin-bottom: 0.75rem;
}
.so-error-panel {
    background-color: #111827;
    border: 1px solid #EF4444;
    border-left: 4px solid #EF4444;
    border-radius: 6px;
    padding: 0.75rem 1rem;
    margin: 0.5rem 0 0.85rem 0;
    font-family: 'JetBrains Mono', 'Fira Code', Consolas, monospace;
    font-size: 0.82rem;
    color: #F3F4F6;
}
.so-warn-panel {
    background-color: #111827;
    border: 1px solid #F59E0B;
    border-left: 4px solid #F59E0B;
    border-radius: 6px;
    padding: 0.8rem 1rem;
    margin: 0.5rem 0 0.85rem 0;
    font-size: 0.88rem;
}
.so-pill {
    display: inline-block;
    font-family: 'JetBrains Mono', 'Fira Code', Consolas, monospace;
    font-size: 0.72rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    padding: 0.18rem 0.52rem;
    border-radius: 4px;
    border: 1px solid #1F2937;
    background-color: #0B0F19;
    margin-right: 0.38rem;
    margin-bottom: 0.3rem;
}
.so-mono {
    font-family: 'JetBrains Mono', 'Fira Code', Consolas, monospace;
    font-size: 0.82rem;
}
.so-section-label {
    font-family: 'JetBrains Mono', 'Fira Code', Consolas, monospace;
    font-size: 0.74rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: #9CA3AF;
    margin-bottom: 0.35rem;
}
div.stButton > button, div[data-testid="stFormSubmitButton"] > button {
    border-radius: 5px;
    border: 1px solid #1F2937;
    font-weight: 500;
    padding: 0.42rem 0.9rem;
}
div.stButton > button[kind="primary"], div[data-testid="stFormSubmitButton"] > button[kind="primary"] {
    background-color: #0EA5E9;
    color: #0B0F19;
    border: 1px solid #0EA5E9;
    font-weight: 600;
}
div.stButton > button[kind="primary"]:hover, div[data-testid="stFormSubmitButton"] > button[kind="primary"]:hover {
    background-color: #0284C7;
    border-color: #0284C7;
    color: #F3F4F6;
}
div[data-testid="stMetric"] {
    background-color: #111827;
    border: 1px solid #1F2937;
    border-radius: 6px;
    padding: 0.7rem 0.9rem;
}
</style>
"""

st.markdown(INDUSTRIAL_CSS, unsafe_allow_html=True)


def _init_session_state() -> None:
    """Ensure expected session state keys exist."""
    defaults: dict[str, Any] = {
        "auth_user": None,
        "last_triage_result": None,
        "login_error": None,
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
    """Extract structured error code and message from backend JSON response."""
    try:
        payload = response.json()
        err = payload.get("error")
        if isinstance(err, dict):
            code = str(err.get("code", f"HTTP_{response.status_code}"))
            msg = str(err.get("message", response.text))
            return f"[{code}] {msg}"
    except ValueError:
        pass
    return f"[HTTP_{response.status_code}] {response.text[:240] or 'Request failed.'}"


def _render_error(message: str) -> None:
    """Render a concise inline error panel without stack traces."""
    safe = html.escape(message)
    st.markdown(f'<div class="so-error-panel">{safe}</div>', unsafe_allow_html=True)


def _badge_color(value: str) -> str:
    """Map status or severity strings to the muted industrial status palette."""
    upper = value.strip().upper()
    if upper in {"AUTO-RESOLVED", "RESOLVED", "ONLINE", "LOW", "EMPLOYEE"}:
        return "#22C55E"
    if upper in {"ESCALATED", "MEDIUM", "IT_SUPPORT"}:
        return "#F59E0B"
    if upper in {"CRITICAL", "HIGH", "OFFLINE"}:
        return "#EF4444"
    return "#6B7280"


def _pill_html(label: str, value: str, color_key: str | None = None) -> str:
    """Render an uppercase monospace status/metric pill."""
    color = _badge_color(color_key if color_key is not None else value)
    safe_label = html.escape(label)
    safe_val = html.escape(value)
    return (
        f'<span class="so-pill" style="border-color:{color}; color:{color};">'
        f"{safe_label}: {safe_val}</span>"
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
    """Render the ScreenOps sign-in view and demo credential reference block."""
    _, center_col, _ = st.columns([1.15, 1.4, 1.15])
    with center_col:
        st.markdown(
            '<div class="so-card">'
            '<div class="so-section-label">AUTONOMOUS MULTIMODAL INCIDENT TRIAGE</div>'
            '<div style="font-size:1.45rem; font-weight:700; color:#F3F4F6; margin-bottom:0.2rem;">'
            "ScreenOps // Incident Console</div>"
            '<div style="font-size:0.85rem; color:#9CA3AF;">'
            "Authenticate with an assigned operational Login ID to access triage and runbook controls."
            "</div></div>",
            unsafe_allow_html=True,
        )

        if not api_online:
            _render_error(
                f"Backend API unreachable at {BACKEND_URL}. Start FastAPI with: "
                "uvicorn backend.main:app --reload --port 8000"
            )

        with st.form("screenops_login_form", clear_on_submit=False):
            raw_id = st.text_input("Login ID", placeholder="SO-EMP-1001")
            password = st.text_input("Password", type="password", placeholder="Emp@ScreenOps#1001")
            submitted = st.form_submit_button("Sign In", type="primary", use_container_width=True)

        if submitted:
            clean_id = raw_id.strip().upper()
            if not LOGIN_ID_PATTERN.match(clean_id):
                st.session_state["login_error"] = (
                    "Invalid Login ID format. Expected format: SO-XXX-0000 (example: SO-EMP-1001)."
                )
            elif not password:
                st.session_state["login_error"] = "Password is required."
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
                        st.rerun()
                    else:
                        st.session_state["login_error"] = _parse_api_error(resp)
                except requests.RequestException:
                    st.session_state["login_error"] = (
                        f"Connection failed reaching {API_BASE}/auth/login."
                    )

        if st.session_state.get("login_error"):
            _render_error(str(st.session_state["login_error"]))

        st.markdown('<div class="so-section-label">DEMO CREDENTIAL REFERENCE</div>', unsafe_allow_html=True)
        st.code(
            "Role                   Login ID      Password\n"
            "---------------------------------------------------------\n"
            "Employee               SO-EMP-1001   Emp@ScreenOps#1001\n"
            "IT Support Technician  SO-TCH-2001   Tech@ScreenOps#2001\n"
            "System Admin           SO-ADM-3001   Admin@ScreenOps#3001",
            language="text",
        )


def _render_sidebar(user: dict[str, Any], api_online: bool, health_data: dict[str, Any]) -> None:
    """Render identity, role badge, API health status, and sign-out action."""
    with st.sidebar:
        st.markdown(
            '<div style="font-size:1.05rem; font-weight:700; color:#F3F4F6; margin-bottom:0.15rem;">'
            "ScreenOps // Incident Console</div>"
            '<div class="so-section-label">OPERATIONAL WORKSPACE</div>',
            unsafe_allow_html=True,
        )
        st.markdown("---")

        status_text = "API ONLINE" if api_online else "API OFFLINE"
        status_pill = _pill_html("STATUS", status_text, "ONLINE" if api_online else "OFFLINE")
        role_pill = _pill_html("ROLE", str(user["role"]), str(user["role"]))

        st.markdown(
            f'<div class="so-card">'
            f'<div class="so-mono" style="color:#0EA5E9; font-weight:600;">{html.escape(str(user["user_id"]))}</div>'
            f'<div style="font-size:0.9rem; font-weight:600; margin:0.2rem 0 0.45rem 0;">'
            f'{html.escape(str(user["display_name"]))}</div>'
            f"{role_pill}{status_pill}"
            f"</div>",
            unsafe_allow_html=True,
        )

        if api_online and health_data:
            gem_ok = "SET" if health_data.get("gemini_api_key_present") else "MISSING"
            sources_cnt = health_data.get("indexed_sources", 0)
            chunks_cnt = health_data.get("indexed_chunks", 0)
            st.markdown(
                f'<div class="so-card so-mono" style="font-size:0.76rem; color:#9CA3AF;">'
                f"GEMINI_KEY: {gem_ok}<br>"
                f"INDEX: {sources_cnt} SOPs / {chunks_cnt} chunks"
                f"</div>",
                unsafe_allow_html=True,
            )

        if st.button("Sign Out", use_container_width=True):
            st.session_state["auth_user"] = None
            st.session_state["last_triage_result"] = None
            st.session_state["login_error"] = None
            st.rerun()


def _render_triage_result(result: dict[str, Any], role: str) -> None:
    """Render two-column triage output with annotated image, remediation, and optional trace."""
    extraction = result.get("extraction") or {}
    triage = result.get("triage") or {}
    telemetry = result.get("telemetry") or {}
    status = str(result.get("status", "Escalated"))
    ticket_id = str(result.get("ticket_id", ""))
    escalation_reason = result.get("escalation_reason")

    left_col, right_col = st.columns([1.05, 1.15], gap="medium")

    with left_col:
        st.markdown('<div class="so-section-label">VISUAL LOCALIZATION</div>', unsafe_allow_html=True)
        img_b64 = result.get("annotated_image_b64")
        if img_b64:
            st.image(base64.b64decode(img_b64), use_container_width=True)
        box = result.get("pixel_box") or {}
        st.markdown(
            f'<div class="so-mono" style="font-size:0.75rem; color:#9CA3AF;">'
            f"APP: {html.escape(str(extraction.get('app_name', 'Unknown')))} | "
            f"CODE: {html.escape(str(extraction.get('error_code', 'N/A')))} | "
            f"BOX: [{box.get('xmin', 0)}, {box.get('ymin', 0)}, {box.get('xmax', 0)}, {box.get('ymax', 0)}]"
            f"</div>",
            unsafe_allow_html=True,
        )

    with right_col:
        st.markdown('<div class="so-section-label">TRIAGE DISPOSITION</div>', unsafe_allow_html=True)
        severity = str(extraction.get("severity", "Medium"))
        confidence_pct = f"{float(triage.get('confidence', 0.0)) * 100:.0f}%"
        cited_sop = str(triage.get("cited_sop", "ESCALATE_TO_IT_SUPPORT"))
        total_ms = f"{int(telemetry.get('total_ms', 0))} ms"

        badges_html = (
            _pill_html("TICKET", ticket_id, "#6B7280")
            + _pill_html("SEVERITY", severity, severity)
            + _pill_html("STATUS", status, status)
            + _pill_html("CONFIDENCE", confidence_pct, "#0EA5E9")
            + _pill_html("SOP", cited_sop, "#0EA5E9")
            + _pill_html("LATENCY", total_ms, "#6B7280")
        )
        st.markdown(f'<div style="margin-bottom:0.55rem;">{badges_html}</div>', unsafe_allow_html=True)

        if status == "Escalated":
            reason_label = html.escape(str(escalation_reason or "ESCALATED"))
            app_label = html.escape(str(extraction.get("app_name", "Unknown")))
            code_label = html.escape(str(extraction.get("error_code", "N/A")))
            summary_label = html.escape(str(extraction.get("error_summary", "")))
            st.markdown(
                f'<div class="so-warn-panel">'
                f'<div class="so-mono" style="color:#F59E0B; font-weight:600; margin-bottom:0.3rem;">'
                f"ESCALATED TO IT SUPPORT // {html.escape(ticket_id)} ({reason_label})</div>"
                f"<div>No authorized self-service runbook resolved this incident. Extracted metadata "
                f"has been queued for L1/L2 support review.</div>"
                f'<div class="so-mono" style="font-size:0.78rem; color:#D1D5DB; margin-top:0.45rem;">'
                f"App: {app_label} | Error Code: {code_label} | Severity: {html.escape(severity)}<br>"
                f"Summary: {summary_label}</div></div>",
                unsafe_allow_html=True,
            )

        st.markdown(
            f'<div class="so-card">'
            f'<div class="so-section-label">ROOT CAUSE</div>'
            f'<div style="font-size:0.9rem; line-height:1.45;">'
            f"{html.escape(str(triage.get('root_cause', '')))}</div></div>",
            unsafe_allow_html=True,
        )

        steps = triage.get("remediation_steps") or []
        if steps:
            st.markdown('<div class="so-section-label">REMEDIATION STEPS</div>', unsafe_allow_html=True)
            ordered_md = "\n".join(f"{idx}. {step}" for idx, step in enumerate(steps, start=1))
            st.markdown(ordered_md)

        cli_fix = str(triage.get("executable_command", "")).strip()
        if cli_fix:
            st.markdown('<div class="so-section-label">CLI FIX</div>', unsafe_allow_html=True)
            st.code(cli_fix, language="bash")

        if role in {"it_support", "admin"}:
            span_html = (
                _pill_html("VISION_MS", str(telemetry.get("vision_ms", 0)), "#6B7280")
                + _pill_html("RAG_MS", str(telemetry.get("rag_ms", 0)), "#6B7280")
                + _pill_html("LLM_MS", str(telemetry.get("llm_ms", 0)), "#6B7280")
                + _pill_html("TOTAL_MS", str(telemetry.get("total_ms", 0)), "#0EA5E9")
            )
            st.markdown(f'<div style="margin-top:0.4rem;">{span_html}</div>', unsafe_allow_html=True)

            trace_payload = {
                "ticket_id": ticket_id,
                "status": status,
                "escalation_reason": escalation_reason,
                "extraction": extraction,
                "retrieval": result.get("retrieval", []),
                "triage": triage,
                "telemetry": telemetry,
            }
            with st.expander("Raw JSON Trace"):
                st.code(json.dumps(trace_payload, indent=2), language="json")


def _render_employee_my_tickets() -> None:
    """Render read-only personal incident history inside Incident Triage for employees."""
    st.markdown("---")
    st.markdown('<div class="so-section-label">MY TICKETS (READ-ONLY)</div>', unsafe_allow_html=True)
    try:
        resp = requests.get(f"{API_BASE}/tickets", headers=_auth_headers(), timeout=6)
        if resp.status_code != 200:
            _render_error(_parse_api_error(resp))
            return
        tickets = resp.json().get("tickets", [])
    except requests.RequestException:
        _render_error("Unable to load personal ticket history from backend.")
        return

    if not tickets:
        st.caption("No incidents submitted under this account.")
        return

    rows = []
    for item in tickets:
        ext = item.get("extraction") or {}
        tri = item.get("triage") or {}
        rows.append(
            {
                "Ticket ID": item.get("ticket_id", ""),
                "Created (UTC)": item.get("created_at", ""),
                "Application": ext.get("app_name", ""),
                "Error Code": ext.get("error_code", ""),
                "Severity": ext.get("severity", ""),
                "Status": item.get("status", ""),
                "Cited SOP": tri.get("cited_sop", ""),
            }
        )
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)


def _render_triage_tab(user: dict[str, Any]) -> None:
    """Render Incident Triage upload, execution, results, and employee My Tickets list."""
    st.markdown('<div class="so-section-label">MULTIMODAL SCREEN CAPTURE TRIAGE</div>', unsafe_allow_html=True)
    up_col, btn_col = st.columns([3.2, 1.0], gap="medium")
    with up_col:
        uploaded_file = st.file_uploader(
            "Upload error screenshot (.png, .jpg, .jpeg)",
            type=["png", "jpg", "jpeg"],
            label_visibility="collapsed",
        )
    with btn_col:
        run_clicked = st.button(
            "Execute Triage",
            type="primary",
            use_container_width=True,
            disabled=uploaded_file is None,
        )

    if run_clicked and uploaded_file is not None:
        with st.spinner("Parsing screen..."):
            try:
                files = {
                    "file": (
                        uploaded_file.name,
                        uploaded_file.getvalue(),
                        uploaded_file.type or "image/png",
                    )
                }
                data = {
                    "user_id": str(user["user_id"]),
                    "user_role": str(user["role"]),
                }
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
                _render_error("Triage request failed. Verify FastAPI backend is running.")

    if st.session_state.get("last_triage_result"):
        _render_triage_result(st.session_state["last_triage_result"], role=str(user["role"]))

    if user["role"] == "employee":
        _render_employee_my_tickets()


def _render_escalation_queue_tab() -> None:
    """Render open escalated tickets, AI-drafted copilot playbook, and resolution workflow."""
    st.markdown('<div class="so-section-label">OPEN ESCALATION QUEUE</div>', unsafe_allow_html=True)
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
        _render_error("Unable to fetch escalated tickets from backend.")
        return

    if not tickets:
        st.markdown(
            '<div class="so-card so-mono" style="color:#22C55E;">'
            "QUEUE CLEAR: Zero open escalated incidents.</div>",
            unsafe_allow_html=True,
        )
        return

    table_rows = []
    for item in tickets:
        ext = item.get("extraction") or {}
        table_rows.append(
            {
                "ID": item.get("ticket_id", ""),
                "Time": item.get("created_at", ""),
                "User": item.get("user_id", ""),
                "App": ext.get("app_name", ""),
                "Error Code": ext.get("error_code", ""),
                "Severity": ext.get("severity", ""),
                "Reason": item.get("escalation_reason") or "ESCALATED",
            }
        )
    st.dataframe(pd.DataFrame(table_rows), use_container_width=True, hide_index=True)

    ticket_map = {str(t["ticket_id"]): t for t in tickets}
    selected_id = st.selectbox(
        "Select escalated ticket for inspection",
        options=list(ticket_map.keys()),
    )
    ticket = ticket_map[selected_id]
    ext = ticket.get("extraction") or {}
    draft = ticket.get("ai_draft")

    det_left, det_right = st.columns([1.0, 1.2], gap="medium")

    with det_left:
        st.markdown('<div class="so-section-label">SCREEN CAPTURE & TRACE</div>', unsafe_allow_html=True)
        shot_b64 = ticket.get("annotated_image_b64")
        if shot_b64:
            st.image(base64.b64decode(shot_b64), use_container_width=True)
        else:
            st.markdown(
                '<div class="so-card so-mono" style="font-size:0.78rem; color:#9CA3AF;">'
                "No stored screenshot binary attached to this historical record.</div>",
                unsafe_allow_html=True,
            )

        trace_obj = {
            "ticket_id": ticket.get("ticket_id"),
            "user_id": ticket.get("user_id"),
            "escalation_reason": ticket.get("escalation_reason"),
            "extraction": ext,
            "telemetry": ticket.get("telemetry"),
        }
        st.code(json.dumps(trace_obj, indent=2), language="json")

    with det_right:
        st.markdown('<div class="so-section-label">TECHNICIAN COPILOT PLAYBOOK</div>', unsafe_allow_html=True)
        if isinstance(draft, dict):
            draft_sop = str(draft.get("cited_sop", "ESCALATE_TO_IT_SUPPORT"))
            draft_conf = f"{float(draft.get('confidence', 0.0)) * 100:.0f}%"
            st.markdown(
                _pill_html("DRAFT SOP", draft_sop, "#0EA5E9")
                + _pill_html("CONFIDENCE", draft_conf, "#0EA5E9"),
                unsafe_allow_html=True,
            )
            st.markdown(
                f'<div class="so-card">'
                f'<div class="so-section-label">ASSESSED ROOT CAUSE</div>'
                f'<div style="font-size:0.88rem;">{html.escape(str(draft.get("root_cause", "")))}</div>'
                f"</div>",
                unsafe_allow_html=True,
            )
            draft_steps = draft.get("remediation_steps") or []
            if draft_steps:
                st.markdown('<div class="so-section-label">DRAFT ACTION PLAN</div>', unsafe_allow_html=True)
                st.markdown("\n".join(f"{i}. {s}" for i, s in enumerate(draft_steps, start=1)))

            draft_cmd = str(draft.get("executable_command", "")).strip()
            if draft_cmd:
                st.markdown('<div class="so-section-label">DRAFT CLI COMMAND</div>', unsafe_allow_html=True)
                st.code(draft_cmd, language="bash")
        else:
            st.markdown(
                '<div class="so-card so-mono" style="font-size:0.8rem; color:#9CA3AF;">'
                "AI draft playbook pending or unavailable for this ticket.</div>",
                unsafe_allow_html=True,
            )

        st.markdown('<div class="so-section-label">RESOLVE INCIDENT</div>', unsafe_allow_html=True)
        notes = st.text_area(
            "Resolution Notes",
            placeholder="Document root cause verification, IAM policy update, or user remediation action taken.",
            key=f"resolve_notes_{selected_id}",
            height=95,
        )
        if st.button("Mark Resolved", type="primary", key=f"resolve_btn_{selected_id}"):
            if not notes.strip():
                _render_error("Resolution notes are required before closing an escalated ticket.")
            else:
                try:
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
                except requests.RequestException:
                    _render_error("Failed to update ticket status.")


def _render_knowledge_base_tab() -> None:
    """Render indexed SOP runbooks, upload/re-index form, and per-document delete controls."""
    st.markdown('<div class="so-section-label">UPLOAD & RE-INDEX RUNBOOK</div>', unsafe_allow_html=True)
    with st.form("kb_upload_form", clear_on_submit=True):
        f_col, r_col, b_col = st.columns([2.4, 1.1, 1.1], gap="medium")
        with f_col:
            sop_file = st.file_uploader("SOP File (.md or .pdf)", type=["md", "pdf"])
        with r_col:
            access_level = st.selectbox("Access Level", options=["employee", "it_support"])
        with b_col:
            st.markdown('<div style="height:1.72rem;"></div>', unsafe_allow_html=True)
            upload_btn = st.form_submit_button("Upload and Re-index", type="primary", use_container_width=True)

        if upload_btn:
            if sop_file is None:
                _render_error("Select a .md or .pdf runbook file before uploading.")
            else:
                try:
                    files = {
                        "file": (
                            sop_file.name,
                            sop_file.getvalue(),
                            sop_file.type or "application/octet-stream",
                        )
                    }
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
                except requests.RequestException:
                    _render_error("Runbook upload failed due to backend connection error.")

    st.markdown('<div class="so-section-label">INDEXED RUNBOOKS</div>', unsafe_allow_html=True)
    try:
        resp = requests.get(f"{API_BASE}/knowledge", headers=_auth_headers(), timeout=6)
        if resp.status_code != 200:
            _render_error(_parse_api_error(resp))
            return
        sources = resp.json().get("sources", [])
    except requests.RequestException:
        _render_error("Unable to query indexed runbooks from backend.")
        return

    if not sources:
        st.caption("Knowledge base is empty. Upload a .md or .pdf runbook above.")
        return

    for item in sources:
        src = str(item["source"])
        lvl = str(item["access_level"])
        chunks = int(item["chunk_count"])
        c1, c2, c3, c4 = st.columns([2.5, 1.2, 1.0, 0.9], gap="small")
        with c1:
            st.markdown(f'<div class="so-mono" style="padding-top:0.35rem;">{html.escape(src)}</div>', unsafe_allow_html=True)
        with c2:
            st.markdown(_pill_html("ACCESS", lvl, lvl), unsafe_allow_html=True)
        with c3:
            st.markdown(f'<div class="so-mono" style="padding-top:0.35rem; color:#9CA3AF;">{chunks} chunks</div>', unsafe_allow_html=True)
        with c4:
            if st.button("Delete", key=f"del_sop_{src}", use_container_width=True):
                try:
                    del_resp = requests.delete(
                        f"{API_BASE}/knowledge/{src}",
                        headers=_auth_headers(),
                        timeout=8,
                    )
                    if del_resp.status_code == 200:
                        st.rerun()
                    else:
                        _render_error(_parse_api_error(del_resp))
                except requests.RequestException:
                    _render_error(f"Failed to delete {src}.")


def _render_telemetry_tab() -> None:
    """Render deflection metrics, per-stage latency percentiles, bar chart, and escalation stats."""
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

    st.markdown('<div class="so-section-label" style="margin-top:0.8rem;">STAGE LATENCY PERCENTILES (MS)</div>', unsafe_allow_html=True)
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
    chart_col, esc_col = st.columns([1.65, 1.0], gap="medium")

    with chart_col:
        st.markdown('<div class="so-section-label">PER-REQUEST STAGE LATENCY (MS)</div>', unsafe_allow_html=True)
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
        st.markdown('<div class="so-section-label">ESCALATION BREAKDOWN</div>', unsafe_allow_html=True)
        breakdown = data.get("escalation_breakdown") or {}
        if breakdown:
            esc_df = pd.DataFrame(
                [{"Reason": k, "Count": v} for k, v in sorted(breakdown.items())]
            )
            st.dataframe(esc_df, use_container_width=True, hide_index=True)
        else:
            st.caption("No escalated incidents recorded.")

    if recent:
        st.markdown('<div class="so-section-label">RECENT REQUEST SPANS</div>', unsafe_allow_html=True)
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
    """Entrypoint rendering login or role-authorized Incident Console."""
    _init_session_state()
    api_online, health_data = _fetch_health()

    user = st.session_state.get("auth_user")
    if not user:
        _render_login_view(api_online=api_online)
        return

    _render_sidebar(user=user, api_online=api_online, health_data=health_data)

    if not api_online:
        _render_error(
            f"Backend API offline at {BACKEND_URL}. Start FastAPI with: "
            "uvicorn backend.main:app --reload --port 8000"
        )

    role = str(user["role"])
    if role == "employee":
        tab_labels = ["Incident Triage"]
    elif role == "it_support":
        tab_labels = ["Incident Triage", "Escalation Queue"]
    else:
        tab_labels = ["Incident Triage", "Escalation Queue", "Knowledge Base", "System Telemetry"]

    tabs = st.tabs(tab_labels)
    for label, tab_container in zip(tab_labels, tabs):
        with tab_container:
            if label == "Incident Triage":
                _render_triage_tab(user=user)
            elif label == "Escalation Queue":
                _render_escalation_queue_tab()
            elif label == "Knowledge Base":
                _render_knowledge_base_tab()
            elif label == "System Telemetry":
                _render_telemetry_tab()


if __name__ == "__main__":
    main()