# Run command : python -m streamlit run app.py
#
# Keep a file named  logo.png  in the same folder as this app.py.
# It is used as the browser-tab icon and as the header / sidebar logo.
# If the file is missing the app still works and falls back to a 🔎 emoji.
#
# Requires:  python -m pip install -U streamlit plotly wordcloud
#
# FEEDBACK STORAGE (SQLite)
# Feedback is saved in  feedback.db , created automatically next to this file.
# No email or Gmail setup is needed any more.
#
# ADMIN FEEDBACK PAGE
# Set a password in  .streamlit/secrets.toml  (on Streamlit Cloud, paste it
# into the app's Secrets). Without it, the admin page stays locked.
#
#   ADMIN_PASSWORD = "choose-a-strong-password"
#
# Never upload secrets.toml or feedback.db to GitHub.
# Note: Streamlit Cloud wipes local files on restart, so feedback.db is only
# permanent when the app runs on your own computer or server.

import base64
import hmac
import json
import logging
import time
from contextlib import contextmanager
from datetime import datetime, timedelta
from functools import lru_cache
from html import escape
from io import BytesIO
from pathlib import Path
import sqlite3

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from PIL import Image
from streamlit.errors import StreamlitAPIException

try:
    from wordcloud import WordCloud
except ImportError:  # the Word Cloud chart then shows an install hint
    WordCloud = None

# ======================= EDIT YOUR DETAILS HERE =======================
# This is the only place you need to change. The sidebar credit, the version
# badge and the About page all read from it. Leave a link empty to hide it.
CREATOR = {
    "name": "Vetriivel PM",
    "role": "Creator & Developer",
    "purpose": (
        "Built to make CSV data checking quick and approachable, so anyone "
        "can find data problems before they reach a report or a model."
    ),
    "version": "2.2",
    "released": "December 2026",
    "email": "your-email@example.com",
    "github": "",     # e.g. https://github.com/your-name
    "linkedin": "",   # e.g. https://www.linkedin.com/in/your-name
}
# ======================================================================


# ---------------- LOGO ----------------

LOGO_PATH = Path(__file__).resolve().parent / "logo.png"


@lru_cache(maxsize=1)
def load_logo():
    """Return the logo as a PIL image, or None if logo.png is missing."""
    try:
        with Image.open(LOGO_PATH) as img:
            return img.convert("RGBA")
    except Exception:
        return None


@lru_cache(maxsize=4)
def logo_data_uri(size):
    """Small base64 copy of the logo for use inside HTML."""
    logo = load_logo()
    if logo is None:
        return None

    thumb = logo.copy()
    thumb.thumbnail((size, size))
    buffer = BytesIO()
    thumb.save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def logo_html(size, css_class):
    uri = logo_data_uri(size * 2)  # 2x for sharp rendering on retina screens
    if uri:
        return f'<img class="{css_class}" src="{uri}" alt="Data Detective logo">'
    return f'<span class="{css_class}-emoji">🔎</span>'


st.set_page_config(
    page_title="Data Detective | Analytics",
    page_icon=load_logo() or "🔎",
    layout="wide"
)

# ---------------- THEME-ADAPTIVE UI ----------------
# Page, sidebar and text colours come from Streamlit's active theme
# (Light / Dark / System). Custom surfaces use translucent greys, and accent
# colours are used only for borders, fills and tinted badges. Text is never
# given a fixed colour, so contrast holds in both modes.

CUSTOM_CSS = """
<style>
@import url("https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/bootstrap-icons.min.css");

:root {
    --dd-accent: #0f766e;
    --dd-accent-2: #3b6a8f;
    --dd-table-head: #14213d;
    --dd-tint: rgba(15, 118, 110, 0.10);
    --dd-border: rgba(128, 128, 128, 0.30);
    --dd-surface: rgba(128, 128, 128, 0.08);
    --dd-radius: 12px;
}

/* ---------- Page layout ---------- */
.block-container {
    padding-top: 3rem;
    padding-bottom: 3rem;
    max-width: 1400px;
}

/* ---------- Hero header ---------- */
.hero {
    display: flex;
    align-items: center;
    gap: 1rem;
    padding: 1rem 1.2rem;
    border: 1px solid rgba(15, 118, 110, 0.35);
    border-radius: 16px;
    background: linear-gradient(110deg,
        rgba(15, 118, 110, 0.16), rgba(59, 106, 143, 0.10) 55%, transparent);
}
.hero-logo {
    width: 64px;
    height: 64px;
    flex-shrink: 0;
    border-radius: 14px;
}
.hero-logo-emoji {
    font-size: 2.6rem;
    line-height: 1;
}
.hero-title {
    font-size: 2rem;
    font-weight: 800;
    letter-spacing: 0.02em;
    line-height: 1.15;
}
.hero-tagline {
    margin-top: 0.2rem;
    font-size: 0.78rem;
    font-weight: 600;
    letter-spacing: 0.12em;
    opacity: 0.7;
}
.hero-desc {
    margin-top: 0.9rem;
    opacity: 0.85;
}
.hero-rule {
    height: 3px;
    border-radius: 3px;
    margin: 1rem 0 1.5rem 0;
    background: linear-gradient(90deg, var(--dd-accent), var(--dd-accent-2), transparent);
}

/* ---------- Section headings and dividers ---------- */
.block-container h2 {
    position: relative;
    padding-bottom: 0.55rem;
    margin-bottom: 0.75rem;
}
.block-container h2::after {
    content: "";
    position: absolute;
    left: 0;
    right: 0;
    bottom: 0;
    height: 3px;
    border-radius: 3px;
    background: linear-gradient(90deg,
        var(--dd-accent), var(--dd-accent-2) 35%, var(--dd-border) 35%, transparent);
}
.block-container h3 {
    margin: 0.6rem 0 0.4rem 0;
    padding: 0.25rem 0 0.25rem 0.75rem;
    border-left: 5px solid var(--dd-accent-2);
    border-radius: 4px;
    background: linear-gradient(90deg, var(--dd-tint), transparent 60%);
}
hr {
    border-color: rgba(15, 118, 110, 0.35) !important;
}

/* ---------- Metric cards ---------- */
[data-testid="stMetric"] {
    background: linear-gradient(145deg, var(--dd-tint), var(--dd-surface) 70%);
    border: 1px solid var(--dd-border);
    border-left: 4px solid var(--dd-accent);
    border-radius: var(--dd-radius);
    padding: 14px 16px;
    min-height: 5.5rem;
}
[data-testid="stMetricLabel"] p {
    opacity: 0.8;
    font-weight: 600;
}
[data-testid="stMetricValue"] {
    overflow-wrap: anywhere;
}
/* Accent colour cycles across a row of metrics (borders only, never text) */
[data-testid="stColumn"]:nth-child(2) [data-testid="stMetric"],
[data-testid="column"]:nth-child(2) [data-testid="stMetric"] {
    border-left-color: #3b6a8f;
}
[data-testid="stColumn"]:nth-child(3) [data-testid="stMetric"],
[data-testid="column"]:nth-child(3) [data-testid="stMetric"] {
    border-left-color: #3b6a8f;
}
[data-testid="stColumn"]:nth-child(4) [data-testid="stMetric"],
[data-testid="column"]:nth-child(4) [data-testid="stMetric"] {
    border-left-color: #475569;
}

/* ---------- Buttons ---------- */
.stDownloadButton,
[data-testid="stDownloadButton"] {
    width: 100%;
}
.stDownloadButton button {
    width: 100%;
    padding: 0.6rem 1rem;
    border-radius: 10px;
    font-weight: 600;
    color: #ffffff;
    border: 1px solid #14213d;
    background: #14213d;
    transition: filter 0.15s ease;
}
.stDownloadButton button:hover {
    color: #ffffff;
    border-color: #14213d;
    background: #0f766e;
}
.stDownloadButton button p,
.stDownloadButton button span {
    color: #ffffff !important;
}
.stButton button {
    border-radius: 10px;
    font-weight: 600;
    border-color: var(--dd-accent);
}
.stDownloadButton button:focus-visible,
.stButton button:focus-visible {
    outline: 3px solid #2dd4bf;
    outline-offset: 2px;
}

/* ---------- Expanders ---------- */
[data-testid="stExpander"] details {
    border-color: rgba(15, 118, 110, 0.45);
    border-radius: var(--dd-radius);
}
[data-testid="stExpander"] summary:hover {
    background: var(--dd-tint);
}

/* ---------- File uploaders ---------- */
[data-testid="stFileUploaderDropzone"] {
    border: 1px dashed var(--dd-accent);
    background: var(--dd-tint);
}

/* ---------- Tables ---------- */
.dd-table-wrap {
    width: 100%;
    max-height: 460px;
    overflow: auto;
    border: 1px solid var(--dd-border);
    border-radius: 10px;
}
.dd-table-wrap table.dd-table {
    width: 100%;
    margin: 0;
    border-collapse: separate;
    border-spacing: 0;
    font-size: 0.875rem;
    line-height: 1.4;
}
.dd-table th,
.dd-table td {
    max-width: 22rem;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    padding: 0.5rem 0.8rem;
    border: 0;
    border-bottom: 1px solid var(--dd-border);
    text-align: left;
}
.dd-table .dd-num { text-align: right; font-variant-numeric: tabular-nums; }
.dd-table tbody tr:nth-child(even) { background: var(--dd-surface); }
.dd-table tbody tr:hover { background: rgba(15, 118, 110, 0.16); }
.dd-table tbody tr:last-child > * { border-bottom: 0; }
.dd-table tbody th { font-weight: 600; }
.dd-table .dd-null { opacity: 0.6; font-style: italic; }
/* Header row: our tables, st.table and Markdown tables */
.dd-table-wrap table.dd-table thead th,
[data-testid="stTable"] table thead tr th,
[data-testid="stMarkdownContainer"] table thead tr th {
    background: var(--dd-table-head) !important;
    color: #ffffff !important;
    font-weight: 700 !important;
}
[data-testid="stTable"] table thead tr th *,
[data-testid="stMarkdownContainer"] table thead tr th * {
    color: #ffffff !important;
    font-weight: 700 !important;
}
.dd-table-wrap table.dd-table thead th {
    position: sticky;
    top: 0;
    z-index: 1;
}

/* ---------- Badges (tinted, text keeps the theme colour) ---------- */
.badge {
    display: inline-block;
    padding: 0.15rem 0.65rem;
    border-radius: 999px;
    border: 1px solid var(--dd-border);
    background: var(--dd-surface);
    font-size: 0.8rem;
    font-weight: 600;
    line-height: 1.5;
    white-space: nowrap;
}
.badge-blue  { background: rgba(15, 118, 110, 0.16);  border-color: rgba(15, 118, 110, 0.70); }
.badge-teal  { background: rgba(59, 106, 143, 0.17); border-color: rgba(59, 106, 143, 0.70); }
.badge-green { background: rgba(34, 197, 94, 0.16);  border-color: rgba(22, 163, 74, 0.60); }
.badge-amber { background: rgba(245, 158, 11, 0.18); border-color: rgba(217, 119, 6, 0.65); }
.badge-red   { background: rgba(244, 63, 94, 0.16);  border-color: rgba(225, 29, 72, 0.60); }
.badge-row {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    margin-bottom: 1rem;
}

/* ---------- Sidebar ---------- */
[data-testid="stSidebar"] {
    border-right: 3px solid rgba(15, 118, 110, 0.45);
}
.side-label {
    margin: 0.4rem 0 0.1rem 0;
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.12em;
    opacity: 0.7;
}
/* Navigation panel: one bordered block containing every menu item */
.st-key-nav_panel {
    gap: 0.15rem;
    padding: 0.4rem;
    border: 1px solid var(--dd-border);
    border-radius: var(--dd-radius);
    background: var(--dd-surface);
}
.st-key-nav_panel a {
    box-sizing: border-box;
    width: 100%;
    margin: 0;
    padding: 0.5rem 0.7rem;
    border-radius: 8px;
    border-left: 3px solid transparent;
    background: transparent;
    transition: background 0.15s ease;
}
.st-key-nav_panel a:hover {
    background: var(--dd-tint);
    border-left-color: var(--dd-accent);
}
.st-key-nav_panel a:focus-visible {
    outline: 3px solid #2dd4bf;
}
/* Active item */
.st-key-nav_panel [class*="st-key-nav_active"] a,
.st-key-nav_panel [class*="st-key-nav_active"] a:hover {
    color: #ffffff;
    background: #14213d;
    border-left-color: #5eead4;
    box-shadow: 0 2px 8px rgba(15, 118, 110, 0.35);
}
.st-key-nav_panel [class*="st-key-nav_active"] a * {
    color: #ffffff !important;
    font-weight: 700;
}
.brand {
    display: flex;
    align-items: center;
    gap: 0.75rem;
    margin-bottom: 0.75rem;
}
.brand-logo {
    width: 44px;
    height: 44px;
    flex-shrink: 0;
    border-radius: 10px;
}
.brand-logo-emoji {
    font-size: 1.8rem;
    line-height: 1;
}
.brand-name {
    font-size: 1.15rem;
    font-weight: 700;
    line-height: 1.2;
}
.brand-sub {
    font-size: 0.8rem;
    opacity: 0.7;
}
.credit-card {
    background: var(--dd-surface);
    border: 1px solid var(--dd-border);
    border-left: 4px solid var(--dd-accent);
    border-radius: 10px;
    padding: 0.6rem 0.9rem;
    margin-bottom: 0.6rem;
    font-size: 0.9rem;
    line-height: 1.4;
}

/* ---------- Landing feature cards ---------- */
.feature-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 1rem;
    margin: 0.5rem 0 1rem 0;
}
.feature-card {
    background: var(--dd-surface);
    border: 1px solid var(--dd-border);
    border-top: 4px solid var(--card-accent, var(--dd-accent));
    border-radius: var(--dd-radius);
    padding: 1rem 1.1rem;
}
.feature-title {
    margin-bottom: 0.35rem;
    font-size: 1.05rem;
    font-weight: 700;
}
.feature-text {
    opacity: 0.85;
}

/* ---------- Feedback portal ---------- */
.st-key-feedback_portal {
    margin-top: 2.5rem;
    padding: 1.2rem 1.3rem;
    border: 1px solid rgba(15, 118, 110, 0.45);
    border-top: 5px solid var(--dd-accent-2);
    border-radius: var(--dd-radius);
    background: linear-gradient(160deg,
        var(--dd-tint), rgba(59, 106, 143, 0.06) 60%, transparent);
}
.block-container .st-key-feedback_portal h3 {
    margin-top: 0;
    padding-left: 0;
    border-left: 0;
    background: none;
}
.st-key-feedback_portal [data-testid="stForm"] {
    border: 0;
    padding: 0;
}
.st-key-feedback_portal [data-testid="stFormSubmitButton"] button {
    min-width: 12rem;
    padding: 0.55rem 1.2rem;
    border: 1px solid #14213d;
    border-radius: 10px;
    background: #14213d;
    color: #ffffff;
    font-weight: 600;
}
.st-key-feedback_portal [data-testid="stFormSubmitButton"] button:hover {
    background: #0f766e;
    color: #ffffff;
}
.st-key-feedback_portal [data-testid="stFormSubmitButton"] button:focus-visible {
    outline: 3px solid #2dd4bf;
    outline-offset: 2px;
}
.st-key-feedback_portal [data-testid="stFormSubmitButton"] button * {
    color: #ffffff !important;
}

/* ---------- Admin feedback dashboard ---------- */
.fb-banner {
    display: flex;
    align-items: center;
    gap: 1rem;
    padding: 1rem 1.2rem;
    border: 1px solid rgba(15, 118, 110, 0.35);
    border-radius: 16px;
    background: linear-gradient(110deg,
        rgba(15, 118, 110, 0.16), rgba(59, 106, 143, 0.10) 55%, transparent);
}
.fb-banner-icon {
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
    width: 54px;
    height: 54px;
    border-radius: 14px;
    font-size: 1.7rem;
    color: #ffffff;
    background: #14213d;
    box-shadow: 0 4px 14px rgba(15, 118, 110, 0.35);
}
.fb-banner-icon i {
    display: inline-block;
    animation: fb-spin 14s linear infinite;
}
@keyframes fb-spin { to { transform: rotate(360deg); } }
@media (prefers-reduced-motion: reduce) {
    .fb-banner-icon i { animation: none; }
}
.fb-banner-title { font-size: 1.6rem; font-weight: 800; line-height: 1.2; }
.fb-banner-sub { margin-top: 0.15rem; font-size: 0.85rem; opacity: 0.7; }

.fb-stats {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
    gap: 1rem;
    margin: 1rem 0 0.5rem 0;
}
.fb-stat {
    display: flex;
    align-items: center;
    gap: 0.9rem;
    padding: 1rem 1.1rem;
    border: 1px solid var(--dd-border);
    border-left: 4px solid var(--stat-accent, var(--dd-accent));
    border-radius: var(--dd-radius);
    background: linear-gradient(145deg, var(--dd-tint), var(--dd-surface) 70%);
}
.fb-stat-icon {
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
    width: 48px;
    height: 48px;
    border-radius: 12px;
    font-size: 1.35rem;
    color: #ffffff;
    background: var(--stat-accent, var(--dd-accent));
}
.fb-stat-value {
    font-size: 1.8rem;
    font-weight: 800;
    line-height: 1.1;
    font-variant-numeric: tabular-nums;
}
.fb-stat-label { font-size: 0.8rem; font-weight: 600; opacity: 0.75; }

.fb-section {
    display: flex;
    align-items: center;
    gap: 0.6rem;
    margin: 1.4rem 0 0.7rem 0;
    font-size: 1.15rem;
    font-weight: 700;
}
.fb-section-icon {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 34px;
    height: 34px;
    border-radius: 10px;
    background: rgba(15, 118, 110, 0.16);
    border: 1px solid rgba(15, 118, 110, 0.55);
}

.fb-table-wrap { max-height: 560px; }
.dd-table.fb-table td { vertical-align: middle; }
.fb-table td.fb-msg { min-width: 18rem; max-width: 34rem; }
.fb-clamp {
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
    white-space: normal;
    overflow-wrap: anywhere;
}
.fb-table .fb-id { opacity: 0.7; font-variant-numeric: tabular-nums; }
.fb-th-icon { margin-right: 0.45rem; }
.fb-user { display: flex; align-items: center; gap: 0.6rem; }
.fb-avatar {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
    width: 32px;
    height: 32px;
    border-radius: 50%;
    font-size: 0.85rem;
    font-weight: 700;
    color: #ffffff;
    background: var(--av, var(--dd-accent));
}

.fb-card {
    margin-bottom: 0.8rem;
    padding: 1rem 1.1rem;
    border: 1px solid var(--dd-border);
    border-left: 4px solid var(--dd-accent-2);
    border-radius: var(--dd-radius);
    background: var(--dd-surface);
}
.fb-card-head { display: flex; flex-wrap: wrap; align-items: center; gap: 0.7rem; }
.fb-card-meta { font-size: 0.82rem; opacity: 0.75; }
.fb-card-body {
    margin-top: 0.75rem;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
    line-height: 1.55;
}

.fb-empty {
    padding: 2.5rem 1rem;
    text-align: center;
    border: 1px dashed var(--dd-border);
    border-radius: var(--dd-radius);
    background: var(--dd-surface);
}
.fb-empty i { display: block; margin-bottom: 0.5rem; font-size: 2.4rem; opacity: 0.55; }

.st-key-admin_login {
    max-width: 30rem;
    margin: 1.5rem auto;
    padding: 1.4rem 1.5rem;
    border: 1px solid rgba(15, 118, 110, 0.45);
    border-top: 5px solid var(--dd-accent-2);
    border-radius: var(--dd-radius);
    background: linear-gradient(160deg,
        var(--dd-tint), rgba(59, 106, 143, 0.06) 60%, transparent);
}
.fb-lock {
    display: flex;
    align-items: center;
    justify-content: center;
    width: 60px;
    height: 60px;
    margin: 0 auto 0.6rem auto;
    border-radius: 50%;
    font-size: 1.7rem;
    color: #ffffff;
    background: #14213d;
}
.fb-lock-title { text-align: center; font-size: 1.25rem; font-weight: 700; }
.st-key-admin_login [data-testid="stFormSubmitButton"] button {
    width: 100%;
    border: 1px solid #14213d;
    border-radius: 10px;
    background: #14213d;
    color: #ffffff;
    font-weight: 600;
}
.st-key-admin_login [data-testid="stFormSubmitButton"] button * { color: #ffffff !important; }

/* ---------- Refined typography ---------- */
@import url("https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=Source+Serif+4:opsz,wght@8..60,600;8..60,700&display=swap");
.block-container h1, .block-container h2, .block-container h3,
.hero-title, .fb-banner-title, .fb-stat-value, .fb-lock-title, .ab-name {
    font-family: "Source Serif 4", Georgia, serif;
}
.stMarkdown p, [data-testid="stWidgetLabel"] p { font-family: "IBM Plex Sans", system-ui, sans-serif; }

/* ---------- Data-analytics background: faint drifting grid ---------- */
.stApp::before {
    content: "";
    position: fixed;
    inset: 0;
    z-index: 0;
    pointer-events: none;
    background-image:
        linear-gradient(rgba(128, 128, 128, 0.09) 1px, transparent 1px),
        linear-gradient(90deg, rgba(128, 128, 128, 0.09) 1px, transparent 1px);
    background-size: 56px 56px;
    -webkit-mask-image: radial-gradient(ellipse at 70% 0%, #000 0%, transparent 72%);
    mask-image: radial-gradient(ellipse at 70% 0%, #000 0%, transparent 72%);
    animation: dd-drift 24s linear infinite;
}
.block-container { position: relative; z-index: 1; }
@keyframes dd-drift { to { background-position: 56px 56px; } }

/* ---------- Hero: live bars + data wave ---------- */
.hero { position: relative; overflow: hidden; }
.hero::after {
    content: "";
    position: absolute;
    left: 0; right: 0; bottom: 0;
    height: 40px;
    pointer-events: none;
    background: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='240' height='40'%3E%3Cpath d='M0 20 Q 30 2 60 20 T 120 20 T 180 20 T 240 20' fill='none' stroke='%230f766e' stroke-opacity='.35' stroke-width='1.5'/%3E%3C/svg%3E") repeat-x;
    animation: dd-wave 14s linear infinite;
}
@keyframes dd-wave { to { background-position: 240px 0; } }
.hero-bars { display: flex; align-items: flex-end; gap: 5px; height: 44px; margin-left: auto; }
.hero-bars i {
    width: 6px; height: 100%;
    border-radius: 2px;
    background: var(--dd-accent);
    opacity: 0.55;
    transform-origin: bottom;
    animation: dd-bar 2.8s ease-in-out infinite;
}
.hero-bars i:nth-child(2) { animation-delay: -0.5s; }
.hero-bars i:nth-child(3) { animation-delay: -1.1s; }
.hero-bars i:nth-child(4) { animation-delay: -1.6s; }
.hero-bars i:nth-child(5) { animation-delay: -2.1s; }
.hero-bars i:nth-child(6) { animation-delay: -0.9s; }
.hero-bars i:nth-child(7) { animation-delay: -1.9s; }
@keyframes dd-bar { 0%, 100% { transform: scaleY(0.3); } 50% { transform: scaleY(1); } }

/* ---------- Hover lift on every card and box ---------- */
[data-testid="stMetric"], .feature-card, .credit-card, .fb-stat, .fb-card,
.ab-card, .ab-step, .ab-creator, [data-testid="stExpander"] details {
    transition: transform 0.2s ease, box-shadow 0.2s ease, border-color 0.2s ease;
}
[data-testid="stMetric"]:hover, .feature-card:hover, .credit-card:hover,
.fb-stat:hover, .fb-card:hover, .ab-card:hover, .ab-step:hover,
.ab-creator:hover, [data-testid="stExpander"] details:hover {
    transform: translateY(-4px);
    border-color: rgba(15, 118, 110, 0.75);
    box-shadow: 0 14px 28px -16px rgba(20, 33, 61, 0.5);
}
.stButton button, .stDownloadButton button { transition: transform 0.15s ease, box-shadow 0.15s ease; }
.stButton button:hover, .stDownloadButton button:hover { transform: translateY(-2px); box-shadow: 0 8px 18px -10px rgba(20, 33, 61, 0.55); }

/* ---------- About page ---------- */
.fb-banner-icon.still i { animation: none; }
.ab-lead { margin: 1rem 0 0.4rem 0; max-width: 62rem; font-size: 1.05rem; line-height: 1.65; }
.ab-card {
    padding: 1rem 1.1rem;
    border: 1px solid var(--dd-border);
    border-top: 4px solid var(--card-accent, var(--dd-accent));
    border-radius: var(--dd-radius);
    background: var(--dd-surface);
}
.ab-card-title { display: flex; align-items: center; gap: 0.55rem; margin-bottom: 0.3rem; font-weight: 700; }
.ab-card p { margin: 0; opacity: 0.85; }
.ab-steps { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 1rem; counter-reset: ab; }
.ab-step { counter-increment: ab; padding: 1rem 1.1rem; border: 1px solid var(--dd-border); border-radius: var(--dd-radius); background: var(--dd-surface); }
.ab-step::before {
    content: counter(ab);
    display: inline-flex; align-items: center; justify-content: center;
    width: 28px; height: 28px; margin-bottom: 0.5rem;
    border-radius: 50%; font-weight: 700; color: #ffffff; background: #14213d;
}
.ab-step strong { display: block; }
.ab-step span { opacity: 0.85; }
.ab-creator {
    display: flex; flex-wrap: wrap; gap: 1.4rem; align-items: flex-start;
    padding: 1.3rem 1.4rem;
    border: 1px solid var(--dd-border);
    border-left: 5px solid var(--dd-accent);
    border-radius: var(--dd-radius);
    background: var(--dd-surface);
}
.ab-avatar {
    display: flex; align-items: center; justify-content: center; flex-shrink: 0;
    width: 76px; height: 76px; border-radius: 50%;
    font: 700 2rem "Source Serif 4", Georgia, serif; color: #ffffff; background: #14213d;
}
.ab-name { font-size: 1.5rem; font-weight: 700; line-height: 1.2; }
.ab-role { opacity: 0.75; margin-bottom: 0.6rem; }
.ab-meta { display: grid; gap: 0.4rem; margin-top: 0.8rem; }
.ab-meta div { display: flex; align-items: center; gap: 0.6rem; }
.ab-meta i { width: 1.2rem; text-align: center; opacity: 0.8; }
.ab-meta a { text-decoration: underline; }

@media (max-width: 640px) { .hero-bars { display: none; } }
@media (prefers-reduced-motion: reduce) {
    .stApp::before, .hero::after, .hero-bars i, .fb-banner-icon i { animation: none !important; }
    [data-testid="stMetric"]:hover, .feature-card:hover, .credit-card:hover, .fb-stat:hover,
    .fb-card:hover, .ab-card:hover, .ab-step:hover, .ab-creator:hover { transform: none; }
}

/* ---------- Intro sequence (opacity + transform only) ---------- */
.dd-intro { position: fixed; inset: 0; z-index: 999999; display: grid; place-items: center; pointer-events: none;
    background: radial-gradient(circle at 50% 45%, #1d3157 0%, #14213d 62%); animation: dd-veil 0.9s ease 1.7s forwards; }
.dd-intro::before { content: ""; position: absolute; inset: 0; opacity: 0.5;
    background-image: linear-gradient(rgba(255,255,255,0.05) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.05) 1px, transparent 1px);
    background-size: 56px 56px; -webkit-mask-image: radial-gradient(circle, #000, transparent 70%); mask-image: radial-gradient(circle, #000, transparent 70%); }
/* --ix / --iy = where the sidebar logo sits (px from top-left). Tune if needed. */
.dd-core { --ix: 46px; --iy: 98px; position: relative; width: 176px; height: 176px; display: grid; place-items: center;
    animation: dd-fly 1.05s cubic-bezier(0.65, 0, 0.25, 1) 1.7s forwards; will-change: transform, opacity; }
.dd-tile { position: relative; width: 176px; height: 176px; display: grid; place-items: center; border-radius: 38px; background: #f5f6f4;
    box-shadow: 0 24px 50px -20px rgba(0,0,0,0.65); animation: dd-in 0.8s cubic-bezier(0.2, 1.2, 0.3, 1) both; }
.intro-logo { width: 128px; height: 128px; }
.intro-logo-emoji { font-size: 4.5rem; line-height: 1; }
.dd-ring { position: absolute; inset: 0; margin: auto; width: 176px; height: 176px; border-radius: 44px; opacity: 0;
    border: 2px solid rgba(45, 212, 191, 0.6); animation: dd-ring 1.7s ease-out 0.35s both; }
.dd-ring.r2 { animation-delay: 0.75s; } .dd-ring.r3 { animation-delay: 1.15s; }
.dd-word { position: absolute; top: calc(100% + 1.2rem); left: 50%; white-space: nowrap; color: #e6ebf2; font: 600 1.35rem "Source Serif 4", Georgia, serif;
    letter-spacing: 0.04em; transform: translateX(-50%); animation: dd-word 1.9s ease 0.3s both; }
@keyframes dd-in { from { opacity: 0; transform: scale(0.6); } to { opacity: 1; transform: none; } }
@keyframes dd-ring { 0% { opacity: 0.75; transform: scale(1); } 100% { opacity: 0; transform: scale(2.7); } }
@keyframes dd-word { 0% { opacity: 0; } 25%, 80% { opacity: 1; } 100% { opacity: 0; } }
@keyframes dd-fly { 0% { transform: none; opacity: 1; } 75% { opacity: 1; }
    100% { transform: translate(calc(var(--ix) - 50vw), calc(var(--iy) - 50vh)) scale(0.25); opacity: 0; } }
@keyframes dd-veil { to { opacity: 0; visibility: hidden; } }
@keyframes dd-pop { from { opacity: 0; transform: translateY(14px) scale(0.985); } to { opacity: 1; transform: none; } }
.hero, .brand, .st-key-nav_panel { animation: dd-pop 0.8s cubic-bezier(0.2, 0.8, 0.2, 1) 2.1s backwards; }
[data-testid="stMetric"], .feature-card, .ab-card, .ab-step, .fb-stat, .st-key-chart_card { animation: dd-pop 0.55s cubic-bezier(0.2, 0.8, 0.2, 1) backwards; }
.st-key-chart_card { padding: 0.8rem; border: 1px solid var(--dd-border); border-radius: var(--dd-radius); background: var(--dd-surface);
    transition: transform 0.2s ease, box-shadow 0.2s ease, border-color 0.2s ease; }
.st-key-chart_card:hover { border-color: rgba(15, 118, 110, 0.75); box-shadow: 0 14px 28px -16px rgba(20, 33, 61, 0.5); }
@media (prefers-reduced-motion: reduce) { .dd-intro { display: none; } .hero, .brand, .st-key-nav_panel, [data-testid="stMetric"], .feature-card,
    .ab-card, .ab-step, .fb-stat, .st-key-chart_card { animation: none !important; } }

/* ---------- Small screens ---------- */
@media (max-width: 640px) {
    .block-container {
        padding-left: 1rem;
        padding-right: 1rem;
        padding-top: 2rem;
    }
    .hero-logo { width: 48px; height: 48px; }
    .hero-title { font-size: 1.5rem; }
    .hero-tagline { font-size: 0.68rem; }
    [data-testid="stMetricValue"] { font-size: 1.5rem; }
}
</style>
"""

st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


# ---------------- HELPERS ----------------

def compact_html(markup):
    """
    Join HTML lines without indentation. Markdown treats indented lines as
    code blocks, so HTML passed to st.markdown must be flush-left.
    """
    return " ".join(line.strip() for line in markup.strip().splitlines())


def format_cell(value):
    """Return (HTML-safe text, is_missing) for one table cell."""
    if pd.api.types.is_scalar(value) and pd.isna(value):
        return "—", True

    if isinstance(value, (float, np.floating)) and np.isfinite(value):
        if value != 0 and abs(value) < 0.0001:
            text = f"{value:.4g}"
        else:
            text = np.format_float_positional(value, precision=6, trim="-")
    else:
        text = str(value)

    # Keep each cell on one line so the table markup stays intact
    return escape(" ".join(text.splitlines())), False


def table_html(data, show_index=True):
    """Build an HTML table. All headers and values are escaped."""
    numeric = [
        pd.api.types.is_numeric_dtype(dtype)
        and not pd.api.types.is_bool_dtype(dtype)
        for dtype in data.dtypes
    ]
    classes = [' class="dd-num"' if is_num else "" for is_num in numeric]

    head = []
    if show_index:
        index_name = data.index.name if data.index.name is not None else "#"
        head.append(f'<th scope="col">{escape(str(index_name))}</th>')

    for column, css in zip(data.columns, classes):
        head.append(f'<th scope="col"{css}>{escape(str(column))}</th>')

    body = []
    for row in data.itertuples(index=True, name=None):
        cells = []

        if show_index:
            cells.append(f'<th scope="row">{format_cell(row[0])[0]}</th>')

        for value, is_num in zip(row[1:], numeric):
            text, is_missing = format_cell(value)
            names = " ".join(filter(None, [
                "dd-num" if is_num else "",
                "dd-null" if is_missing else ""
            ]))
            # Hover text shows long values that are cut off with "..."
            title = f' title="{text}"' if len(text) > 40 else ""
            cells.append(f'<td class="{names}"{title}>{text}</td>')

        body.append(f"<tr>{''.join(cells)}</tr>")

    return (
        '<div class="dd-table-wrap" tabindex="0"><table class="dd-table">'
        f"<thead><tr>{''.join(head)}</tr></thead>"
        f"<tbody>{''.join(body)}</tbody></table></div>"
    )


def show_df(data, key, show_index=True, page_size=100):
    """
    Show a dataframe as a styled HTML table.

    st.dataframe draws on a canvas that CSS cannot reach, so HTML is used to
    get the coloured header with bold white text. Large tables are split into
    pages to keep the browser responsive.
    """
    total = len(data)

    if total == 0:
        st.info("No records to display.")
        return

    start = 0

    if total > page_size:
        pages = (total - 1) // page_size + 1
        page_number = st.number_input(
            f"Page (1 to {pages:,})",
            min_value=1,
            max_value=pages,
            value=1,
            step=1,
            # The page count is part of the key so it resets when data changes
            key=f"{key}_page_{pages}"
        )
        start = (int(page_number) - 1) * page_size

    visible = data.iloc[start:start + page_size]
    st.html(table_html(visible, show_index))

    if total > page_size:
        st.caption(
            f"Showing rows {start + 1:,} to {start + len(visible):,} "
            f"of {total:,}."
        )


def sort_ids(ids):
    """Sort IDs for stable output, even if the types are mixed."""
    try:
        return sorted(ids)
    except TypeError:
        return sorted(ids, key=str)


def accent_bar_chart(data, color):
    """Bar chart in an accent colour that reads well on light and dark."""
    try:
        st.bar_chart(data, color=color, height=280)
    except Exception:
        st.bar_chart(data, height=280)


def quality_badge(score):
    """Return (css class, label) describing the data quality score."""
    if score >= 90:
        return "badge-green", "Excellent"
    if score >= 75:
        return "badge-blue", "Good"
    if score >= 50:
        return "badge-amber", "Needs attention"
    return "badge-red", "Poor"


# ---------------- CHARTS (theme-aware) ----------------

def get_theme_type():
    """Return 'light', 'dark', or None if the theme can't be detected."""
    try:
        theme_type = st.context.theme.type
        if theme_type in ("light", "dark"):
            return theme_type
    except Exception:
        pass
    return None


def themed_figure(figsize=(9, 4)):
    """
    Create a matplotlib figure that matches the active Streamlit theme.
    If the theme can't be detected, a white card with dark text is used so
    the chart stays readable in any mode.
    """
    theme_type = get_theme_type()

    if theme_type == "dark":
        fg, transparent = "#e5e7eb", True
    elif theme_type == "light":
        fg, transparent = "#1f2937", True
    else:
        fg, transparent = "#1f2937", False

    fig, ax = plt.subplots(figsize=figsize)

    if transparent:
        fig.patch.set_alpha(0)
        ax.set_facecolor("none")
    else:
        fig.patch.set_facecolor("white")
        ax.set_facecolor("white")

    ax.tick_params(colors=fg)
    ax.xaxis.label.set_color(fg)
    ax.yaxis.label.set_color(fg)
    ax.title.set_color(fg)

    for spine in ax.spines.values():
        spine.set_color(fg)
        spine.set_alpha(0.6)

    return fig, ax, fg, transparent


def boxplot_kwargs(fg):
    """Box plot styling that stays visible on any background."""
    return {
        "boxprops": {"color": fg},
        "whiskerprops": {"color": fg},
        "capprops": {"color": fg},
        "medianprops": {"color": "#f97316", "linewidth": 2},
        "flierprops": {
            "markeredgecolor": fg,
            "markerfacecolor": "none"
        },
    }


def show_figure(fig, transparent):
    """
    Render a matplotlib figure.

    st.pyplot() no longer accepts savefig keyword arguments such as
    transparent=True, so the figure is saved to a PNG buffer and shown
    with st.image() instead, which is the approach Streamlit recommends.
    """
    buffer = BytesIO()
    fig.savefig(
        buffer,
        format="png",
        dpi=200,
        bbox_inches="tight",
        transparent=transparent
    )
    plt.close(fig)

    try:
        st.image(buffer.getvalue(), width="stretch")
    except Exception:
        st.image(buffer.getvalue(), use_container_width=True)


# ---------------- COMPARISON EXPORT ----------------

def build_comparison_csv(added_ids, removed_ids, changed_records):
    """
    Flatten the comparison into a clean, one-change-per-row CSV:
    Record ID | Change Type | Column | Old Value | New Value
    """
    csv_rows = []

    for record_id in sort_ids(added_ids):
        csv_rows.append({
            "Record ID": str(record_id),
            "Change Type": "New Record",
            "Column": "",
            "Old Value": "",
            "New Value": ""
        })

    for record_id in sort_ids(removed_ids):
        csv_rows.append({
            "Record ID": str(record_id),
            "Change Type": "Deleted Record",
            "Column": "",
            "Old Value": "",
            "New Value": ""
        })

    for record in changed_records:
        for column, values in record["Changes"].items():
            csv_rows.append({
                "Record ID": record["ID"],
                "Change Type": "Modified Value",
                "Column": str(column),
                "Old Value": values["old"],
                "New Value": values["new"]
            })

    report_df = pd.DataFrame(
        csv_rows,
        columns=[
            "Record ID", "Change Type", "Column",
            "Old Value", "New Value"
        ]
    )

    # utf-8-sig lets Excel open the file with correct characters
    return report_df.to_csv(index=False, na_rep="").encode("utf-8-sig")


# ---------------- FEEDBACK (SQLITE DATABASE) ----------------

DB_PATH = Path(__file__).resolve().parent / "feedback.db"
DB_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
FEEDBACK_COOLDOWN_SECONDS = 30

LOGIN_MAX_FAILS = 5
LOGIN_LOCK_SECONDS = 60

FEEDBACK_COLUMNS = ["id", "name", "feedback", "submitted_at", "is_reviewed"]


def get_secret(name):
    """Return a value from st.secrets, or an empty string if it is missing."""
    try:
        return str(st.secrets[name]).strip()
    except Exception:
        return ""


@contextmanager
def database():
    """
    Open feedback.db (created on first use), commit on success, roll back on
    error and always close the connection.
    """
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row

    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS feedback (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                name         TEXT    NOT NULL,
                feedback     TEXT    NOT NULL,
                submitted_at TEXT    NOT NULL,
                is_reviewed  INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_feedback_submitted "
            "ON feedback (submitted_at)"
        )
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def save_feedback(name, feedback):
    """Store one feedback entry. Return (saved, message to show if it failed)."""
    submitted_at = datetime.now().strftime(DB_TIME_FORMAT)

    try:
        with database() as conn:
            conn.execute(
                "INSERT INTO feedback (name, feedback, submitted_at) "
                "VALUES (?, ?, ?)",
                (name, feedback, submitted_at)
            )
        return True, ""
    except sqlite3.Error as error:
        logging.warning("Feedback database error: %s", type(error).__name__)
        return False, (
            "Your feedback could not be saved right now. "
            "Please try again in a moment."
        )


def feedback_stats():
    """Counts shown on the admin dashboard cards."""
    today = datetime.now().date()
    week_start = today - timedelta(days=6)

    with database() as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS total,
                COALESCE(SUM(CASE WHEN date(submitted_at) = ?
                                  THEN 1 ELSE 0 END), 0) AS today,
                COALESCE(SUM(CASE WHEN date(submitted_at) >= ?
                                  THEN 1 ELSE 0 END), 0) AS week,
                COALESCE(SUM(CASE WHEN is_reviewed = 0
                                  THEN 1 ELSE 0 END), 0) AS pending,
                MIN(submitted_at) AS earliest,
                MAX(submitted_at) AS latest
            FROM feedback
            """,
            (today.isoformat(), week_start.isoformat())
        ).fetchone()

    return dict(row)


def query_feedback(search, status, start, end, order_sql):
    """Search / filter / sort feedback. order_sql comes from SORT_OPTIONS."""
    clauses, params = [], []

    if search:
        escaped = (
            search.replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
        )
        like = f"%{escaped}%"
        clauses.append(
            "(name LIKE ? ESCAPE '\\' OR feedback LIKE ? ESCAPE '\\')"
        )
        params += [like, like]

    if status == "new":
        clauses.append("is_reviewed = 0")
    elif status == "reviewed":
        clauses.append("is_reviewed = 1")

    if start and end:
        clauses.append("date(submitted_at) BETWEEN ? AND ?")
        params += [start.isoformat(), end.isoformat()]

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    with database() as conn:
        rows = conn.execute(
            f"SELECT {', '.join(FEEDBACK_COLUMNS)} FROM feedback "
            f"{where} ORDER BY {order_sql}",
            params
        ).fetchall()

    return pd.DataFrame([dict(row) for row in rows], columns=FEEDBACK_COLUMNS)


def set_reviewed(ids, reviewed):
    with database() as conn:
        conn.executemany(
            "UPDATE feedback SET is_reviewed = ? WHERE id = ?",
            [(int(reviewed), int(i)) for i in ids]
        )


def delete_feedback(ids):
    with database() as conn:
        conn.executemany(
            "DELETE FROM feedback WHERE id = ?",
            [(int(i),) for i in ids]
        )


# A fragment reruns only this section, so saving doesn't reload the page
@st.fragment
def feedback_portal():
    """Feedback form shown at the bottom of every page."""
    # Changing this number gives the fields new keys, which empties them
    version = st.session_state.get("feedback_version", 0)

    with st.container(key="feedback_portal"):
        st.subheader("💬 Share Your Feedback")

        if st.session_state.pop("feedback_sent", False):
            st.success("Thank you! Your feedback has been saved.")

        with st.form("feedback_form", enter_to_submit=False):
            name = st.text_input(
                "Name",
                max_chars=100,
                placeholder="Your name",
                key=f"feedback_name_{version}"
            )
            feedback = st.text_area(
                "Feedback",
                max_chars=3000,
                height=130,
                placeholder=(
                    "Have thoughts or suggestions about this website? "
                    "Let us know..."
                ),
                key=f"feedback_text_{version}"
            )
            submitted = st.form_submit_button("📨 Submit Feedback")

        if not submitted:
            return

        name = " ".join(name.split())
        feedback = feedback.strip()
        elapsed = time.monotonic() - st.session_state.get(
            "feedback_time", float("-inf")
        )

        if not name or not feedback:
            st.error("Please fill in both Name and Feedback.")
            return

        if elapsed < FEEDBACK_COOLDOWN_SECONDS:
            wait = int(FEEDBACK_COOLDOWN_SECONDS - elapsed) + 1
            st.error(f"Please wait {wait} seconds before sending again.")
            return

        with st.spinner("Saving your feedback..."):
            saved, problem = save_feedback(name, feedback)

        if not saved:
            st.error(problem)
            return

        st.session_state["feedback_sent"] = True
        st.session_state["feedback_time"] = time.monotonic()
        st.session_state["feedback_version"] = version + 1

        try:
            st.rerun(scope="fragment")
        except StreamlitAPIException:  # the whole page was already rerunning
            st.rerun()


# ---------------- ADMIN FEEDBACK DASHBOARD ----------------

ADMIN_PAGE_SIZE = 10
AVATAR_COLORS = [
    "#14213d", "#0f766e", "#475569", "#be185d",
    "#c2410c", "#334155", "#047857", "#b45309",
]
SORT_OPTIONS = {
    "Newest first": "submitted_at DESC, id DESC",
    "Oldest first": "submitted_at ASC, id ASC",
    "Name A–Z": "name COLLATE NOCASE ASC, id DESC",
}
STATUS_OPTIONS = {
    "all": ":material/inbox: All",
    "new": ":material/mark_email_unread: New",
    "reviewed": ":material/done_all: Reviewed",
}


def bi(name):
    """Bootstrap Icons glyph (the icon font is loaded in CUSTOM_CSS)."""
    return f'<i class="bi bi-{name}" aria-hidden="true"></i>'


def section_title(icon_name, text):
    st.html(
        f'<div class="fb-section"><span class="fb-section-icon">'
        f"{bi(icon_name)}</span>{escape(text)}</div>"
    )


def parse_db_time(text):
    try:
        return datetime.strptime(str(text), DB_TIME_FORMAT)
    except ValueError:
        return None


def split_when(text):
    """Return (date text, time text) for a stored timestamp."""
    when = parse_db_time(text)

    if when is None:
        return escape(str(text)), "—"

    return when.strftime("%d %b %Y"), when.strftime("%I:%M %p")


def avatar_html(name):
    initial = escape((name.strip()[:1] or "?").upper())
    color = AVATAR_COLORS[sum(map(ord, name)) % len(AVATAR_COLORS)]
    return f'<span class="fb-avatar" style="--av:{color}">{initial}</span>'


def status_badge(is_reviewed):
    if is_reviewed:
        return (
            f'<span class="badge badge-green">'
            f"{bi('check-circle-fill')} Reviewed</span>"
        )

    return (
        f'<span class="badge badge-amber">'
        f"{bi('hourglass-split')} New</span>"
    )


def short_text(text, limit=50):
    flat = " ".join(str(text).split())
    return flat if len(flat) <= limit else flat[:limit].rstrip() + "…"


def feedback_table_html(data):
    """Styled table of feedback rows. Every user value is escaped."""
    columns = [
        ("hash", "ID"),
        ("person-fill", "Name"),
        ("chat-left-text-fill", "Feedback"),
        ("calendar3", "Date"),
        ("clock-fill", "Time"),
        ("flag-fill", "Status"),
    ]
    head = "".join(
        f'<th scope="col"><span class="fb-th-icon">{bi(icon)}</span>'
        f"{label}</th>"
        for icon, label in columns
    )

    body = []

    for row in data.itertuples(index=False):
        date_text, time_text = split_when(row.submitted_at)
        message = escape(row.feedback)

        body.append(
            "<tr>"
            f'<td class="fb-id">#{int(row.id)}</td>'
            f'<td><div class="fb-user">{avatar_html(row.name)}'
            f"<span>{escape(row.name)}</span></div></td>"
            f'<td class="fb-msg" title="{message}">'
            f'<div class="fb-clamp">{message}</div></td>'
            f"<td>{date_text}</td>"
            f"<td>{time_text}</td>"
            f"<td>{status_badge(row.is_reviewed)}</td>"
            "</tr>"
        )

    return (
        '<div class="dd-table-wrap fb-table-wrap" tabindex="0">'
        '<table class="dd-table fb-table">'
        f"<thead><tr>{head}</tr></thead>"
        f"<tbody>{''.join(body)}</tbody></table></div>"
    )


def feedback_card_html(row):
    date_text, time_text = split_when(row.submitted_at)

    return f"""
    <div class="fb-card">
        <div class="fb-card-head">
            {avatar_html(row.name)}
            <strong>{escape(row.name)}</strong>
            {status_badge(row.is_reviewed)}
            <span class="fb-card-meta">
                {bi('hash')} {int(row.id)} &nbsp;
                {bi('calendar3')} {date_text} &nbsp;
                {bi('clock-fill')} {time_text}
            </span>
        </div>
        <div class="fb-card-body">{escape(row.feedback)}</div>
    </div>
    """


def stat_cards_html(stats):
    cards = [
        ("chat-left-text-fill", "Total feedback", stats["total"], "#0f766e"),
        ("calendar-check-fill", "Today", stats["today"], "#3b6a8f"),
        ("calendar-week-fill", "Last 7 days", stats["week"], "#3b6a8f"),
        ("hourglass-split", "Awaiting review", stats["pending"], "#b45309"),
    ]
    items = "".join(
        f'<div class="fb-stat" style="--stat-accent:{accent}">'
        f'<div class="fb-stat-icon">{bi(icon)}</div>'
        f'<div><div class="fb-stat-value">{int(value):,}</div>'
        f'<div class="fb-stat-label">{label}</div></div></div>'
        for icon, label, value, accent in cards
    )
    return f'<div class="fb-stats">{items}</div>'


def admin_login(password):
    """Password form. Returns True once the admin is signed in."""
    locked_for = st.session_state.get("admin_lock_until", 0.0) - time.monotonic()

    with st.container(key="admin_login"):
        st.html(
            f'<div class="fb-lock">{bi("shield-lock-fill")}</div>'
            '<div class="fb-lock-title">Admin sign in</div>'
        )

        with st.form("admin_login_form", border=False):
            entered = st.text_input(
                ":material/key: Password",
                type="password",
                placeholder="Enter admin password"
            )
            submitted = st.form_submit_button(
                "Sign in", icon=":material/login:"
            )

        if locked_for > 0:
            st.error(
                f"Too many wrong attempts. Try again in {int(locked_for) + 1} "
                "seconds."
            )
            return False

        if not submitted:
            return False

        if hmac.compare_digest(entered.encode(), password.encode()):
            st.session_state["admin_ok"] = True
            st.session_state["admin_fails"] = 0
            st.rerun()

        fails = st.session_state.get("admin_fails", 0) + 1
        st.session_state["admin_fails"] = fails

        if fails >= LOGIN_MAX_FAILS:
            st.session_state["admin_fails"] = 0
            st.session_state["admin_lock_until"] = (
                time.monotonic() + LOGIN_LOCK_SECONDS
            )

        st.error("Incorrect password.")

    return False


def admin_feedback_page():
    """Admin-only page to view, search and manage saved feedback."""
    password = get_secret("ADMIN_PASSWORD")
    signed_in = bool(password) and bool(st.session_state.get("admin_ok"))

    banner_col, signout_col = st.columns([6, 1], vertical_alignment="center")

    with banner_col:
        st.html(
            f"""
            <div class="fb-banner">
                <div class="fb-banner-icon">{bi('gear-fill')}</div>
                <div>
                    <div class="fb-banner-title">Admin Feedback</div>
                    <div class="fb-banner-sub">
                        {bi('database-fill')} feedback.db
                        &nbsp;·&nbsp; {bi('lock-fill')} Private
                    </div>
                </div>
            </div>
            """
        )

    if signed_in:
        with signout_col:
            if st.button("Sign out", icon=":material/logout:", key="admin_out"):
                st.session_state.pop("admin_ok", None)
                st.rerun()

    if not password:
        st.warning(
            "The admin page is locked because no password is set. Create "
            "`.streamlit/secrets.toml` in the folder you run the app from "
            "(on Streamlit Cloud, paste it into the app's Secrets):",
            icon=":material/lock:"
        )
        st.code('ADMIN_PASSWORD = "choose-a-strong-password"', language="toml")
        return

    if not signed_in:
        admin_login(password)
        return

    # ----- Data -----
    try:
        stats = feedback_stats()
    except sqlite3.Error as error:
        logging.warning("Feedback database error: %s", type(error).__name__)
        st.error("The feedback database could not be opened.")
        return

    flash = st.session_state.pop("admin_flash", None)
    if flash:
        st.toast(flash, icon="✅")

    st.html(stat_cards_html(stats))

    if stats["total"] == 0:
        st.html(
            f'<div class="fb-empty">{bi("inbox")}'
            "<strong>No feedback yet</strong>"
            "<div>New submissions will appear here automatically.</div></div>"
        )
        return

    # ----- Toolbar: search, status, sort, dates, refresh -----
    today = datetime.now().date()
    earliest = parse_db_time(stats["earliest"])
    latest = parse_db_time(stats["latest"])
    first_day = earliest.date() if earliest else today
    last_day = max(latest.date() if latest else today, today)

    (search_col, status_col, sort_col,
     date_col, refresh_col) = st.columns(
        [3, 2.6, 1.8, 1.1, 1.1], vertical_alignment="bottom"
    )

    with search_col:
        search = " ".join(st.text_input(
            ":material/search: Search",
            placeholder="Name or feedback text...",
            max_chars=100
        ).split())

    with status_col:
        status = st.segmented_control(
            ":material/flag: Status",
            list(STATUS_OPTIONS),
            default="all",
            format_func=STATUS_OPTIONS.get,
            key="admin_status"
        ) or "all"

    with sort_col:
        sort_choice = st.selectbox(
            ":material/sort: Sort by", list(SORT_OPTIONS)
        )

    with date_col:
        with st.popover("Dates", icon=":material/date_range:"):
            picked = st.date_input(
                "Date range",
                value=(first_day, last_day),
                min_value=first_day,
                max_value=last_day
            )

    with refresh_col:
        st.button("Refresh", icon=":material/refresh:", key="admin_refresh")

    if isinstance(picked, (tuple, list)):
        start = picked[0] if picked else first_day
        end = picked[1] if len(picked) > 1 else last_day
    else:
        start = end = picked

    try:
        data = query_feedback(
            search, status, start, end, SORT_OPTIONS[sort_choice]
        )
    except sqlite3.Error as error:
        logging.warning("Feedback database error: %s", type(error).__name__)
        st.error("The feedback database could not be read.")
        return

    # ----- Table -----
    section_title("table", "Feedback inbox")

    st.html(
        '<div class="badge-row">'
        f'<span class="badge badge-blue">{bi("funnel-fill")} '
        f"{len(data):,} of {stats['total']:,} shown</span></div>"
    )

    if data.empty:
        st.html(
            f'<div class="fb-empty">{bi("search")}'
            "<strong>No feedback matches your filters</strong>"
            "<div>Try a different search, status or date range.</div></div>"
        )
        return

    page_start = 0

    if len(data) > ADMIN_PAGE_SIZE:
        pages = (len(data) - 1) // ADMIN_PAGE_SIZE + 1
        page_number = st.number_input(
            f":material/menu_book: Page (1 to {pages:,})",
            min_value=1,
            max_value=pages,
            value=1,
            step=1,
            key=f"admin_page_{pages}"
        )
        page_start = (int(page_number) - 1) * ADMIN_PAGE_SIZE

    visible = data.iloc[page_start:page_start + ADMIN_PAGE_SIZE]
    st.html(feedback_table_html(visible))

    if len(data) > ADMIN_PAGE_SIZE:
        st.caption(
            f"Showing {page_start + 1:,} to "
            f"{page_start + len(visible):,} of {len(data):,}."
        )

    # ----- Manage -----
    section_title("sliders", "Manage")

    version = st.session_state.get("admin_version", 0)
    labels = {
        str(row.id): f"#{row.id} · {row.name} — {short_text(row.feedback)}"
        for row in data.itertuples(index=False)
    }
    ids = list(labels)

    selected = [int(entry_id) for entry_id in st.multiselect(
        ":material/checklist: Select feedback",
        ids,
        format_func=labels.get,
        placeholder="Choose one or more entries...",
        # Changing the options or the version gives the widget a fresh state
        key=f"admin_select_{version}_{hash(tuple(ids))}"
    )]

    mark_col, unmark_col, delete_col, export_col = st.columns(4)

    def finish(message):
        st.session_state["admin_flash"] = message
        st.session_state["admin_version"] = version + 1
        st.rerun()

    try:
        with mark_col:
            if st.button(
                "Mark reviewed",
                icon=":material/done_all:",
                disabled=not selected,
                key="admin_mark"
            ):
                set_reviewed(selected, True)
                finish(f"{len(selected)} marked as reviewed")

        with unmark_col:
            if st.button(
                "Mark new",
                icon=":material/mark_email_unread:",
                disabled=not selected,
                key="admin_unmark"
            ):
                set_reviewed(selected, False)
                finish(f"{len(selected)} marked as new")

        with delete_col:
            with st.popover(
                "Delete", icon=":material/delete:", disabled=not selected
            ):
                st.warning(
                    f"Delete {len(selected)} entr"
                    f"{'y' if len(selected) == 1 else 'ies'} permanently? "
                    "This cannot be undone."
                )
                if st.button(
                    "Yes, delete",
                    icon=":material/delete_forever:",
                    type="primary",
                    key="admin_delete"
                ):
                    delete_feedback(selected)
                    finish(f"{len(selected)} deleted")
    except sqlite3.Error as error:
        logging.warning("Feedback database error: %s", type(error).__name__)
        st.error("That change could not be saved. Please try again.")

    with export_col:
        export = pd.DataFrame({
            "ID": data["id"],
            "Name": data["name"],
            "Feedback": data["feedback"],
            "Submitted At": data["submitted_at"],
            "Reviewed": data["is_reviewed"].map({0: "No", 1: "Yes"}),
        })
        st.download_button(
            "Export CSV",
            icon=":material/download:",
            data=export.to_csv(index=False).encode("utf-8-sig"),
            file_name="feedback_export.csv",
            mime="text/csv",
            key="admin_export"
        )

    # ----- Full text of the selected entries -----
    if selected:
        section_title("eye-fill", "Selected feedback")
        chosen = data[data["id"].isin(selected)]

        for row in chosen.head(5).itertuples(index=False):
            st.html(feedback_card_html(row))

        if len(chosen) > 5:
            st.caption(f"Showing the first 5 of {len(chosen)} selected.")


# ---------------- ABOUT PAGE ----------------

ABOUT_FEATURES = [
    ("speedometer2", "Dashboard", "Rows, columns, missing cells, duplicates and a 0–100 quality score at a glance.", "#0f766e"),
    ("table", "Data Explorer", "Search columns, sort rows and read per-column types, gaps and unique counts.", "#3b6a8f"),
    ("shield-check", "Quality Inspector", "Finds missing values, duplicate rows and columns that never change.", "#0f766e"),
    ("exclamation-triangle-fill", "Anomaly Detection", "Flags unusual numbers per column with the IQR method.", "#b45309"),
    ("bar-chart-line-fill", "Visual Analytics", "24 interactive chart types: comparison, trends, distribution, relationships, part-to-whole and flow.", "#3b6a8f"),
    ("stars", "Clean & Export", "Remove duplicates, fill gaps, then download a clean CSV and a JSON report.", "#0f766e"),
    ("arrow-left-right", "Dataset Comparison", "Compare an old and a new CSV and see new, deleted and changed records.", "#475569"),
    ("chat-dots-fill", "Feedback & Admin", "Visitors leave feedback; an admin reviews it in a password-protected dashboard.", "#b45309"),
]
ABOUT_STEPS = [
    ("Upload", "Add a CSV from the sidebar."),
    ("Investigate", "Read the quality, outlier and chart views."),
    ("Clean", "Choose how to handle duplicates and gaps."),
    ("Export", "Download the cleaned data and a report."),
]
ABOUT_STACK = ["Python", "Streamlit", "pandas", "NumPy", "Matplotlib", "SQLite"]


def about_page():
    """Explains the app and shows the creator details from CREATOR."""
    name = escape(CREATOR["name"])
    initial = escape((CREATOR["name"].strip()[:1] or "?").upper())

    st.html(f"""
    <div class="fb-banner">
        <div class="fb-banner-icon still">{bi('info-circle-fill')}</div>
        <div>
            <div class="fb-banner-title">About Data Detective</div>
            <div class="fb-banner-sub">Version {escape(CREATOR['version'])} · Released {escape(CREATOR['released'])}</div>
        </div>
    </div>
    <p class="ab-lead">Data Detective is a CSV investigation workspace. Upload a
    file and it checks the data for missing values, duplicates and outliers,
    scores its overall quality, draws charts, and helps you clean and export
    the result. Everything runs on the file you upload.</p>
    """)

    section_title("grid-fill", "Key features")
    cards = "".join(
        f'<div class="ab-card" style="--card-accent:{color}">'
        f'<div class="ab-card-title">{bi(icon)}{escape(title)}</div>'
        f"<p>{escape(text)}</p></div>"
        for icon, title, text, color in ABOUT_FEATURES
    )
    st.html(f'<div class="feature-grid">{cards}</div>')

    section_title("signpost-split", "How it works")
    steps = "".join(
        f"<div class='ab-step'><strong>{escape(t)}</strong><span>{escape(s)}</span></div>"
        for t, s in ABOUT_STEPS
    )
    st.html(f'<div class="ab-steps">{steps}</div>')

    section_title("tools", "Built with")
    stack = "".join(f'<span class="badge badge-blue">{escape(t)}</span>' for t in ABOUT_STACK)
    st.html(f'<div class="badge-row">{stack}</div>')

    section_title("person-badge-fill", "Creator")
    rows = [
        ("tag-fill", f"Version {escape(CREATOR['version'])}"),
        ("calendar3", f"Released {escape(CREATOR['released'])}"),
    ]
    if CREATOR["email"]:
        mail = escape(CREATOR["email"])
        rows.append(("envelope-fill", f'<a href="mailto:{mail}">{mail}</a>'))
    for key, icon, label in (("github", "github", "GitHub"), ("linkedin", "linkedin", "LinkedIn")):
        link = CREATOR[key].strip()
        if link.startswith(("https://", "http://")):
            rows.append((icon, f'<a href="{escape(link)}" target="_blank" rel="noopener noreferrer">{label}</a>'))
    meta = "".join(f"<div>{bi(i)}<span>{t}</span></div>" for i, t in rows)

    st.html(f"""
    <div class="ab-creator">
        <div class="ab-avatar">{initial}</div>
        <div>
            <div class="ab-name">{name}</div>
            <div class="ab-role">{escape(CREATOR['role'])}</div>
            <div>{escape(CREATOR['purpose'])}</div>
            <div class="ab-meta">{meta}</div>
        </div>
    </div>
    """)


# ---------------- VISUAL ANALYTICS (CHART SUITE) ----------------

PALETTE = ["#0f766e", "#14213d", "#b45309", "#3b6a8f", "#475569", "#6b8e23", "#9a3412", "#64748b"]
VA_MENU = {
    ":material/bar_chart: Comparison": ["Bar Chart", "Column Chart", "Grouped Bar", "Stacked Bar", "Radar Chart"],
    ":material/show_chart: Trends": ["Line Chart", "Area Chart", "Candlestick"],
    ":material/query_stats: Distribution": ["Histogram", "Box Plot", "Violin Plot", "KDE Plot"],
    ":material/scatter_plot: Relationship": ["Scatter Plot", "Bubble Chart", "Correlation Heatmap", "Pair Plot"],
    ":material/pie_chart: Part-to-Whole": ["Pie Chart", "Donut Chart", "Treemap", "Sunburst", "Waterfall"],
    ":material/account_tree: Flow & Special": ["Funnel", "Sankey", "Choropleth Map", "Word Cloud"],
}
AGGS = ["sum", "mean", "median", "max", "min", "count"]


class Need(Exception):
    """Raised when the data lacks the column types a chart needs."""


def need(ok, message):
    if not ok:
        raise Need(message)


def va_style(fig):
    fg = "#e5e7eb" if get_theme_type() == "dark" else "#1f2937"
    fig.update_layout(colorway=PALETTE, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(color=fg), margin=dict(l=10, r=10, t=50, b=10), legend_title_text="")
    fig.update_xaxes(gridcolor="rgba(128,128,128,0.25)")
    fig.update_yaxes(gridcolor="rgba(128,128,128,0.25)")
    return fig


def is_text(series):
    """True for text columns in both older (object) and newer (str) pandas."""
    return series.dtype == object or pd.api.types.is_string_dtype(series)


def va_dates(d):
    found = []
    for c in d.columns:
        if pd.api.types.is_datetime64_any_dtype(d[c]):
            found.append(c)
        elif is_text(d[c]):
            s = d[c].dropna().astype(str).head(200)
            if len(s) and s.str.contains(r"\d").mean() > 0.9 and pd.to_datetime(s, errors="coerce").notna().mean() > 0.9:
                found.append(c)
    return found


def va_group(d, by, val, agg, n=10):
    g = d.groupby(by, dropna=True)
    g = g.size().reset_index(name="Value") if val == "Row count" else g[val].agg(agg).reset_index(name="Value")
    top = g.groupby(by[0])["Value"].sum().nlargest(n).index
    return g[g[by[0]].isin(top)]


def va_kde(values, points=200):
    v = np.asarray(values, dtype=float)
    v = v[np.isfinite(v)]
    need(len(v) > 1 and v.std() > 0, "KDE needs a numeric column with some variation.")
    v = v[:5000]
    h = 1.06 * v.std() * len(v) ** -0.2
    xs = np.linspace(v.min() - 3 * h, v.max() + 3 * h, points)
    return xs, np.exp(-0.5 * ((xs[:, None] - v) / h) ** 2).sum(1) / (len(v) * h * np.sqrt(2 * np.pi))


def build_chart(kind, d, num, cat, dates, texts):
    """Collect the controls for one chart and return a Plotly figure (or None)."""
    k = kind.replace(" ", "_").lower()
    pick = lambda label, opts, name, **kw: st.selectbox(label, opts, key=f"va_{k}_{name}", **kw)
    cols = st.columns(3)
    c1, c2, c3 = cols
    d = d.sample(5000, random_state=1) if len(d) > 5000 and kind in ("Scatter Plot", "Bubble Chart", "Pair Plot", "Box Plot", "Violin Plot", "Histogram") else d
    vals = ["Row count"] + num

    if kind in ("Bar Chart", "Column Chart", "Grouped Bar", "Stacked Bar", "Pie Chart", "Donut Chart", "Waterfall"):
        need(cat, "This chart needs at least one text/category column.")
        with c1: by = pick("Category", cat, "by")
        with c2: val = pick("Value", vals, "val")
        with c3: agg = pick("Aggregation", AGGS, "agg")
        n = st.slider("Top categories", 3, 30, 10, key=f"va_{k}_n")
        keys = [by]
        if kind in ("Grouped Bar", "Stacked Bar"):
            others = [c for c in cat if c != by]
            need(others, "Grouped and stacked bars need two category columns.")
            keys.append(st.selectbox("Split by", others, key=f"va_{k}_split"))
        g = va_group(d, keys, val, agg, n)
        g = g.sort_values("Value", ascending=kind != "Bar Chart")
        if kind == "Bar Chart": return px.bar(g, x="Value", y=by, orientation="h")
        if kind == "Column Chart": return px.bar(g, x=by, y="Value")
        if kind in ("Grouped Bar", "Stacked Bar"):
            return px.bar(g, x=by, y="Value", color=keys[1], barmode="group" if kind == "Grouped Bar" else "stack")
        if kind in ("Pie Chart", "Donut Chart"):
            return px.pie(g, names=by, values="Value", hole=0.5 if kind == "Donut Chart" else 0)
        g = g.sort_values("Value", ascending=False)
        return go.Figure(go.Waterfall(x=list(g[by].astype(str)) + ["Total"], y=list(g["Value"]) + [0],
                                      measure=["relative"] * len(g) + ["total"]))

    if kind == "Radar Chart":
        need(len(num) >= 3 and cat, "Radar needs 3+ numeric columns and one category column.")
        with c1: by = pick("Group by", cat, "by")
        with c2: metrics = st.multiselect("Metrics (3+)", num, num[:5], key="va_radar_m")
        need(len(metrics) >= 3, "Pick at least 3 metrics.")
        m = d.groupby(by)[metrics].mean()
        m = m.loc[d[by].value_counts().head(5).index]
        m = (m - d[metrics].min()) / (d[metrics].max() - d[metrics].min()).replace(0, 1)
        fig = go.Figure()
        for name, row in m.iterrows():
            fig.add_trace(go.Scatterpolar(r=list(row) + [row.iloc[0]], theta=metrics + [metrics[0]], name=str(name), fill="toself", opacity=0.55))
        return fig

    if kind in ("Line Chart", "Area Chart"):
        need(num, "Trend charts need a numeric column.")
        with c1: x = pick("X axis", dates + num + ["Row index"], "x")
        with c2: y = pick("Y axis", num, "y")
        with c3: agg = pick("Aggregation", AGGS[:5], "agg")
        t = d[[y]].copy()
        t["X"] = d.index if x == "Row index" else (pd.to_datetime(d[x], errors="coerce") if x in dates else d[x])
        t = t.dropna().sort_values("X")
        if x in dates:
            f = st.selectbox("Group time by", ["None", "Day", "Week", "Month", "Year"], 3, key=f"va_{k}_f")
            if f != "None":
                t = t.set_index("X")[y].resample({"Day": "D", "Week": "W", "Month": "MS", "Year": "YS"}[f]).agg(agg).reset_index()
        return (px.line if kind == "Line Chart" else px.area)(t, x="X", y=y, labels={"X": x})

    if kind == "Candlestick":
        low = {c.lower(): c for c in num}
        pk = lambda n: next((c for l, c in low.items() if l.startswith(n)), num[0] if num else None)
        need(len(num) >= 4, "Candlestick needs four numeric columns: open, high, low and close.")
        with c1: o = pick("Open", num, "o", index=num.index(pk("open")))
        with c2: h = pick("High", num, "h", index=num.index(pk("high")))
        with c3: lo = pick("Low", num, "l", index=num.index(pk("low")))
        cl = st.selectbox("Close", num, num.index(pk("close")), key="va_candlestick_c")
        xs = d[dates[0]] if dates else d.index
        return go.Figure(go.Candlestick(x=xs, open=d[o], high=d[h], low=d[lo], close=d[cl],
                                        increasing_line_color="#0f766e", decreasing_line_color="#b45309"))

    if kind in ("Histogram", "Box Plot", "Violin Plot", "KDE Plot"):
        need(num, "Distribution charts need a numeric column.")
        with c1: y = pick("Numeric column", num, "y")
        with c2: g = pick("Split by (optional)", ["None"] + [c for c in cat if d[c].nunique() <= 8], "g")
        gc = None if g == "None" else g
        if kind == "Histogram":
            return px.histogram(d, x=y, color=gc, nbins=st.slider("Bins", 5, 100, 30, key="va_histogram_b"), marginal="box", opacity=0.85)
        if kind == "Box Plot": return px.box(d, y=y, x=gc, color=gc, points="outliers")
        if kind == "Violin Plot": return px.violin(d, y=y, x=gc, color=gc, box=True, points="outliers")
        fig = go.Figure()
        for name, part in (d.groupby(gc) if gc else [(y, d)]):
            xs, ys = va_kde(part[y])
            fig.add_trace(go.Scatter(x=xs, y=ys, name=str(name), fill="tozeroy", opacity=0.6))
        return fig.update_layout(xaxis_title=y, yaxis_title="Density")

    if kind in ("Scatter Plot", "Bubble Chart"):
        need(len(num) >= 2, "This chart needs two numeric columns.")
        with c1: x = pick("X axis", num, "x")
        with c2: y = pick("Y axis", num, "y", index=1)
        with c3: col = pick("Colour by (optional)", ["None"] + cat, "c")
        size = pick("Bubble size", num, "s") if kind == "Bubble Chart" else None
        t = d.copy()
        if size: t[size] = t[size].clip(lower=0)
        t = t.dropna(subset=[x, y] + ([size] if size else []))
        fig = px.scatter(t, x=x, y=y, size=size, color=None if col == "None" else col, opacity=0.75, size_max=40)
        if kind == "Scatter Plot" and st.toggle("Show trend line", key="va_trend") and len(t) > 2:
            m, b = np.polyfit(t[x], t[y], 1)
            xs = np.array([t[x].min(), t[x].max()])
            fig.add_trace(go.Scatter(x=xs, y=m * xs + b, mode="lines", name="Trend", line=dict(color="#b45309", dash="dash")))
        return fig

    if kind == "Correlation Heatmap":
        need(len(num) >= 2, "A correlation heatmap needs two numeric columns.")
        with c1: sel = st.multiselect("Columns", num, num[:15], key="va_heat_c")
        with c2: method = pick("Method", ["pearson", "spearman"], "m")
        need(len(sel) >= 2, "Pick at least two columns.")
        return px.imshow(d[sel].corr(method=method).round(2), text_auto=True, zmin=-1, zmax=1, aspect="auto",
                         color_continuous_scale=[[0, "#b45309"], [0.5, "#f5f6f4"], [1, "#0f766e"]])

    if kind == "Pair Plot":
        need(len(num) >= 2, "A pair plot needs two numeric columns.")
        with c1: sel = st.multiselect("Columns (2 to 5)", num, num[:4], max_selections=5, key="va_pair_c")
        with c2: col = pick("Colour by (optional)", ["None"] + [c for c in cat if d[c].nunique() <= 8], "c")
        need(len(sel) >= 2, "Pick at least two columns.")
        return px.scatter_matrix(d, dimensions=sel, color=None if col == "None" else col, opacity=0.6).update_traces(diagonal_visible=False, marker_size=4)

    if kind in ("Treemap", "Sunburst"):
        need(cat, "This chart needs at least one category column.")
        with c1: path = st.multiselect("Hierarchy (1 to 3)", cat, cat[:2], max_selections=3, key=f"va_{k}_p")
        with c2: val = pick("Value", vals, "val")
        need(path, "Pick at least one category.")
        t = d[path + ([] if val == "Row count" else [val])].dropna().copy()
        t["Value"] = 1 if val == "Row count" else t[val]
        t = t[t["Value"] > 0]
        need(len(t), "No positive values to draw.")
        return (px.treemap if kind == "Treemap" else px.sunburst)(t, path=path, values="Value")

    if kind == "Funnel":
        with c1: mode = st.radio("Stages come from", ["A category column", "Numeric columns"], key="va_funnel_m", horizontal=True)
        if mode == "A category column":
            need(cat, "No category column found.")
            with c2: by = pick("Stage column", cat, "by")
            g = va_group(d, [by], "Row count", "count", 12).sort_values("Value", ascending=False)
            return px.funnel(g, x="Value", y=by)
        sel = st.multiselect("Stages in order", num, num[:4], key="va_funnel_c")
        need(sel, "Pick at least one numeric column.")
        return px.funnel(pd.DataFrame({"Stage": sel, "Value": [d[c].sum() for c in sel]}), x="Value", y="Stage")

    if kind == "Sankey":
        need(len(cat) >= 2, "A Sankey diagram needs two category columns.")
        with c1: a = pick("Source", cat, "a")
        with c2: b = pick("Target", [c for c in cat if c != a], "b")
        with c3: val = pick("Flow size", vals, "v")
        g = va_group(d, [a, b], val, "sum", 15)
        g = g.nlargest(40, "Value")
        nodes = list(dict.fromkeys([("s", x) for x in g[a]] + [("t", x) for x in g[b]]))
        ix = {n: i for i, n in enumerate(nodes)}
        return go.Figure(go.Sankey(node=dict(label=[str(n[1]) for n in nodes], pad=14, color="#3b6a8f"),
                                   link=dict(source=[ix[("s", x)] for x in g[a]], target=[ix[("t", x)] for x in g[b]],
                                             value=g["Value"], color="rgba(15,118,110,0.3)")))

    if kind == "Choropleth Map":
        need(cat, "A map needs a column of country or state names/codes.")
        with c1: loc = pick("Location column", cat, "loc")
        with c2: val = pick("Value", vals, "val")
        with c3: mode = pick("Location type", ["country names", "ISO-3", "USA-states"], "mode")
        g = va_group(d, [loc], val, "sum", 300)
        return px.choropleth(g, locations=loc, locationmode=mode, color="Value", color_continuous_scale=["#e6f4f2", "#0f766e", "#14213d"])

    if kind == "Word Cloud":
        need(WordCloud is not None, "Install the wordcloud package: python -m pip install wordcloud")
        need(texts, "A word cloud needs a text column.")
        with c1: col = pick("Text column", texts, "col")
        words = st.slider("Max words", 20, 300, 100, key="va_wc_n")
        text = " ".join(d[col].dropna().astype(str).head(20000))
        need(text.strip(), "That column has no text.")
        rng = np.random.default_rng(3)
        shade = lambda *a, **kw: PALETTE[int(rng.integers(0, 5))]
        wc = WordCloud(width=1200, height=500, mode="RGBA", background_color=None, max_words=words, color_func=shade).generate(text)
        return wc.to_array()


def visual_analytics_page():
    st.header("📈 Visual Analytics")
    num = list(df.select_dtypes(include=np.number).columns)
    dates = va_dates(df)
    objs = [c for c in df.columns if c not in num and c not in dates]
    cat = [c for c in objs if 1 < df[c].nunique() <= 300]
    texts = sorted((c for c in objs if is_text(df[c])), key=lambda c: -df[c].dropna().astype(str).str.len().mean())
    st.html('<div class="badge-row">'
            f'<span class="badge badge-blue">{bi("123")} {len(num)} numeric</span>'
            f'<span class="badge badge-teal">{bi("tags-fill")} {len(cat)} category</span>'
            f'<span class="badge badge-amber">{bi("calendar3")} {len(dates)} date</span>'
            f'<span class="badge">{bi("fonts")} {len(texts)} text</span></div>')
    group = st.segmented_control("Chart family", list(VA_MENU), default=list(VA_MENU)[0], key="va_group") or list(VA_MENU)[0]
    kind = st.selectbox(":material/insights: Chart type", VA_MENU[group], key=f"va_kind_{group}")
    try:
        with st.container(key="chart_card"):
            fig = build_chart(kind, df, num, cat, dates, texts)
            if fig is None:
                return
            if isinstance(fig, np.ndarray):
                st.image(fig, width="stretch")
            else:
                st.plotly_chart(va_style(fig), width="stretch", config={"displaylogo": False}, key=f"va_fig_{kind}")
    except Need as problem:
        st.info(str(problem), icon=":material/info:")
    except Exception as error:
        st.warning(f"This chart could not be drawn with the selected columns ({type(error).__name__}).")
    st.caption("Hover for values, drag to zoom, double-click to reset. Large point charts are sampled to 5,000 rows.")


def intro_overlay():
    """Plays the logo intro once per browser session."""
    if st.session_state.get("intro_done"):
        return
    st.session_state["intro_done"] = True
    st.markdown(compact_html(f"""
    <div class="dd-intro" aria-hidden="true"><div class="dd-core">
        <span class="dd-ring"></span><span class="dd-ring r2"></span><span class="dd-ring r3"></span>
        <div class="dd-tile">{logo_html(128, "intro-logo")}</div>
        <div class="dd-word">Data Detective</div>
    </div></div>"""), unsafe_allow_html=True)


def stop_page():
    """Show the feedback form, then stop. Used for every early exit."""
    feedback_portal()
    st.stop()


intro_overlay()

# ---------------- HEADER ----------------

st.markdown(
    compact_html(f"""
    <div class="hero">
        {logo_html(64, "hero-logo")}
        <div>
            <div class="hero-title">DATA DETECTIVE</div>
            <div class="hero-tagline">INTELLIGENT CSV INVESTIGATION PLATFORM</div>
        </div>
        <div class="hero-bars" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div>
    </div>
    <div class="hero-desc">
        Investigate datasets, Discover anomalies, Improve data quality
        and generate reports.
    </div>
    <div class="hero-rule"></div>
    """),
    unsafe_allow_html=True
)

# ---------------- SIDEBAR ----------------

# (title, URL path, icon) for every section of the app
SECTIONS = [
    ("Dashboard", "dashboard", ":material/dashboard:"),
    ("Data Explorer", "data-explorer", ":material/table_view:"),
    ("Quality Inspector", "quality-inspector", ":material/verified_user:"),
    ("Anomaly Detection", "anomaly-detection", ":material/warning:"),
    ("Visual Analytics", "visual-analytics", ":material/monitoring:"),
    ("Clean & Export", "clean-export", ":material/cleaning_services:"),
    ("Dataset Comparison", "dataset-comparison", ":material/compare_arrows:"),
    ("About", "about", ":material/info:"),
    ("Admin Feedback", "admin-feedback", ":material/settings:"),
]


def page_placeholder():
    """Page content is rendered further below, after the data has loaded."""


nav_pages = [
    st.Page(
        page_placeholder,
        title=title,
        icon=icon,
        url_path=path,
        default=(index == 0)
    )
    for index, (title, path, icon) in enumerate(SECTIONS)
]

# The built-in menu is hidden so the custom panel can sit below the brand
current_page = st.navigation(nav_pages, position="hidden")
current_page.run()
page = current_page.title

st.sidebar.markdown(
    compact_html(f"""
    <div class="brand">
        {logo_html(44, "brand-logo")}
        <div>
            <div class="brand-name">Data Detective</div>
            <div class="brand-sub">Analytics Workspace</div>
        </div>
    </div>
    <div class="side-label">NAVIGATION</div>
    """),
    unsafe_allow_html=True
)

with st.sidebar:
    with st.container(key="nav_panel"):
        for index, nav_page in enumerate(nav_pages):
            state = "active" if nav_page.title == page else "idle"

            with st.container(key=f"nav_{state}_{index}"):
                st.page_link(nav_page)

st.sidebar.markdown(
    '<div class="side-label">DATA SOURCES</div>',
    unsafe_allow_html=True
)

uploaded_file = st.sidebar.file_uploader(
    "Upload CSV Dataset",
    type=["csv"]
)
comparison_file = st.sidebar.file_uploader(
    "Upload second CSV for comparison",
    type=["csv"],
    key="comparison_csv"
)

# Rendered before any early exit so it always appears in the sidebar
st.sidebar.divider()
st.sidebar.markdown(
    compact_html(f"""
    <div class="credit-card">Created by <strong>{escape(CREATOR["name"])}</strong></div>
    <span class="badge badge-teal">Data Detective v{escape(CREATOR["version"])}</span>
    """),
    unsafe_allow_html=True
)

# ---------------- ABOUT (NO CSV NEEDED) ----------------

if page == "About":
    about_page()
    st.stop()

# ---------------- ADMIN FEEDBACK (NO CSV NEEDED) ----------------

if page == "Admin Feedback":
    admin_feedback_page()
    st.stop()

# ---------------- LANDING (NO FILE YET) ----------------

if uploaded_file is None:
    st.info("Upload a CSV file from the sidebar to start.")
    st.subheader("Your investigation toolkit")

    st.markdown(
        compact_html("""
        <div class="feature-grid">
            <div class="feature-card" style="--card-accent:#475569">
                <div class="feature-title">📊 Analytics</div>
                <div class="feature-text">Explore statistics and patterns.</div>
            </div>
            <div class="feature-card" style="--card-accent:#0f766e">
                <div class="feature-title">🛡️ Quality</div>
                <div class="feature-text">Inspect missing and duplicate records.</div>
            </div>
            <div class="feature-card" style="--card-accent:#b45309">
                <div class="feature-title">🧹 Cleaning</div>
                <div class="feature-text">Prepare and export clean datasets.</div>
            </div>
        </div>
        """),
        unsafe_allow_html=True
    )

    stop_page()

# ---------------- LOAD DATA ----------------

try:
    df = pd.read_csv(uploaded_file)
except Exception as error:
    st.error(f"Could not read the CSV file: {error}")
    stop_page()

if df.empty or len(df.columns) == 0:
    st.error("The uploaded CSV contains no usable data.")
    stop_page()

rows, cols = df.shape
missing = int(df.isna().sum().sum())
duplicates = int(df.duplicated().sum())
total_cells = rows * cols

missing_pct = missing / total_cells * 100 if total_cells else 0
duplicate_pct = duplicates / rows * 100 if rows else 0

quality_score = round(
    max(0, 100 - missing_pct * 0.7 - duplicate_pct * 0.3),
    2
)

numeric_df = df.select_dtypes(include=np.number)
categorical_df = df.select_dtypes(
    include=["object", "string", "category", "bool"]
)

# ---------------- OUTLIER ANALYSIS ----------------

outlier_counts = {}

for col in numeric_df.columns:
    values = numeric_df[col].dropna()

    if values.empty:
        outlier_counts[str(col)] = 0
        continue

    q1 = values.quantile(0.25)
    q3 = values.quantile(0.75)
    iqr = q3 - q1

    if iqr == 0:
        outlier_counts[str(col)] = 0
    else:
        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr
        outlier_counts[str(col)] = int(
            ((values < lower) | (values > upper)).sum()
        )

# ---------------- DASHBOARD ----------------

if page == "Dashboard":
    st.header("📊 Investigation Dashboard")

    st.markdown(
        compact_html(f"""
        <div class="badge-row">
            <span class="badge badge-blue">📄 {escape(str(uploaded_file.name))}</span>
            <span class="badge badge-teal">{rows:,} rows × {cols:,} columns</span>
        </div>
        """),
        unsafe_allow_html=True
    )

    a, b, c, d = st.columns(4)
    a.metric("Total Rows", f"{rows:,}")
    b.metric("Total Columns", f"{cols:,}")
    c.metric("Missing Cells", f"{missing:,}")
    d.metric("Duplicate Rows", f"{duplicates:,}")

    st.subheader("Data Quality Score")

    score_col, bar_col = st.columns([1, 2], vertical_alignment="center")

    badge_class, badge_label = quality_badge(quality_score)

    with score_col:
        st.metric("Quality Score", f"{quality_score}/100")

    with bar_col:
        st.progress(min(max(quality_score / 100, 0.0), 1.0))
        st.markdown(
            f'<span class="badge {badge_class}">{badge_label}</span>',
            unsafe_allow_html=True
        )
        st.caption(
            "This score penalizes missing cells and duplicate rows. "
            "It does not measure every aspect of data accuracy."
        )

    left, right = st.columns(2)

    with left:
        st.subheader("Column Types")
        type_counts = pd.DataFrame(
            {
                "Columns": {
                    "Numerical": len(numeric_df.columns),
                    "Categorical": len(categorical_df.columns),
                    "Other": cols - len(numeric_df.columns)
                    - len(categorical_df.columns)
                }
            }
        )
        accent_bar_chart(type_counts, "#0f766e")

    with right:
        st.subheader("Missing Values by Column")
        missing_by_col = df.isna().sum()
        missing_by_col = missing_by_col[missing_by_col > 0]

        if missing_by_col.empty:
            st.success("No missing values detected.")
        else:
            accent_bar_chart(
                missing_by_col.rename("Missing").to_frame(),
                "#3b6a8f"
            )

    st.subheader("Dataset Preview")
    show_df(df.head(10), key="preview")

# ---------------- DATASET COMPARISON ----------------

elif page == "Dataset Comparison":
    st.header("🔄 Dataset Comparison")
    st.write("Compare old and new CSV datasets.")

    if comparison_file is None:
        st.info("Upload the second CSV from the sidebar to begin comparison.")
        stop_page()

    if uploaded_file.size == 0 or comparison_file.size == 0:
        st.error("CSV file is empty. Please upload valid CSV files.")
        stop_page()

    try:
        old_df = pd.read_csv(BytesIO(uploaded_file.getvalue()))
        new_df = pd.read_csv(BytesIO(comparison_file.getvalue()))

    except pd.errors.EmptyDataError:
        st.error("CSV file has no column headers or data.")
        stop_page()

    except Exception as error:
        st.error(f"Unable to read CSV: {error}")
        stop_page()

    common_cols = [
        col for col in old_df.columns
        if col in new_df.columns
    ]

    if not common_cols:
        st.error("No common columns found in both CSV files.")
        stop_page()

    st.subheader("📊 Dataset Overview")

    c1, c2 = st.columns(2)
    c1.metric("Old Dataset Rows", len(old_df))
    c2.metric("New Dataset Rows", len(new_df))

    st.write("Common columns:", ", ".join(map(str, common_cols)))

    key_col = st.selectbox(
        "Select a unique ID column",
        common_cols
    )

    if old_df[key_col].isna().any() or new_df[key_col].isna().any():
        st.error("The ID column contains missing values.")
        stop_page()

    if old_df[key_col].duplicated().any() or new_df[key_col].duplicated().any():
        st.error("The ID column must contain unique values in both datasets.")
        stop_page()

    old = old_df.set_index(key_col)
    new = new_df.set_index(key_col)

    old_ids = set(old.index)
    new_ids = set(new.index)

    added_ids = new_ids - old_ids
    removed_ids = old_ids - new_ids
    shared_ids = old_ids & new_ids

    compare_cols = [
        col for col in common_cols if col != key_col
    ]

    changed_records = []

    for record_id in sort_ids(shared_ids):
        changed_fields = {}

        for col in compare_cols:
            old_value = old.at[record_id, col]
            new_value = new.at[record_id, col]

            both_missing = pd.isna(old_value) and pd.isna(new_value)

            if both_missing:
                continue

            if not both_missing and old_value == new_value:
                continue

            changed_fields[col] = {
                "old": old_value,
                "new": new_value
            }

        if changed_fields:
            changed_records.append({
                "ID": str(record_id),
                "Changes": changed_fields
            })

    st.subheader("🔍 Comparison Results")

    a, b, c = st.columns(3)
    a.metric("🆕 New Records", len(added_ids))
    b.metric("🗑️ Deleted Records", len(removed_ids))
    c.metric("✏️ Modified Records", len(changed_records))

    with st.expander("View New Records"):
        show_df(
            new_df[new_df[key_col].isin(added_ids)], key="added"
        )

    with st.expander("View Deleted Records"):
        show_df(
            old_df[old_df[key_col].isin(removed_ids)], key="removed"
        )

    with st.expander("View Modified Records"):
        if changed_records:
            st.json(json.loads(json.dumps(changed_records, default=str)))
        else:
            st.success("No modified records found.")

    report = {
        "id_column": str(key_col),
        "new_records": len(added_ids),
        "deleted_records": len(removed_ids),
        "modified_records": len(changed_records),
        "added_ids": [str(x) for x in sort_ids(added_ids)],
        "removed_ids": [str(x) for x in sort_ids(removed_ids)],
        "changes": changed_records
    }

    st.subheader("📥 Export Report")

    dl_json, dl_csv = st.columns(2)

    with dl_json:
        st.download_button(
            "⬇️ Download Comparison Report (JSON)",
            data=json.dumps(report, indent=4, default=str),
            file_name="comparison_report.json",
            mime="application/json",
            key="download_comparison_json"
        )

    with dl_csv:
        st.download_button(
            "⬇️ Download Comparison Report (CSV)",
            data=build_comparison_csv(
                added_ids, removed_ids, changed_records
            ),
            file_name="comparison_report.csv",
            mime="text/csv",
            key="download_comparison_csv"
        )

# ---------------- DATA EXPLORER ----------------

elif page == "Data Explorer":
    st.header("🗂️ Data Explorer")

    search = st.text_input("Search column names")

    visible_cols = [
        col for col in df.columns
        if search.lower() in str(col).lower()
    ]

    if visible_cols:
        sort_col, order_col = st.columns(2)

        with sort_col:
            # -1 means "keep the original order"
            sort_index = st.selectbox(
                "Sort rows by",
                range(-1, len(visible_cols)),
                format_func=lambda i: (
                    "Original order" if i < 0 else str(visible_cols[i])
                )
            )

        with order_col:
            order = st.selectbox("Sort order", ["Ascending", "Descending"])

        table_data = df[visible_cols]

        if sort_index >= 0:
            sort_by = visible_cols[sort_index]
            ascending = order == "Ascending"

            try:
                table_data = table_data.sort_values(
                    sort_by, ascending=ascending
                )
            except TypeError:  # mixed types: compare as text
                table_data = table_data.sort_values(
                    sort_by, ascending=ascending,
                    key=lambda values: values.astype(str)
                )

        show_df(table_data, key="explorer")
    else:
        st.warning("No columns match your search.")

    st.subheader("Column Information")

    info = pd.DataFrame({
        "Column": df.columns.astype(str),
        "Type": df.dtypes.astype(str).values,
        "Missing": df.isna().sum().values,
        "Unique": df.nunique().values
    })

    show_df(info, key="column_info", show_index=False)

    with st.expander("Statistical Summary"):
        show_df(
            df.describe(include="all").transpose().infer_objects(),
            key="summary"
        )

# ---------------- QUALITY INSPECTOR ----------------

elif page == "Quality Inspector":
    st.header("🛡️ Quality Inspector")

    constant_cols = [
        col for col in df.columns
        if df[col].nunique(dropna=False) <= 1
    ]

    q1_col, q2_col, q3_col = st.columns(3)
    q1_col.metric("Missing Cells", f"{missing:,}")
    q2_col.metric("Duplicate Rows", f"{duplicates:,}")
    q3_col.metric("Constant Columns", f"{len(constant_cols):,}")

    if missing == 0 and duplicates == 0:
        st.success("No missing cells or duplicate rows detected.")
    else:
        st.warning("Review the detected data quality issues.")

    missing_report = pd.DataFrame({
        "Column": df.columns.astype(str),
        "Missing Count": df.isna().sum().values,
        "Missing %": (
            df.isna().mean().values * 100
        ).round(2)
    })

    st.subheader("Missing Values")
    show_df(missing_report, key="missing", show_index=False)

    st.subheader("Duplicate Records")
    st.write(f"Detected duplicate rows: **{duplicates}**")

    st.subheader("Constant Columns")

    if constant_cols:
        st.write(constant_cols)
    else:
        st.success("No constant columns detected.")

# ---------------- ANOMALY DETECTION ----------------

elif page == "Anomaly Detection":
    st.header("🚨 Anomaly Detection")
    st.caption("Numerical outliers detected using the IQR method.")

    if numeric_df.empty:
        st.info("No numerical columns found.")
    else:
        outlier_report = pd.DataFrame({
            "Column": list(outlier_counts.keys()),
            "Outlier Count": list(outlier_counts.values())
        })

        show_df(outlier_report, key="outliers", show_index=False)

        selected = st.selectbox(
            "Inspect a numerical column",
            list(numeric_df.columns)
        )

        values = numeric_df[selected].dropna()

        if not values.empty:
            q1 = values.quantile(0.25)
            q3 = values.quantile(0.75)
            iqr = q3 - q1

            if iqr > 0:
                lower = q1 - 1.5 * iqr
                upper = q3 + 1.5 * iqr

                unusual = values[
                    (values < lower) | (values > upper)
                ]

                m1, m2, m3 = st.columns(3)
                m1.metric("Lower threshold", f"{float(lower):,.4g}")
                m2.metric("Upper threshold", f"{float(upper):,.4g}")
                m3.metric("Detected values", len(unusual))

                if unusual.empty:
                    st.markdown(
                        '<span class="badge badge-green">'
                        "No outliers in this column</span>",
                        unsafe_allow_html=True
                    )
                else:
                    st.markdown(
                        '<span class="badge badge-amber">'
                        f"{len(unusual)} outlier value(s) found</span>",
                        unsafe_allow_html=True
                    )
                    show_df(
                        unusual.rename("Value").to_frame(),
                        key=f"unusual_{selected}"
                    )
            else:
                st.info(
                    "IQR is zero; this column needs special review."
                )

            fig, ax, fg, transparent = themed_figure(figsize=(9, 4))
            ax.boxplot(values, **boxplot_kwargs(fg))
            ax.set_title(f"Outliers: {selected}")
            show_figure(fig, transparent)

    st.caption(
        "Outliers are unusual statistical values, not necessarily errors."
    )

# ---------------- VISUAL ANALYTICS ----------------

elif page == "Visual Analytics":
    visual_analytics_page()

# ---------------- CLEAN & EXPORT ----------------

elif page == "Clean & Export":
    st.header("🧹 Clean & Export")

    st.write(
        "Choose cleaning options. The original uploaded data "
        "remains unchanged."
    )

    opt1, opt2, opt3 = st.columns(3)

    with opt1:
        remove_dupes = st.checkbox(
            "Remove duplicate rows",
            value=True
        )

    with opt2:
        fill_numeric = st.checkbox(
            "Fill numerical missing values with median",
            value=False
        )

    with opt3:
        fill_category = st.checkbox(
            "Fill categorical missing values with mode",
            value=False
        )

    cleaned = df.copy()

    if remove_dupes:
        cleaned = cleaned.drop_duplicates()

    if fill_numeric:
        for col in cleaned.select_dtypes(include=np.number):
            median = cleaned[col].median()

            if pd.notna(median):
                cleaned[col] = cleaned[col].fillna(median)

    if fill_category:
        for col in cleaned.select_dtypes(
            include=["object", "string", "category", "bool"]
        ):
            modes = cleaned[col].mode(dropna=True)

            if not modes.empty:
                cleaned[col] = cleaned[col].fillna(modes.iloc[0])

    m1, m2, m3 = st.columns(3)
    m1.metric("Original Rows", len(df))
    m2.metric("Cleaned Rows", len(cleaned))
    m3.metric(
        "Remaining Missing Cells",
        int(cleaned.isna().sum().sum())
    )

    st.subheader("Cleaned Data Preview")
    show_df(cleaned.head(20), key="cleaned")

    report = {
        "project": "Data Detective",
        "generated_at": datetime.now().isoformat(
            timespec="seconds"
        ),
        "original_rows": int(rows),
        "original_columns": int(cols),
        "missing_cells": int(missing),
        "duplicate_rows": int(duplicates),
        "quality_score": quality_score,
        "outlier_counts": outlier_counts,
        "cleaned_rows": int(len(cleaned)),
        "remaining_missing_cells": int(
            cleaned.isna().sum().sum()
        )
    }

    st.subheader("📥 Export")

    d1, d2 = st.columns(2)

    with d1:
        st.download_button(
            "⬇️ Download Cleaned CSV",
            data=cleaned.to_csv(index=False).encode("utf-8"),
            file_name="cleaned_dataset.csv",
            mime="text/csv"
        )

    with d2:
        st.download_button(
            "⬇️ Download JSON Report",
            data=json.dumps(report, indent=4),
            file_name="investigation_report.json",
            mime="application/json"
        )

# ---------------- FEEDBACK (BOTTOM OF EVERY PAGE) ----------------

feedback_portal()
