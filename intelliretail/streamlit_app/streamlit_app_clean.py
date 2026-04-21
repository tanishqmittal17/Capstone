import streamlit as st
import httpx
from pathlib import Path
import os

BASE_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000")

st.set_page_config(page_title="IntelliRetail (clean)", layout="wide")

page = st.sidebar.selectbox("Navigation", ["Home", "Vendor Dashboard", "Admin"], key="nav_clean")

if page == "Home":
    st.title("IntelliRetail — Clean UI")
    st.write("This is a clean Streamlit app to test the UI. Navigate to Vendor Dashboard to test vendor flows.")

if page == "Vendor Dashboard":
    st.header("Vendor Dashboard (Clean)")
    token = st.text_input("Paste vendor token (optional)", key="clean_token")
    if token:
        st.session_state.vendor_token = token
        st.success("Token stored in session_state")

    if st.button("Load inventory", key="clean_inv"):
        headers = {"Authorization": f"Bearer {st.session_state.get('vendor_token', '')}"} if st.session_state.get('vendor_token') else {}
        try:
            resp = httpx.get(f"{BASE_URL}/vendor/inventory", headers=headers, timeout=10.0)
            resp.raise_for_status()
            st.json(resp.json())
        except Exception as e:
            st.error(f"Failed to load inventory: {e}")

if page == "Admin":
    st.header("Admin")
    if st.button("Run DB Seed", key="clean_seed"):
        try:
            resp = httpx.post(f"{BASE_URL}/admin/seed", timeout=10.0)
            resp.raise_for_status()
            st.success("Seed started on server")
        except Exception as e:
            st.error(f"Seed request failed: {e}")
