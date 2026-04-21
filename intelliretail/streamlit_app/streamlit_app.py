"""
IntelliRetail — Dual-Portal Streamlit UI
==========================================
This file powers the entire frontend.  It is split into 5 clear sections:

  1. Setup       – imports, config, reusable HTTP helpers, shared CSS
  2. Auth        – login / register page (shown when not logged in)
  3. Vendor Portal – Reports, Bestsellers, Complaints, Inventory, Pricing
  4. Customer Portal – Top Products, Search, AI Chat, Rate, Complaint, Price Check
  5. Main Router  – decides which portal to show based on login state + role

Each page function is self-contained and only calls helper functions defined
in Section 1, making the code easy to read and explain.
"""

# ─── SECTION 1: SETUP ────────────────────────────────────────────────────────
import json
import os
from pathlib import Path
from typing import Optional

import httpx
import plotly.graph_objects as go
import streamlit as st
from PIL import Image

# Backend base URL — override with BACKEND_URL env variable if needed.
BASE_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000")
try:
    BASE_URL = st.secrets.get("BACKEND_URL", BASE_URL)
except Exception:
    pass

# ── Page config (must be the very first Streamlit call) ──────────────────────
st.set_page_config(
    page_title="IntelliRetail",
    page_icon="🛍️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Optional logo in sidebar ──────────────────────────────────────────────────
_logo = Path(__file__).parent.parent / "assets" / "logo.png"
if _logo.exists():
    st.sidebar.image(Image.open(_logo), width=130)
else:
    st.sidebar.markdown("## 🛍️ IntelliRetail")

# ── Persistent global sidebar: AI Query (visible even on login page) ──────────
st.sidebar.markdown("---")
if st.sidebar.button(
    "🔎 AI Data Query",
    key="global_sql_sidebar_btn",
    width='stretch',
    help="Ask any question about your data in plain English",
):
    st.session_state["show_global_sql"] = not st.session_state.get("show_global_sql", False)
    st.rerun()
st.sidebar.markdown("")

# ── Shared CSS: badge colours, KPI cards, product cards ──────────────────────
st.markdown("""
<style>
  /* ── Base Resets & Transitions ── */
  * { box-sizing: border-box; }

  /* ── Badges ── */
  .badge          { padding:3px 10px; border-radius:12px; font-size:13px;
                    font-weight:600; display:inline-block; }
  .badge-green    { background:#d4edda; color:#155724; }
  .badge-yellow   { background:#fff3cd; color:#856404; }
  .badge-red      { background:#f8d7da; color:#721c24; }
  .badge-blue     { background:#cce5ff; color:#004085; }
  .badge-purple   { background:#e2d9f3; color:#4a1f8c; }
  .badge-gray     { background:#e9ecef; color:#495057; }

  /* ── Product Cards ── */
  .product-card   { background:#fff; border:1px solid #dee2e6; border-radius:12px;
                    padding:16px; margin-bottom:14px; height:100%;
                    box-shadow:0 2px 6px rgba(0,0,0,.06);
                    transition:box-shadow .2s ease, transform .2s ease; }
  .product-card:hover { box-shadow:0 6px 18px rgba(0,0,0,.12); transform:translateY(-2px); }
  .product-title  { font-size:15px; font-weight:700; margin-bottom:4px; }
  .product-price  { font-size:20px; font-weight:700; color:#28a745; margin:6px 0; }
  .product-meta   { font-size:12px; color:#888; }

  /* ── Verdict / P&L Cards ── */
  .verdict-card   { padding:20px; border-radius:12px; margin:10px 0;
                    box-shadow:0 2px 8px rgba(0,0,0,.07); }

  /* ── KPI Row ── */
  .kpi-row        { display:flex; gap:16px; flex-wrap:wrap; margin:12px 0; }
  .kpi-box        { flex:1; min-width:120px; background:linear-gradient(135deg,#f8f9fa,#ffffff);
                    border:1px solid #e9ecef; border-radius:10px; padding:16px;
                    text-align:center; box-shadow:0 2px 6px rgba(0,0,0,.05);
                    transition:box-shadow .2s ease; }
  .kpi-box:hover  { box-shadow:0 4px 14px rgba(0,0,0,.1); }
  .kpi-value      { font-size:26px; font-weight:700; color:#0d6efd; }
  .kpi-label      { font-size:12px; color:#666; margin-top:4px; }

  /* ── SQL Query Panel ── */
  .sql-panel      { background:#0f1117; border-radius:10px; padding:16px 20px;
                    border-left:4px solid #0d6efd; margin:12px 0; }
  .sql-panel code { color:#e6db74; font-size:13px; font-family:'Courier New',monospace;
                    white-space:pre-wrap; word-break:break-all; }
  .guardrail-bar  { display:flex; align-items:center; gap:10px; flex-wrap:wrap;
                    background:#f0fff4; border:1px solid #c3e6cb; border-radius:8px;
                    padding:10px 14px; margin-bottom:12px; }
  .guardrail-icon { font-size:18px; }
  .guardrail-text { font-size:13px; color:#155724; font-weight:500; }
  .blocked-tag    { background:#f8d7da; color:#721c24; border-radius:6px;
                    padding:2px 8px; font-size:11px; font-weight:600;
                    font-family:'Courier New',monospace; }
  .sql-result-box { background:#fff; border:1px solid #dee2e6; border-radius:10px;
                    padding:18px; margin-top:14px;
                    box-shadow:0 2px 8px rgba(0,0,0,.06); }
  .sql-summary    { font-size:15px; line-height:1.7; color:#1a1a2e; }
  .query-chip     { display:inline-block; background:#eef2ff; color:#3730a3;
                    border:1px solid #c7d2fe; border-radius:20px; padding:4px 12px;
                    font-size:12px; margin:3px; cursor:pointer; }

  /* ── Sidebar polish ── */
  section[data-testid="stSidebar"] { background:linear-gradient(180deg,#1e1e2e 0%,#16213e 100%); }
  section[data-testid="stSidebar"] * { color:#e0e0e0 !important; }
  section[data-testid="stSidebar"] .stRadio label { font-size:14px !important; }
</style>
""", unsafe_allow_html=True)


# ── HTTP Helper functions ────────────────────────────────────────────────────

def _headers() -> dict:
    """Return Authorization header if the user is logged in."""
    token = st.session_state.get("token", "")
    return {"Authorization": f"Bearer {token}"} if token else {}


def _get(path: str, params: dict | None = None, timeout: float = 15.0) -> Optional[dict]:
    """
    Make an authenticated GET request to the backend.
    Returns parsed JSON on success, or None on failure (also shows st.error).
    """
    try:
        resp = httpx.get(
            f"{BASE_URL}{path}",
            headers=_headers(),
            params=params or {},
            timeout=timeout,
        )
        resp.raise_for_status()
        return resp.json()
    except httpx.HTTPStatusError as e:
        st.error(f"API {e.response.status_code}: {e.response.text[:300]}")
        return None
    except Exception as e:
        st.error(f"Connection error: {e}")
        return None


def _post(
    path: str,
    json_data: dict | None = None,
    form_data: dict | None = None,
    files: dict | None = None,
    timeout: float = 30.0,
) -> Optional[dict]:
    """
    Make an authenticated POST request.
    Supports JSON body, form data (for multipart), and file uploads.
    """
    try:
        if files:
            # multipart/form-data — used for complaint photo + report CSV upload
            resp = httpx.post(
                f"{BASE_URL}{path}",
                headers=_headers(),
                data=form_data or {},
                files=files,
                timeout=timeout,
            )
        elif form_data:
            resp = httpx.post(
                f"{BASE_URL}{path}",
                headers=_headers(),
                data=form_data,
                timeout=timeout,
            )
        else:
            resp = httpx.post(
                f"{BASE_URL}{path}",
                headers=_headers(),
                json=json_data or {},
                timeout=timeout,
            )
        resp.raise_for_status()
        return resp.json()
    except httpx.HTTPStatusError as e:
        st.error(f"API {e.response.status_code}: {e.response.text[:300]}")
        return None
    except Exception as e:
        st.error(f"Connection error: {e}")
        return None


def _patch(path: str, json_data: dict, timeout: float = 15.0) -> Optional[dict]:
    """Make an authenticated PATCH request and return the JSON response."""
    try:
        resp = httpx.patch(
            f"{BASE_URL}{path}",
            headers=_headers(),
            json=json_data,
            timeout=timeout,
        )
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        st.error(f"Request failed: {e}")
        return None


def _stars(rating: float) -> str:
    """Convert a numeric rating (0–5) to star emoji string."""
    full = round(rating)
    return "⭐" * full + "☆" * (5 - full)


def _render_report(rpt: dict, pl_data: dict | None = None) -> None:
    """Render one sales report: KPIs, AI bullet insights, product table, Plotly chart, and P&L analysis."""
    kpis = rpt.get("kpis", {})

    # ── KPI cards ─────────────────────────────────────────────────────────────
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("💰 Revenue",     f"₹{kpis.get('total_revenue', 0):,.2f}")
    col2.metric("🛒 Orders",       kpis.get("total_orders", 0))
    col3.metric("📦 Avg Order",   f"₹{kpis.get('avg_order_value', 0):,.2f}")
    # Show top product name only (truncate if UUID or very long)
    top_prod = kpis.get("top_product", "N/A")
    if len(top_prod) > 30:
        top_prod = top_prod[:27] + "..."
    col4.metric("🏆 Top Product", top_prod)

    # ── AI extraction notes (shown for uploaded invoices) ─────────────────────
    notes = (rpt.get("top_products") or {}).get("notes") if isinstance(rpt.get("top_products"), dict) else None
    if notes:
        st.info(f"🤖 **AI reading note:** {notes}")

    # ── Product breakdown table ────────────────────────────────────────────────
    products = []
    tp = rpt.get("top_products")
    if isinstance(tp, dict):
        products = tp.get("products", [])
    elif isinstance(tp, list):
        products = tp

    if products:
        st.markdown("#### 📦 Product Breakdown")
        table_rows = []
        for p in products:
            rev = p.get("revenue", 0)
            table_rows.append({
                "Product":  p.get("name", "—"),
                "Units":    p.get("units", 0),
                "Revenue":  f"₹{float(rev):,.2f}",
            })
        st.dataframe(table_rows, width='stretch', hide_index=True)

    # ── Daily revenue trend (line + bar combo chart) ──────────────────────────
    daily = tp.get("daily_trend", []) if isinstance(tp, dict) else []
    if daily:
        st.markdown("#### 📅 Daily Revenue Trend")
        dates    = [d["date"]    for d in daily]
        revenues = [d["revenue"] for d in daily]
        orders_d = [d["orders"]  for d in daily]
        fig_trend = go.Figure()
        fig_trend.add_trace(go.Scatter(
            x=dates, y=revenues,
            name="Revenue (₹)", mode="lines+markers",
            line=dict(color="#0d6efd", width=2),
            fill="tozeroy", fillcolor="rgba(13,110,253,0.1)",
        ))
        fig_trend.add_trace(go.Bar(
            x=dates, y=orders_d,
            name="Orders", yaxis="y2",
            marker_color="rgba(40,167,69,0.5)",
        ))
        fig_trend.update_layout(
            xaxis_title="Date",
            yaxis=dict(title="Revenue (₹)", tickprefix="₹"),
            yaxis2=dict(title="Orders", overlaying="y", side="right"),
            legend=dict(orientation="h", y=1.1),
            height=300, margin=dict(t=20, b=20),
        )
        st.plotly_chart(fig_trend, width='stretch',
                        key=f"trend_{rpt.get('id', id(rpt))}")

    # ── AI insights bullets ────────────────────────────────────────────────────
    insights = rpt.get("insights", [])
    if insights:
        st.markdown("#### 🔍 AI Insights")
        for bullet in insights:
            st.markdown(f"• {bullet}")

    # ── Plotly chart ──────────────────────────────────────────────────────────
    chart_json = rpt.get("chart_json", {})
    if chart_json and isinstance(chart_json, dict) and chart_json.get("data"):
        try:
            fig = go.Figure(chart_json)
            st.plotly_chart(fig, width='stretch', key=f"chart_{rpt.get('id', id(rpt))}")
        except Exception:
            pass

    # ── Profit & Loss Analysis ────────────────────────────────────────────────
    report_id = str(rpt.get("id", ""))
    pl = pl_data  # caller may pass pre-fetched P&L

    # Auto-fetch if not provided and we have an ID
    if not pl and report_id:
        pl_key = f"pl_{report_id}"
        if pl_key not in st.session_state:
            with st.spinner("🤖 Running Profit & Loss analysis…"):
                fetched_pl = _get(f"/vendor/reports/{report_id}/profit-loss")
            if fetched_pl:
                st.session_state[pl_key] = fetched_pl
        pl = st.session_state.get(pl_key)

    if pl:
        st.markdown("---")
        st.markdown("#### 💹 Profit & Loss Analysis")

        verdict  = pl.get("verdict", "break_even")
        margin   = float(pl.get("estimated_margin_pct", 0))
        conf     = pl.get("confidence", "medium")
        summary  = pl.get("summary", "")
        suggs    = pl.get("suggestions", [])
        top_p    = pl.get("top_performers", [])
        under_p  = pl.get("underperformers", [])

        VERDICT_MAP = {
            "profit":      ("#d4edda", "#155724", "#28a745", "📈 Profitable"),
            "loss":        ("#f8d7da", "#721c24", "#dc3545", "📉 Operating at Loss"),
            "break_even":  ("#fff3cd", "#856404", "#ffc107", "⚖️ Break-Even"),
        }
        bg, fg, border, v_label = VERDICT_MAP.get(verdict, ("#f8f9fa", "#333", "#ccc", "Unknown"))
        margin_sign = "+" if margin >= 0 else ""

        st.markdown(f"""
<div class="verdict-card" style="background:{bg};border-left:6px solid {border};padding:20px;border-radius:10px;">
  <div style="font-size:22px;font-weight:700;color:{fg};">{v_label}</div>
  <div style="font-size:32px;font-weight:800;color:{fg};margin:6px 0;">
    {margin_sign}{margin:.1f}% Estimated Margin
  </div>
  <div style="font-size:13px;color:{fg};opacity:.7;">Confidence: {conf.upper()}</div>
  <p style="margin-top:10px;color:{fg};font-size:14px;">{summary}</p>
</div>""", unsafe_allow_html=True)

        col_top, col_under = st.columns(2)
        if top_p:
            with col_top:
                st.markdown("**🌟 Top Performers**")
                for t in top_p:
                    st.markdown(f"• {t}")
        if under_p:
            with col_under:
                st.markdown("**⚠️ Needs Attention**")
                for u in under_p:
                    st.markdown(f"• {u}")

        if suggs:
            st.markdown("**💡 AI Suggestions to Improve Profitability**")
            for i, s in enumerate(suggs, 1):
                st.markdown(f"{i}. {s}")


# ─── SECTION 2: AUTH ─────────────────────────────────────────────────────────

def show_login_page() -> None:
    """
    Show the login / register screen.
    On success, sets st.session_state: token, role, user_id.
    """
    st.title("🛍️ Welcome to IntelliRetail")
    st.markdown("Your AI-powered dual-portal retail management platform.")

    tab_login, tab_register = st.tabs(["🔐 Login", "📝 Register"])

    # ── Login tab ────────────────────────────────────────────────────────────
    with tab_login:
        st.subheader("Log in to your account")

        # Show demo credentials so users always know what to try.
        with st.expander("🔑 Demo / Test Credentials (click to expand)", expanded=True):
            st.markdown("""
| Role | Email | Password |
|------|-------|----------|
| 🏪 Vendor 1 | `vendor1@intelliretail.in` | `password123` |
| 🏪 Vendor 2 | `vendor2@intelliretail.in` | `password123` |
| 🏪 Vendor 3 | `vendor3@intelliretail.in` | `password123` |

> **Not working?** Make sure you ran `python run.py --seed` first so these accounts exist.
""")

        email    = st.text_input("Email",    key="login_email")
        password = st.text_input("Password", key="login_password", type="password")

        if st.button("Login", key="login_btn", width='stretch'):
            if email and password:
                with st.spinner("Logging in…"):
                    try:
                        resp = httpx.post(
                            f"{BASE_URL}/auth/login",
                            json={"email": email, "password": password},
                            timeout=10.0,
                        )
                        if resp.status_code == 401:
                            st.error("❌ Wrong email or password.")
                        elif resp.status_code == 422:
                            # Pydantic validation error — show exactly what failed
                            detail = resp.json().get("detail", resp.text)
                            st.error(f"❌ Validation error: {detail}")
                        elif not resp.is_success:
                            st.error(f"❌ Server error {resp.status_code}: {resp.text[:300]}")
                        else:
                            data = resp.json()
                            st.session_state.token   = data["access_token"]
                            st.session_state.role    = data["role"]
                            st.session_state.user_id = data["user_id"]
                            st.session_state.user_email = email  # Store email for display
                            st.success(f"✅ Logged in as {data['role']}.")
                            st.rerun()
                    except httpx.ConnectError:
                        st.error(
                            "❌ Cannot reach the backend server. "
                            f"Make sure `python run.py` is running at **{BASE_URL}**."
                        )
                    except Exception as e:
                        st.error(f"❌ Login failed: {e}")
            else:
                st.warning("Please enter both email and password.")

    # ── Register tab ─────────────────────────────────────────────────────────
    with tab_register:
        st.subheader("Create a new account")
        name         = st.text_input("Full Name", key="reg_name")
        reg_email    = st.text_input("Email",     key="reg_email")
        reg_password = st.text_input("Password",  key="reg_password", type="password")
        reg_role     = st.radio("Account type", ["customer", "vendor"],
                                horizontal=True, key="reg_role")

        # Show relevant extra fields based on the selected role
        phone      = ""
        store_name = ""
        store_id   = ""
        if reg_role == "customer":
            phone = st.text_input("Phone number", key="reg_phone")
        else:
            store_name = st.text_input("Store Name", key="reg_store_name")
            store_id   = st.text_input("Store ID",   key="reg_store_id")

        if st.button("Create Account", key="reg_btn", width='stretch'):
            if name and reg_email and reg_password:
                with st.spinner("Creating account…"):
                    payload = {
                        "name": name, "email": reg_email,
                        "password": reg_password, "role": reg_role,
                        "phone": phone, "store_name": store_name, "store_id": store_id,
                    }
                    try:
                        resp = httpx.post(f"{BASE_URL}/auth/register", json=payload, timeout=10.0)
                        resp.raise_for_status()
                        st.success("✅ Account created! Please log in.")
                    except httpx.HTTPStatusError as e:
                        st.error(f"Registration failed: {e.response.text[:200]}")
                    except Exception as e:
                        st.error(f"Error: {e}")
            else:
                st.warning("Please fill in all required fields.")


# ─── SECTION 3: VENDOR PORTAL ─────────────────────────────────────────────────

def vendor_reports() -> None:
    """
    Vendor — Sales Reports page.
    Upload a CSV invoice file and let Groq AI read and summarise it.
    Past reports are listed below with charts and 5 AI bullet insights.
    """
    st.header("📈 Sales Reports")
    st.caption(
        "Upload your CSV invoice for instant AI-powered analysis. "
        "Orders and inventory will be updated automatically."
    )

    # ── Upload CSV invoice ──────────────────────────────────────────────
    col_left, col_right = st.columns([2, 1])
    
    with col_left:
        st.subheader("📤 Upload Invoice CSV")
        st.caption(
            "Your CSV **must** have at least one column containing "
            "revenue / price / amount / quantity."
        )

        uploaded = st.file_uploader(
            "Upload your CSV file", type=["csv"], key="rpt_file_upload"
        )
    
    with col_right:
        st.subheader("📋 Sample Template")
        # Provide a sample template the user can download.
        SAMPLE_CSV = (
            "product_name,quantity,unit_price,revenue,date\n"
            "Bluetooth Speaker,3,1299.00,3897.00,2026-04-10\n"
            "Air Fryer,2,2499.00,4998.00,2026-04-11\n"
            "Cotton T-Shirt,5,499.00,2495.00,2026-04-12\n"
        )
        st.download_button(
            "⬇️ Download Template",
            data=SAMPLE_CSV,
            file_name="sample_invoice.csv",
            mime="text/csv",
            key="sample_dl",
            width='stretch',
        )
        st.error("⚠️ **IMPORTANT:** Use `product_name` NOT `product_id`!")
        st.info("💡 Product names like 'Speaker', 'Laptop' (not UUIDs)")
    
    if uploaded:

        if uploaded:
            import pandas as pd
            try:
                preview_df = pd.read_csv(uploaded, nrows=5)
                uploaded.seek(0)
                st.markdown("**Preview (first 5 rows):**")
                st.dataframe(preview_df, width='stretch')

                cols_lower = [c.lower().strip() for c in preview_df.columns.tolist()]
                FINANCIAL = {"revenue","amount","total","price","unit_price",
                              "value","income","sales","subtotal","net","gross",
                              "cost","paid","total_amount","charges","sale_price"}
                QUANTITY  = {"quantity","qty","units","count","volume","sold"}
                good_cols = [c for c in cols_lower if c in FINANCIAL or c in QUANTITY]
                bad_only  = not good_cols

                if bad_only:
                    st.error(
                        f"❌ Columns detected: `{'`, `'.join(preview_df.columns.tolist())}`. "
                        "None contain revenue or quantity data.\n\n"
                        "**Please add at least one of:** `revenue`, `amount`, `total`, "
                        "`price`, `unit_price`, `quantity`, or `qty` to your CSV.\n\n"
                        "Download the sample template above for the correct format."
                    )
                else:
                    st.success(f"✅ Usable columns found: `{'`, `'.join(good_cols)}`")

                    if st.button("📤 Upload & Analyse", key="rpt_upload_btn", width='stretch'):
                        uploaded.seek(0)
                        with st.spinner("Groq AI is reading your invoice… (may take ~30 s)"):
                            result = _post(
                                "/vendor/reports/upload",
                                files={"file": (uploaded.name, uploaded.getvalue(), "text/csv")},
                                timeout=120.0,
                            )
                        if result:
                            st.session_state["vendor_rpt_result"] = result
                            # Clear cached data so bestsellers and inventory update
                            rpt_id = str(result.get("id", ""))
                            if rpt_id:
                                st.session_state.pop(f"pl_{rpt_id}", None)
                            st.session_state.pop("best_items", None)
                            st.session_state.pop("inv_items", None)
                            st.session_state.pop("dashboard_data", None)
                            st.session_state.pop("vendor_complaints", None)  # Refresh complaints too
                            st.success("✅ Invoice uploaded! Orders created, inventory updated, bestsellers refreshed.")
                            st.rerun()
            except Exception as e:
                st.error(f"Could not read CSV: {e}")

    # ── Show the most recently generated / uploaded report ──────────────────
    if st.session_state.get("vendor_rpt_result"):
        st.divider()
        _rpt_stored = st.session_state["vendor_rpt_result"]
        _hdr, _clr = st.columns([5, 1])
        _hdr.success("✅ Latest Report — P&L analysis runs automatically below")
        if _clr.button("🗑️ Clear", key="rpt_clear_btn"):
            _rid = str(_rpt_stored.get("id", ""))
            st.session_state.pop("vendor_rpt_result", None)
            if _rid:
                st.session_state.pop(f"pl_{_rid}", None)
            st.rerun()
        _render_report(_rpt_stored)

    # ── Past reports list ─────────────────────────────────────────────────────
    st.divider()
    st.subheader("📋 Past Reports")
    if st.button("🔃 Load Past Reports", key="rpt_list_btn"):
        with st.spinner("Loading…"):
            reports = _get("/vendor/reports")
        if reports:
            for rpt in reports:
                label = (
                    f"📋 {rpt.get('period_start')} → {rpt.get('period_end')}"
                    f"  |  created {str(rpt.get('created_at', ''))[:10]}"
                )
                with st.expander(label):
                    _render_report(rpt)
        elif reports is not None:
            st.info("No past reports found. Generate one above!")


def vendor_bestsellers() -> None:
    """
    Vendor — Best-Seller Leaderboard.
    Products are scored using: score = 0.6 × units_sold + 0.4 × avg_rating × 20.
    Top 3 get Gold / Silver / Bronze medals.
    """
    st.header("🏆 Best-Seller Leaderboard")
    st.caption("Score formula: **60 % units sold  +  40 % average rating × 20**")

    # Auto-load on first visit — only cache on success so failures are retried
    # Always show refresh button at top
    if st.button("🔃 Refresh Leaderboard", key="best_load_btn", width='stretch'):
        st.session_state.pop("best_items", None)  # Force clear cache first
        st.session_state.pop("best_last_fetch", None)
        with st.spinner("Fetching latest data from database…"):
            _fetched = _get("/vendor/bestsellers")
        if _fetched is not None:
            st.session_state["best_items"] = _fetched
            st.session_state["best_last_fetch"] = True
            if _fetched:
                st.success(f"✅ Loaded {len(_fetched)} products from database")
            else:
                st.warning("⚠️ No products with sales yet. Upload invoices or record manual sales to see bestsellers.")
            st.rerun()
        else:
            st.error("⚠️ Could not connect to backend. Check if the server is running.")
    
    if "best_items" not in st.session_state:
        with st.spinner("Loading leaderboard…"):
            _fetched = _get("/vendor/bestsellers")
        if _fetched is not None:
            st.session_state["best_items"] = _fetched
            if not _fetched:
                st.warning("⚠️ API returned empty list. Your products may not have any sales yet.")
        else:
            st.error("⚠️ Could not load leaderboard. Check the backend is running, then click Refresh.")
            st.info("🔍 Debug: API call to /vendor/bestsellers returned None (likely connection error)")

    items = st.session_state.get("best_items")
    if items is None:
        return  # waiting for first load
    if not items:
        st.info("ℹ️ No leaderboard data yet — check back once orders have been placed.")
        return

    MEDALS = {1: "🥇 Gold", 2: "🥈 Silver", 3: "🥉 Bronze"}

    table_rows = []
    for item in items:
        rank  = item["rank"]
        medal = MEDALS.get(rank, f"# {rank}")
        table_rows.append({
            "Medal":      medal,
            "Product":    item["product_name"],
            "Units Sold": item["units_sold"],
            "Rating":     f"{item['avg_rating']:.1f} {_stars(item['avg_rating'])}",
            "Score":      f"{item['score']:.1f}",
        })

    st.dataframe(table_rows, width='stretch', hide_index=True)


def vendor_complaints() -> None:
    """
    Vendor — Complaint Inbox.
    Shows all complaints about this vendor's products.
    Vendors can filter by status / priority, read AI triage details, and reply.
    """
    st.header("📥 Complaint Inbox")
    
    # Show current vendor context
    vendor_email = st.session_state.get("user_email", "Unknown")
    st.info(f"👤 Viewing complaints for products owned by: **{vendor_email}**")

    col_s, col_p = st.columns(2)
    status_f   = col_s.selectbox(
        "Filter by status",
        ["all", "open", "in_review", "resolved", "rejected"],
        key="comp_status_filter",
    )
    priority_f = col_p.selectbox(
        "Filter by priority",
        ["all", "low", "medium", "high", "urgent"],
        key="comp_priority_filter",
    )

    params: dict = {}
    if status_f   != "all": params["status"]   = status_f
    if priority_f != "all": params["priority"] = priority_f

    # Auto-load on first visit - always fetch fresh data, no cache on initial load
    if "vendor_complaints" not in st.session_state or "comp_filters" not in st.session_state:
        st.session_state["comp_filters"] = {"status": status_f, "priority": priority_f}
        with st.spinner("Loading complaints…"):
            _fetched = _get("/vendor/complaints", params=params)
        if _fetched is not None:
            st.session_state["vendor_complaints"] = _fetched
            st.success(f"✅ Loaded {len(_fetched)} complaints")
        else:
            st.error("⚠️ Could not load complaints. Check the backend, then click Reload.")
    
    # Check if filters changed - auto-refresh
    prev_filters = st.session_state.get("comp_filters", {})
    if prev_filters.get("status") != status_f or prev_filters.get("priority") != priority_f:
        st.session_state["comp_filters"] = {"status": status_f, "priority": priority_f}
        with st.spinner("Applying filters…"):
            _fetched = _get("/vendor/complaints", params=params)
        if _fetched is not None:
            st.session_state["vendor_complaints"] = _fetched
            st.rerun()

    if st.button("🔃 Reload / Apply Filters", key="comp_load_btn", width='stretch'):
        st.session_state.pop("vendor_complaints", None)  # Force clear cache
        with st.spinner("Loading…"):
            _fetched = _get("/vendor/complaints", params=params)
        if _fetched is not None:
            st.session_state["vendor_complaints"] = _fetched
            st.success(f"✅ Loaded {len(_fetched)} complaints")
            st.rerun()

    complaints = st.session_state.get("vendor_complaints")
    if complaints is None:
        return
    if not complaints:
        st.info("ℹ️ No complaints found for your products.")
        vendor_email = st.session_state.get("user_email", "Unknown")
        st.caption(f"🔑 Logged in as: **{vendor_email}**")
        st.caption("💡 **How complaints work:**")
        st.markdown("""
        - Complaints are linked to **products**
        - You only see complaints for products **YOU own**
        - If testing: Submit complaint from Customer Portal, then log in as the vendor who owns that product
        """)
        return
        st.caption("💡 Complaints are linked to products. You only see complaints for products YOU own.")
        st.caption(f"🔑 Current vendor: **{vendor_email}**")
        st.caption("👉 If you're testing, make sure to:")
        st.markdown("""
        1. Submit complaint from **Customer Portal** for a product
        2. Check which vendor owns that product (see product details)
        3. Log in as **that specific vendor** to see the complaint
        """)
        return

    PRIORITY_ICON = {"urgent": "🔴", "high": "🟠", "medium": "🟡", "low": "🟢"}

    for comp in complaints:
        icon  = PRIORITY_ICON.get(comp.get("ai_priority", "low"), "⚪")
        title = (
            f"{icon} [{comp.get('ai_priority', '').upper()}]  "
            f"{comp.get('product_name', 'Product')} — {comp.get('complaint_type', '')}"
        )
        with st.expander(title):
            st.markdown(f"**Customer said:** {comp.get('description', '')}")
            st.markdown(f"**AI suggestion:** {comp.get('ai_suggestion', '')}")
            st.markdown(f"**Current status:** `{comp.get('status', '')}`")

            if comp.get("vendor_response"):
                st.info(f"**Your existing reply:** {comp['vendor_response']}")

            new_status = st.selectbox(
                "Update status",
                ["open", "in_review", "resolved", "rejected"],
                index=["open", "in_review", "resolved", "rejected"].index(comp.get("status", "open")),
                key=f"comp_s_{comp['id']}",
            )
            reply_text = st.text_area(
                "Write your reply to the customer",
                value=comp.get("vendor_response", ""),
                key=f"comp_r_{comp['id']}",
            )
            if st.button("💾 Save Reply", key=f"comp_save_{comp['id']}"):
                result = _patch(
                    f"/vendor/complaints/{comp['id']}",
                    {"status": new_status, "vendor_response": reply_text},
                )
                if result:
                    st.success("✅ Complaint updated!")
                    st.rerun()


def vendor_inventory() -> None:
    """
    Vendor — Inventory Intelligence.
    Shows each product with:
    • Current stock quantity
    • Units sold last 7 days
    • Predicted days until stockout (stock / daily_sales_rate)
    • Colour badge: 🟢 OK / 🟡 Low / 🔴 Critical / ⛔ Out of Stock
    • AI hint: "Restock in X days based on trend"
    • Inline stock-quantity update form
    """
    st.header("📦 Inventory Intelligence")
    st.caption("See your stock health and update quantities inline.")

    # Auto-load on first visit — only cache on success
    if "inv_items" not in st.session_state:
        with st.spinner("Loading inventory…"):
            _fetched = _get("/vendor/inventory")
        if _fetched is not None:
            st.session_state["inv_items"] = _fetched
            if not _fetched:
                st.warning("⚠️ API returned empty inventory. Make sure you have products assigned to your vendor account.")
        else:
            st.error("⚠️ Could not load inventory. Check the backend, then click Refresh.")
            st.info("🔍 Debug: API call to /vendor/inventory returned None (likely connection error)")

    if st.button("🔃 Refresh Inventory", key="inv_refresh_btn", width='stretch'):
        with st.spinner("Refreshing…"):
            _fetched = _get("/vendor/inventory")
        if _fetched is not None:
            st.session_state["inv_items"] = _fetched
            st.rerun()

    items = st.session_state.get("inv_items")
    if items is None:
        return
    if not items:
        st.info("ℹ️ No inventory items found for this vendor.")
        return

    STATUS_BADGE = {
        "ok":           '<span class="badge badge-green">🟢 OK</span>',
        "low":          '<span class="badge badge-yellow">🟡 Low</span>',
        "critical":     '<span class="badge badge-red">🔴 Critical</span>',
        "out_of_stock": '<span class="badge badge-red">⛔ Out of Stock</span>',
    }

    for item in items:
        badge = STATUS_BADGE.get(item.get("status", "ok"), "")
        days  = item.get("days_until_stockout")
        hint  = f"⏱ AI hint: Restock in ~{days:.0f} days based on sales trend." if days else ""

        with st.expander(
            f"{item.get('name')} — {item.get('category')}  |  Qty: {item.get('current_qty')}",
            expanded=(item.get("status") in {"critical", "out_of_stock"}),
        ):
            st.markdown(badge, unsafe_allow_html=True)

            col_a, col_b, col_c = st.columns(3)
            col_a.metric("Current Stock",    item.get("current_qty", 0))
            col_b.metric("Sales (7 days)",   item.get("sales_last_7_days", 0))
            col_c.metric("Days to Stockout", f"{days:.0f}" if days else "∞")

            if hint:
                st.info(hint)

            col_stock, col_sale = st.columns(2)
            
            with col_stock:
                st.markdown("**📦 Update Stock**")
                new_qty = st.number_input(
                    "New stock quantity",
                    min_value=0,
                    value=int(item.get("current_qty", 0)),
                    step=1,
                    key=f"inv_qty_{item['product_id']}",
                )
                if st.button("💾 Update Stock", key=f"inv_upd_{item['product_id']}", width='stretch'):
                    result = _patch(
                        f"/vendor/inventory/{item['product_id']}/stock",
                        {"new_quantity": new_qty},
                    )
                    if result:
                        st.success(f"✅ Stock updated to {new_qty}")
                        st.session_state.pop("inv_items", None)
                        st.session_state.pop("best_items", None)
                        st.session_state.pop("dashboard_data", None)
                        st.rerun()
            
            with col_sale:
                st.markdown("**💰 Record Sale**")
                current_stock = int(item.get("current_qty", 0))
                
                if current_stock <= 0:
                    st.warning("⚠️ Out of stock! Update stock before recording sales.")
                else:
                    sale_qty = st.number_input(
                        "Units to sell",
                        min_value=1,
                        max_value=current_stock,
                        value=1,
                        step=1,
                        key=f"inv_sale_qty_{item['product_id']}",
                        help="This will create an order and reduce inventory automatically"
                    )
                    customer_name = st.text_input(
                        "Customer name (optional)",
                        key=f"inv_cust_{item['product_id']}",
                        placeholder="Walk-in customer"
                    )
                    if st.button("✅ Record Sale", key=f"inv_sale_{item['product_id']}", width='stretch'):
                        if sale_qty > item.get("current_qty", 0):
                            st.error(f"❌ Not enough stock! Only {item.get('current_qty', 0)} units available.")
                        else:
                            result = _post(
                                f"/vendor/inventory/{item['product_id']}/record-sale",
                                json_data={"quantity": sale_qty, "customer_name": customer_name or None},
                            )
                            if result:
                                st.success(f"✅ {result.get('message')}")
                                st.info(f"💵 Total: ₹{result.get('total_amount', 0):,.2f} | Stock remaining: {result.get('remaining_stock', 0)} units")
                                if result.get('alert_created'):
                                    st.warning("⚠️ Low stock alert created!")
                                st.session_state.pop("inv_items", None)
                                st.session_state.pop("best_items", None)
                                st.session_state.pop("dashboard_data", None)
                                st.rerun()


def vendor_pricing() -> None:
    """
    Vendor — Smart Pricing Control.
    For each product the vendor can:
    1. Manually set a new price.
    2. Click 'Suggest Discount' and Groq AI recommends the best discount %
       and a suggested price to maximise conversions.
    """
    st.header("💰 Smart Pricing Control")
    st.caption(
        "Manually update prices, or let AI suggest the best discount "
        "to increase conversions without hurting profitability."
    )

    # Auto-load on first visit — only cache on success
    if "price_items" not in st.session_state:
        with st.spinner("Loading products…"):
            _fetched = _get("/vendor/inventory")
        if _fetched is not None:
            st.session_state["price_items"] = _fetched
            if not _fetched:
                st.warning("⚠️ API returned empty product list. Make sure you have products assigned to your vendor account.")
        else:
            st.error("⚠️ Could not load products. Check the backend, then click Refresh.")
            st.info("🔍 Debug: API call to /vendor/inventory returned None (likely connection error)")

    if st.button("🔃 Refresh Products", key="price_load_btn", width='stretch'):
        with st.spinner("Refreshing…"):
            _fetched = _get("/vendor/inventory")
        if _fetched is not None:
            st.session_state["price_items"] = _fetched
            st.rerun()

    items = st.session_state.get("price_items")
    if items is None:
        return
    if not items:
        st.info("ℹ️ No products found for this vendor.")
        return

    for item in items:
        pid = item["product_id"]
        cur_price = float(item.get("price", 0))
        with st.expander(f"🏷️  {item['name']}  — {item['category']}  |  Current: ₹{cur_price:,.2f}"):
            col_price, col_btn = st.columns([3, 1])
            new_price = col_price.number_input(
                "New price (₹)",
                min_value=0.01,
                value=cur_price,
                step=0.5,
                key=f"price_val_{pid}",
            )
            if col_btn.button("Set Price", key=f"price_set_{pid}"):
                result = _patch(f"/vendor/pricing/{pid}", {"new_price": float(new_price)})
                if result:
                    st.success(result.get("message", "✅ Price updated!"))
                    st.session_state.pop("price_items", None)  # force reload

            if st.button("🤖 Suggest Attractive Discount", key=f"price_suggest_{pid}"):
                with st.spinner("Groq AI is predicting the best discount…"):
                    suggestion = _get(f"/vendor/pricing/{pid}/suggest")
                if suggestion:
                    disc        = suggestion.get("discount_pct", 0)
                    sug_price   = suggestion.get("suggested_price", 0)
                    reason      = suggestion.get("reason", "")
                    current     = suggestion.get("current_price", 0)
                    st.success(
                        f"💡 Recommended **{disc}% discount** "
                        f"→ ₹{current:.2f} **→ ₹{sug_price:.2f}**"
                    )
                    st.caption(f"Reason: {reason}")


# ── Text-to-SQL Vendor Query page ─────────────────────────────────────────────
_EXAMPLE_QUERIES = [
    "What are my top 5 products by revenue this month?",
    "How many orders were placed in the last 7 days?",
    "Which product has the lowest stock right now?",
    "Show average rating for each of my products",
    "How many complaints are still open for my products?",
    "What is my total revenue for this year?",
]

_BLOCKED_KEYWORDS = ["INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE",
                     "TRUNCATE", "GRANT", "REVOKE", "EXEC", "PG_"]


def vendor_text_sql() -> None:
    """
    Natural-language → SQL query page for vendors.
    Guardrails:
      • Blocked keywords list shown upfront
      • Question keyword check on the frontend before sending
      • Backend _is_safe() + keyword blocklist as server-side guardrails
      • SQL preview (collapsible) before / after execution
      • Results capped at 50 rows in the dataframe display
    """
    st.header("🔎 Query Your Data")
    st.caption("Ask any question about your sales, inventory, complaints or orders in plain English.")

    # ── Guardrail Info Bar ──────────────────────────────────────────────────
    blocked_tags = " ".join(
        f'<span class="blocked-tag">{k}</span>' for k in _BLOCKED_KEYWORDS
    )
    st.markdown(f"""
<div class="guardrail-bar">
  <span class="guardrail-icon">🔒</span>
  <span class="guardrail-text"><strong>Read-Only Guardrails Active</strong> — the following SQL keywords are blocked server-side:</span>
  {blocked_tags}
</div>""", unsafe_allow_html=True)

    # ── Example query chips (click to populate) ─────────────────────────────
    st.markdown("**Try an example:**")
    chip_cols = st.columns(3)
    for i, eq in enumerate(_EXAMPLE_QUERIES):
        if chip_cols[i % 3].button(eq, key=f"chip_{i}", width='stretch'):
            st.session_state["sql_question"] = eq
            # Automatically run the query
            with st.spinner("🤖 Groq AI is generating and running your query…"):
                result = _post("/vendor/query", json_data={"question": eq})
            if result and not result.get("error"):
                st.session_state["sql_result"] = result
            st.rerun()

    st.markdown("---")

    # ── Question Input ───────────────────────────────────────────────────────
    question = st.text_area(
        "Your question",
        value=st.session_state.get("sql_question", ""),
        placeholder="e.g. Which of my products has sold the most units this week?",
        height=90,
        key="sql_question_input",
        help="Ask anything about your sales data. Use natural language — no SQL needed.",
        max_chars=500,
    )

    run_col, clear_col = st.columns([2, 1])
    run_clicked   = run_col.button("▶ Run Query", key="sql_run_btn", type="primary", width='stretch')
    clear_clicked = clear_col.button("🗑 Clear", key="sql_clear_btn", width='stretch')

    if clear_clicked:
        for k in ["sql_question", "sql_result"]:
            st.session_state.pop(k, None)
        st.rerun()

    # ── Client-side keyword guardrail ────────────────────────────────────────
    if run_clicked:
        q = question.strip()
        if not q:
            st.warning("Please enter a question first.")
            st.stop()
        q_upper = q.upper()
        for kw in _BLOCKED_KEYWORDS:
            if kw in q_upper:
                st.error(f"⛔ Your question contains the blocked keyword **`{kw}`**. "
                         "Only read queries are allowed.")
                st.stop()

        st.session_state["sql_question"] = q
        with st.spinner("🤖 Groq AI is generating and running your query…"):
            result = _post("/vendor/query", json_data={"question": q})

        if result is None:
            st.error("❌ Could not reach the backend. Make sure the server is running.")
        elif result.get("error"):
            st.error(f"⛔ {result['error']}")
        else:
            st.session_state["sql_result"] = result
            st.rerun()

    # ── Display Last Result ───────────────────────────────────────────────────
    result = st.session_state.get("sql_result")
    if not result:
        st.info("💡 Ask a question above to explore your data.")
        return

    # ── AI Summary ─────────────────────────────────────────────────────────
    summary = result.get("summary", "")
    if summary:
        st.markdown(f"""
<div class="sql-result-box">
  <div style="font-size:13px;font-weight:700;color:#0d6efd;margin-bottom:8px;">
    🤖 AI Summary
  </div>
  <div class="sql-summary">{summary}</div>
</div>""", unsafe_allow_html=True)

    # ── Raw Data Table ────────────────────────────────────────────────────
    raw_data = result.get("raw_data", [])
    if raw_data:
        import pandas as pd
        df = pd.DataFrame(raw_data[:50])          # cap at 50 rows for display
        st.markdown(f"**Results** — {len(raw_data)} row(s)"
                    + (" *(showing first 50)*" if len(raw_data) > 50 else ""))
        st.dataframe(df, width='stretch', hide_index=True)
    else:
        st.info("No rows returned for this query.")

    # ── SQL Preview (collapsible) ─────────────────────────────────────────
    sql_used = result.get("sql_used", "")
    if sql_used:
        with st.expander("🔍 View Generated SQL", expanded=False):
            st.code(sql_used, language="sql")
            st.caption("⚠️ This SQL was auto-generated by AI. Always review before trusting results.")


def show_vendor_portal() -> None:
    """Sidebar navigation router for the entire Vendor Portal."""
    
    # Show logged-in vendor info at top
    if "user_id" in st.session_state:
        vendor_email = st.session_state.get("user_email", "Unknown Vendor")
        st.sidebar.success(f"👤 Logged in as:\n**{vendor_email}**")
    
    st.sidebar.markdown("---")
    
    # Handle navigation intent from quick actions (set before widget creation)
    nav_options = [
        "📊 Dashboard",
        "📈 Sales Reports",
        "🏆 Bestsellers",
        "📥 Complaints",
        "📦 Inventory",
        "💰 Pricing",
        "➕ Add Products",
        "🔎 Query Data",
    ]
    
    if "nav_intent" in st.session_state:
        target = st.session_state.pop("nav_intent")
        if target in nav_options:
            default_index = nav_options.index(target)
            if "vendor_nav" in st.session_state:
                st.session_state["vendor_nav"] = target
        else:
            default_index = 0
    else:
        default_index = nav_options.index(st.session_state.get("vendor_nav", "📊 Dashboard")) if st.session_state.get("vendor_nav") in nav_options else 0
    
    page = st.sidebar.radio(
        "Vendor Menu",
        nav_options,
        index=default_index,
        key="vendor_nav",
    )

    if st.sidebar.button("🚪 Logout", key="vendor_logout"):
        for k in ["token", "role", "user_id", "inv_items", "price_items",
                  "vendor_complaints", "best_items", "vendor_rpt_result",
                  "sql_question", "sql_result", "show_global_sql", "dashboard_data"]:
            st.session_state.pop(k, None)
        st.rerun()

    st.sidebar.markdown("---")
    st.sidebar.caption("IntelliRetail · Vendor Portal")

    if page == "📊 Dashboard":
        st.header("📊 Vendor Dashboard")
        st.markdown("### 📈 Quick Overview")
        
        # Fetch inventory data for dashboard metrics
        if "dashboard_data" not in st.session_state:
            with st.spinner("Loading dashboard metrics..."):
                _inv = _get("/vendor/inventory")
                _best = _get("/vendor/bestsellers")
                _comp = _get("/vendor/complaints")
            st.session_state["dashboard_data"] = {
                "inventory": _inv or [],
                "bestsellers": _best or [],
                "complaints": _comp or []
            }
        
        data = st.session_state.get("dashboard_data", {})
        inventory = data.get("inventory", [])
        bestsellers = data.get("bestsellers", [])
        complaints = data.get("complaints", [])
        
        # KPI Metrics Row
        col1, col2, col3, col4 = st.columns(4)
        
        total_products = len(inventory)
        total_stock = sum(item.get("current_qty", 0) for item in inventory)
        low_stock_count = sum(1 for item in inventory if item.get("status") in ["low", "critical", "out_of_stock"])
        open_complaints = sum(1 for c in complaints if c.get("status") == "open")
        
        col1.metric("📦 Total Products", total_products)
        col2.metric("📊 Total Stock Units", f"{total_stock:,}")
        col3.metric("⚠️ Low Stock Items", low_stock_count, 
                   delta="Needs attention" if low_stock_count > 0 else "All good",
                   delta_color="inverse")
        col4.metric("📥 Open Complaints", open_complaints,
                   delta="Action needed" if open_complaints > 0 else "None",
                   delta_color="inverse")
        
        if st.button("🔃 Refresh Dashboard", key="dash_refresh"):
            st.session_state.pop("dashboard_data", None)
            st.rerun()
        
        st.markdown("---")
        
        # Two column layout for top sellers and alerts
        col_left, col_right = st.columns(2)
        
        with col_left:
            st.markdown("### 🏆 Top 3 Bestsellers")
            if bestsellers and len(bestsellers) > 0:
                for i, item in enumerate(bestsellers[:3]):
                    medal = ["🥇", "🥈", "🥉"][i]
                    st.markdown(f"""
                    **{medal} {item.get('product_name', 'N/A')}**  
                    Units Sold: {item.get('units_sold', 0)} | Score: {item.get('score', 0):.1f}
                    """)
            else:
                st.info("No sales data yet. Add products and wait for orders!")
        
        with col_right:
            st.markdown("### ⚠️ Stock Alerts")
            critical_items = [item for item in inventory if item.get("status") in ["critical", "out_of_stock"]]
            if critical_items:
                for item in critical_items[:5]:
                    status_icon = "⛔" if item.get("status") == "out_of_stock" else "🔴"
                    st.markdown(f"""
                    {status_icon} **{item.get('name', 'N/A')}**  
                    Stock: {item.get('current_qty', 0)} units
                    """)
            else:
                st.success("✅ All products have sufficient stock!")
        
        st.markdown("---")
        st.markdown("### 🚀 Quick Actions")
        
        act_col1, act_col2, act_col3 = st.columns(3)
        
        if act_col1.button("📈 Upload Sales Report", key="dash_to_reports", width='stretch'):
            st.session_state["nav_intent"] = "📈 Sales Reports"
            st.rerun()
        
        if act_col2.button("➕ Add New Product", key="dash_to_add", width='stretch'):
            st.session_state["nav_intent"] = "➕ Add Products"
            st.rerun()
        
        if act_col3.button("💰 Update Pricing", key="dash_to_pricing", width='stretch'):
            st.session_state["nav_intent"] = "💰 Pricing"
            st.rerun()

    elif page == "📈 Sales Reports":
        vendor_reports()
    elif page == "🏆 Bestsellers":
        vendor_bestsellers()
    elif page == "📥 Complaints":
        vendor_complaints()
    elif page == "📦 Inventory":
        vendor_inventory()
    elif page == "💰 Pricing":
        vendor_pricing()
    elif page == "➕ Add Products":
        vendor_add_products()
    elif page == "🔎 Query Data":
        vendor_text_sql()


# ── Add Products page ──────────────────────────────────────────────────────────
def vendor_add_products() -> None:
    """
    Vendor — Add New Products.
    Allows vendors to create products for their store.
    """
    st.header("➕ Add New Products")
    st.caption("Create products for your store. They will appear in Inventory, Pricing, and Bestsellers.")
    
    CATEGORIES = ["Electronics", "Home & Kitchen", "Clothing", "Health & Beauty", "Sports & Fitness"]
    
    with st.form("add_product_form", clear_on_submit=True):
        col1, col2 = st.columns(2)
        
        product_name = col1.text_input(
            "Product Name *",
            placeholder="e.g. Bluetooth Speaker Pro",
            help="The display name of your product"
        )
        category = col2.selectbox("Category *", CATEGORIES)
        
        col3, col4 = st.columns(2)
        price = col3.number_input(
            "Price (₹) *",
            min_value=1.0,
            step=10.0,
            value=100.0,
            help="Selling price in rupees"
        )
        stock_qty = col4.number_input(
            "Initial Stock Quantity *",
            min_value=0,
            step=1,
            value=50,
            help="How many units you have in stock"
        )
        
        sku = st.text_input(
            "SKU (optional)",
            placeholder="Auto-generated if left empty",
            help="Stock Keeping Unit - leave blank to auto-generate"
        )
        
        description = st.text_area(
            "Product Description (optional)",
            placeholder="Detailed product description, features, specifications...",
            height=100,
            help="Leave blank to use a default description"
        )
        
        submit = st.form_submit_button("✅ Create Product", width='stretch')
    
    if submit:
        if not product_name or not product_name.strip():
            st.error("❌ Product name is required!")
        elif price <= 0:
            st.error("❌ Price must be greater than 0!")
        else:
            with st.spinner("Creating product..."):
                result = _post("/vendor/products", json_data={
                    "name": product_name.strip(),
                    "category": category,
                    "price": float(price),
                    "stock_qty": int(stock_qty),
                    "description": description.strip(),
                    "sku": sku.strip(),
                })
            
            if result:
                st.success(f"✅ {result.get('message', 'Product created!')}")
                st.balloons()
                # Clear cached inventory/pricing so new product shows immediately
                st.session_state.pop("inv_items", None)
                st.session_state.pop("price_items", None)
                st.session_state.pop("best_items", None)
                st.info("💡 Go to **Inventory** or **Pricing** to see your new product!")
    
    st.markdown("---")
    st.markdown("### 💡 Quick Tips")
    st.markdown("""
    - New vendors start with **0 products** — use this page to add your catalog
    - Products appear immediately in Inventory, Pricing, and Bestsellers
    - SKU is auto-generated if you leave it blank
    - You can update stock levels later in the Inventory page
    - Pricing can be adjusted in the Pricing page
    """)


# ─── SECTION 4: CUSTOMER PORTAL ───────────────────────────────────────────────

def customer_home() -> None:
    """
    Customer — Top Selling Products page.
    Shows a grid of the top 10 products ranked by combined sales + ratings score.
    Top 3 get #1 Best Seller / #2 / #3 badges; the rest get 🔥 Trending.
    """
    st.header("🏠 Top Selling Products")
    st.caption("Our best products ranked by sales volume and customer ratings.")

    if "top_prods_cache" not in st.session_state:
        with st.spinner("Loading top products…"):
            _fetched = _get("/products/top-sellers")
        st.session_state["top_prods_cache"] = _fetched or []

    col_r, _ = st.columns([1, 5])
    if col_r.button("🔃 Refresh", key="home_refresh_btn"):
        with st.spinner("Refreshing…"):
            _fetched = _get("/products/top-sellers")
        st.session_state["top_prods_cache"] = _fetched or []
        st.rerun()

    products = st.session_state.get("top_prods_cache", [])
    if not products:
        st.info("No products found.")
        return

    BADGES = ["🥇 #1 Best Seller", "🥈 #2 Pick", "🥉 #3 Choice"]

    cols = st.columns(3)
    for i, p in enumerate(products):
        badge    = BADGES[i] if i < 3 else "🔥 Trending"
        avg_r    = p.get("avg_rating", 0)
        with cols[i % 3]:
            st.markdown(f"""
<div class="product-card">
  <div style="font-size:11px;color:#0d6efd;font-weight:700;">{badge}</div>
  <div class="product-title">{p['name']}</div>
  <div class="product-meta">{p['category']}</div>
  <div class="product-price">₹{p['price']:,.2f}</div>
  <div class="product-meta">{_stars(avg_r)} {avg_r} &nbsp;|&nbsp; {p['units_sold']} sold</div>
  <div class="product-meta" style="margin-top:6px;">{p.get('description','')[:80]}…</div>
</div>""", unsafe_allow_html=True)


def customer_search() -> None:
    """
    Customer — Smart Product Search.
    Combines vector (semantic) search via Chroma embeddings with text search.
    Optional filters: category, min/max price.
    Results are shown in a 3-column card grid.
    """
    st.header("🔍 Smart Product Search")
    st.caption("Search by keyword — the AI finds semantically similar products too.")

    col_q, col_cat = st.columns([3, 1])
    query    = col_q.text_input("Search anything…", key="search_query")
    category = col_cat.text_input("Category (optional)", key="search_category")

    col_min, col_max, _ = st.columns([1, 1, 2])
    min_price = col_min.number_input("Min ₹", min_value=0.0, step=10.0, key="search_min")
    max_price = col_max.number_input("Max ₹", min_value=0.0, step=10.0, key="search_max")

    if st.button("🔍 Search", key="search_btn", width='stretch') and query:
        params: dict = {"q": query}
        if category:              params["category"]  = category
        if min_price > 0:         params["min_price"] = min_price
        if max_price > 0:         params["max_price"] = max_price

        with st.spinner("Searching…"):
            result = _get("/products/search", params=params)

        if result and result.get("products"):
            products = result["products"]
            st.success(f"Found **{result.get('total', len(products))}** products")
            cols = st.columns(3)
            for i, p in enumerate(products):
                with cols[i % 3]:
                    st.markdown(f"""
<div class="product-card">
  <div class="product-title">{p['name']}</div>
  <div class="product-meta">{p['category']}</div>
  <div class="product-price">₹{float(p['price']):,.2f}</div>
  <div class="product-meta">Stock: {p['stock_qty']}</div>
  <div class="product-meta" style="margin-top:6px;">{p.get('description','')[:80]}…</div>
</div>""", unsafe_allow_html=True)
        else:
            st.warning(
                f"🔍 No products found matching **'{query}'**. "
                "This item may not be in stock or may be listed under a different name. "
                "Try a broader keyword (e.g. 'earphones' instead of 'earpods')."
            )


def customer_chat() -> None:
    """
    Customer — AI Chat Support (streaming SSE).
    The backend orchestrator classifies each message into:
      RAG    → product & policy Q&A via Chroma vector search
      SQL    → order tracking via a SQL query agent
      TICKET → complaint triage
      GENERAL → friendly general assistant
    Responses stream back as Server-Sent Events and appear word-by-word.
    """
    st.header("💬 AI Chat Support")
    st.caption(
        "Ask about products, policies, order status, or file a complaint. "
        "The AI automatically routes your question to the right agent."
    )

    # Initialise chat history in session state if this is the first visit.
    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []

    # Render the full conversation history so far.
    for msg in st.session_state.chat_history:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    # Chat input box — Streamlit blocks until the user submits.
    if prompt := st.chat_input("Ask anything…", key="chat_input_box"):
        # Show the user's message immediately.
        st.session_state.chat_history.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        # Stream the AI response.
        with st.chat_message("assistant"):
            placeholder = st.empty()
            placeholder.markdown("⏳ Thinking…")
            full_response = "⏳ Thinking…"

            try:
                with httpx.Client(timeout=httpx.Timeout(60.0)) as client:
                    with client.stream(
                        "POST",
                        f"{BASE_URL}/chat/",
                        headers=_headers(),
                        json={
                            "message": prompt,
                            "session_id": st.session_state.get("chat_session_id", ""),
                        },
                    ) as response:
                        response.raise_for_status()
                        for line in response.iter_lines():
                            if not line or not line.strip():
                                continue
                            if not line.startswith("data: "):
                                continue
                            try:
                                event = json.loads(line[6:])
                            except json.JSONDecodeError:
                                continue

                            if event.get("type") == "thinking":
                                placeholder.markdown("⏳ Thinking…")
                            elif event.get("type") == "response":
                                full_response = event["content"]
                                placeholder.markdown(full_response)
                                # Keep the session alive across turns.
                                if event.get("session_id"):
                                    st.session_state["chat_session_id"] = event["session_id"]
                            elif event.get("type") == "error":
                                full_response = f"❌ {event['content']}"
                                placeholder.error(full_response)
                            elif event.get("type") == "done":
                                break

            except httpx.HTTPStatusError as e:
                full_response = f"❌ Server error {e.response.status_code}: {str(e)[:200]}"
                placeholder.error(full_response)
            except Exception as e:
                full_response = f"❌ Connection error: {str(e)[:200]}"
                placeholder.error(full_response)

        st.session_state.chat_history.append({"role": "assistant", "content": full_response})


def customer_rate() -> None:
    """
    Customer — Rate & Review.
    Customer searches for a product by name, picks from a dropdown, then rates it.
    Groq AI analyses the review sentiment and saves the result.
    """
    st.header("⭐ Rate & Review")
    st.caption("Search for the product you purchased and submit your star rating + review.")

    # ── Step 1: Product name search ───────────────────────────────────────
    col_q, col_btn = st.columns([4, 1])
    pname = col_q.text_input(
        "Product name", key="rate_pname",
        placeholder="e.g. Wireless Earbuds, Air Fryer, Cotton T-Shirt…",
    )
    if col_btn.button("🔍 Find", key="rate_find_btn"):
        if pname.strip():
            with st.spinner("Searching…"):
                hits = _get("/products/lookup", params={"name": pname})
            st.session_state["rate_hits"] = hits or []
            if not hits:
                st.warning(f"🔍 No products found matching **'{pname}'**. Try a broader keyword.")
        else:
            st.warning("Please enter a product name.")

    hits: list = st.session_state.get("rate_hits", [])
    product_id: str | None = None
    if hits:
        opts = {
            f"{h['name']}  |  {h['category']}  |  ₹{float(h['price']):,.0f}": h["id"]
            for h in hits
        }
        selected = st.selectbox("✅ Select your product", list(opts.keys()), key="rate_prod_select")
        product_id = opts.get(selected)

    # ── Step 2: Rating form ────────────────────────────────────────────────
    st.markdown("---")
    stars  = st.slider("⭐ Your rating", 1, 5, 5, key="rate_stars_slider")
    st.caption(f"Your rating: {_stars(stars)}")
    review = st.text_area(
        "Write your review", key="rate_review_text",
        placeholder="Tell others what you thought about this product…",
    )

    if st.button("📤 Submit Rating", key="rate_submit_btn", width='stretch'):
        if not product_id:
            st.warning("🔍 Please search for and select a product first.")
        elif not review:
            st.warning("Please write a review.")
        else:
            with st.spinner("Submitting and analysing sentiment…"):
                result = _post(
                    f"/products/{product_id}/rate",
                    json_data={"order_id": None, "stars": stars, "review_text": review},
                )
            if result:
                score = result.get("sentiment_score")
                mood  = (
                    "😊 Positive" if score and score > 0.2
                    else "😞 Negative" if score and score < -0.2
                    else "😐 Neutral"
                )
                st.success(f"✅ Rating submitted!  Sentiment: **{mood}**  (score: {score})")
                # Clear hits so form resets
                st.session_state.pop("rate_hits", None)


def customer_complaint() -> None:
    """
    Customer — File a Complaint.
    Customer searches for the product by name, selects it from a dropdown,
    then describes the issue and optionally uploads a photo.
    """
    st.header("📢 File a Complaint")
    st.caption(
        "Search for the product, describe the problem, and optionally upload a photo. "
        "Our AI will triage the issue and respond immediately."
    )

    # ── Step 1: Product name search ──────────────────────────────────────
    col_q, col_btn = st.columns([4, 1])
    pname = col_q.text_input(
        "Product name", key="comp_pname",
        placeholder="e.g. Bluetooth Speaker, Stainless Steel Water Bottle…",
    )
    if col_btn.button("🔍 Find", key="comp_find_btn"):
        if pname.strip():
            with st.spinner("Searching…"):
                hits = _get("/products/lookup", params={"name": pname})
            st.session_state["comp_hits"] = hits or []
            if not hits:
                st.warning(f"🔍 No products found matching **'{pname}'**. Try a broader keyword.")
        else:
            st.warning("Please enter a product name.")

    hits: list = st.session_state.get("comp_hits", [])
    product_id: str | None = None
    vendor_info: dict | None = None
    if hits:
        opts = {}
        vendor_map = {}
        for h in hits:
            key = f"{h['name']}  |  {h['category']}  |  ₹{float(h['price']):,.0f}"
            opts[key] = h["id"]
            vendor_map[key] = {"email": h.get("vendor_email", "N/A"), "name": h.get("vendor_name", "Unknown")}
        
        selected = st.selectbox("✅ Select the product with the issue", list(opts.keys()), key="comp_prod_select")
        product_id = opts.get(selected)
        vendor_info = vendor_map.get(selected)
        
        if vendor_info:
            st.warning(f"""
            🏬 **VENDOR INFORMATION** 🏬
            
            **Business:** {vendor_info['name']}
            **Email:** `{vendor_info['email']}`
            
            🔑 **To view this complaint as vendor:**
            1. Submit this complaint
            2. Log out from Customer Portal  
            3. Log in with vendor email: `{vendor_info['email']}`
            4. Go to Vendor Portal → 📥 Complaints
            """)

    # ── Step 2: Complaint form ─────────────────────────────────────────────
    st.markdown("---")
    issue_type = st.selectbox(
        "Issue type",
        ["defective", "wrong_item", "damaged", "poor_quality", "missing_item", "other"],
        key="complaint_issue_type",
    )
    description = st.text_area(
        "Describe the problem",
        key="complaint_description",
        placeholder="Please describe what went wrong in detail…",
    )
    photo = st.file_uploader(
        "Upload a product photo (optional — helps AI detect damage)",
        type=["jpg", "jpeg", "png"],
        key="complaint_photo_upload",
    )

    if st.button("📤 Submit Complaint", key="complaint_submit_btn", width='stretch'):
        if not product_id:
            st.warning("🔍 Please search for and select a product first.")
        elif not description:
            st.warning("Please describe the problem.")
        else:
            with st.spinner("Submitting and running AI triage…"):
                form_data = {
                    "product_id":      product_id,
                    "order_id":        "",
                    "complaint_type":  issue_type,
                    "description":     description,
                }
                files = None
                if photo:
                    files = {"photo": (photo.name, photo.getvalue(), photo.type)}
                result = _post("/complaints", form_data=form_data, files=files, timeout=45.0)
            if result:
                PRIORITY_ICON = {"urgent": "🔴", "high": "🟠", "medium": "🟡", "low": "🟢"}
                icon     = PRIORITY_ICON.get(result.get("ai_priority", "low"), "⚪")
                priority = result.get("ai_priority", "low").upper()
                reply    = result.get("customer_message", "Thank you for your feedback.")
                st.success("✅ Complaint submitted!")
                st.markdown(f"**AI priority:** {icon} {priority}")
                st.info(f"**AI response to you:** {reply}")
                st.session_state.pop("comp_hits", None)


def customer_price_check() -> None:
    """
    Customer — Price Comparison.
    Customer enters a product name and gets a side-by-side comparison across
    IntelliRetail, Amazon.in, Flipkart, and other platforms.
    Groq AI estimates market prices using its training knowledge — works without SerpAPI.
    """
    st.header("🏷️ Price Comparison")
    st.caption(
        "Type any product name to compare prices across major Indian online stores. "
        "No product ID needed — just the name!"
    )

    col_q, col_btn = st.columns([5, 1])
    pname = col_q.text_input(
        "Product name", key="price_check_name",
        placeholder="e.g. Boat Airdopes 141, iPhone 15, Prestige 5L Rice Cooker…",
    )
    check_btn = col_btn.button("🔍 Compare", key="price_check_submit_btn", width='stretch')

    if check_btn:
        if not pname.strip():
            st.warning("Please enter a product name.")
        else:
            with st.spinner("Groq AI is comparing prices across stores… (may take ~10 s)"):
                result = _post("/products/price-compare",
                               json_data={"product_name": pname.strip()}, timeout=40.0)
            if result:
                st.session_state["price_cmp_result"] = result
            else:
                st.session_state.pop("price_cmp_result", None)

    result = st.session_state.get("price_cmp_result")
    if not result:
        st.markdown("---")
        st.markdown(
            "💡 **Example searches:** "
            "`Boat Airdopes 141`, `Samsung Galaxy A15`, `Prestige Iron Box`, "
            "`Levi's Jeans 511`, `Sony WH-1000XM5`"
        )
        return

    # ── Verdict card ──────────────────────────────────────────────────
    verdict = result.get("verdict", "fair")
    diff    = float(result.get("price_difference_pct") or 0)
    VERDICT_MAP = {
        "good_deal":  ("🟢", "Good Deal 🎉", "#d4edda", "#155724", "#28a745"),
        "fair":       ("🟡", "Fair Price",    "#fff3cd", "#856404", "#ffc107"),
        "overpriced": ("🔴", "Overpriced",    "#f8d7da", "#721c24", "#dc3545"),
    }
    v_icon, v_label, bg, fg, border = VERDICT_MAP.get(verdict, ("⚪", "Unknown", "#eee", "#333", "#ccc"))

    found_badge = (
        '<span style="background:#cce5ff;color:#004085;padding:2px 8px;border-radius:8px;'
        'font-size:12px;margin-left:8px">✅ In our store</span>'
        if result.get("found_in_store") else
        '<span style="background:#f8d7da;color:#721c24;padding:2px 8px;border-radius:8px;'
        'font-size:12px;margin-left:8px">❌ Not in our store</span>'
    )
    st.markdown(f"""
<div style="background:{bg};border:2px solid {border};color:{fg};
            padding:20px;border-radius:12px;margin-bottom:16px;">
  <div style="font-size:26px;font-weight:700;margin-bottom:4px;">
    {v_icon} {v_label} {found_badge}
  </div>
  <div style="font-size:17px;font-weight:600;margin-bottom:8px;">{result.get('product_name', '')}</div>
  <div style="font-style:italic;">{result.get('explanation', '')}</div>
</div>""", unsafe_allow_html=True)

    # ── Per-store price comparison table ────────────────────────────────
    st.markdown("#### 📊 Price Comparison Table")
    rows = []
    if result.get("our_price"):
        rows.append({"Store": "🛒 IntelliRetail (Our Price)",  "Price (INR)": f"₹{float(result['our_price']):,.2f}"})
    if result.get("amazon_estimate"):
        rows.append({"Store": "🛒 Amazon.in",                   "Price (INR)": f"₹{float(result['amazon_estimate']):,.2f}"})
    if result.get("flipkart_estimate"):
        rows.append({"Store": "🔵 Flipkart",                     "Price (INR)": f"₹{float(result['flipkart_estimate']):,.2f}"})
    if result.get("other_estimate"):
        rows.append({"Store": "🏪 Other Stores (Meesho / Croma)", "Price (INR)": f"₹{float(result['other_estimate']):,.2f}"})
    if result.get("market_avg"):
        rows.append({"Store": "📊 Market Average",               "Price (INR)": f"₹{float(result['market_avg']):,.2f}"})

    if rows:
        st.dataframe(rows, width='stretch', hide_index=True)

    if diff:
        if diff > 0:
            st.warning(f"Our price is **{abs(diff):.1f}% higher** than the market average.")
        elif diff < 0:
            st.success(f"Our price is **{abs(diff):.1f}% lower** than the market average — great deal! 🎉")
        else:
            st.info("Our price matches the market average.")

    st.markdown("---")
    if st.button("🔄 Check another product", key="price_cmp_clear_btn"):
        st.session_state.pop("price_cmp_result", None)
        st.rerun()


def show_customer_portal() -> None:
    """Sidebar navigation router for the entire Customer Portal."""
    st.sidebar.markdown("---")
    page = st.sidebar.radio(
        "Customer Menu",
        [
            "🏠 Top Products",
            "🔍 Search",
            "💬 AI Chat",
            "⭐ Rate & Review",
            "📢 File Complaint",
            "🏷️ Price Check",
        ],
        key="customer_nav",
    )

    if st.sidebar.button("🚪 Logout", key="customer_logout"):
        for k in ["token", "role", "user_id", "chat_history", "chat_session_id",
                  "top_prods_cache", "rate_hits", "comp_hits", "price_cmp_result",
                  "show_global_sql"]:
            st.session_state.pop(k, None)
        st.rerun()

    st.sidebar.markdown("---")
    st.sidebar.caption("IntelliRetail · Customer Portal")

    if page == "🏠 Top Products":
        customer_home()
    elif page == "🔍 Search":
        customer_search()
    elif page == "💬 AI Chat":
        customer_chat()
    elif page == "⭐ Rate & Review":
        customer_rate()
    elif page == "📢 File Complaint":
        customer_complaint()
    elif page == "🏷️ Price Check":
        customer_price_check()


# ─── SECTION 5: MAIN ROUTER ──────────────────────────────────────────────────

def main() -> None:
    """
    Entry point.  Decides which screen to show:
      • Global SQL mode   → AI Data Query panel (vendor must be logged in)
      • Not logged in     → Login / Register page
      • Logged in vendor  → Vendor Portal
      • Logged in customer→ Customer Portal
    """
    if st.session_state.get("show_global_sql"):
        col_back, col_title = st.columns([1, 5])
        if col_back.button("← Back", key="sql_back_btn"):
            st.session_state.pop("show_global_sql", None)
            st.rerun()
        col_title.markdown("## 🔎 AI Data Query")

        if not st.session_state.get("token"):
            st.warning("🔒 Please **log in as a vendor** to use AI Data Query.")
            st.info(
                "Go to the Login page (click ← Back above), sign in with a vendor account, "
                "then click **AI Data Query** in the sidebar again."
            )
        elif st.session_state.get("role") != "vendor":
            st.warning("🔒 AI Data Query is currently available for **vendor accounts only**.")
            st.info("Log out and sign in as a vendor to access this feature.")
        else:
            vendor_text_sql()
        return

    if not st.session_state.get("token"):
        show_login_page()
    elif st.session_state.get("role") == "vendor":
        show_vendor_portal()
    else:
        show_customer_portal()


if __name__ == "__main__":
    main()




