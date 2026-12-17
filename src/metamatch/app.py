import os
from html import escape
import warnings
import logging

# Keep the TensorFlow and library notices the ML imports print at startup out of the console
os.environ['TF_ENABLE_ONEDNN_OPTS'] = '0'
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2'
warnings.filterwarnings('ignore', category=UserWarning, module='triton')
warnings.filterwarnings('ignore', category=FutureWarning, module='google.api_core')
logging.getLogger('tensorflow').setLevel(logging.ERROR)

import streamlit as st
import sys
from pathlib import Path

# `streamlit run src/metamatch/app.py` runs this file as a script, so src goes on the path for the package imports
sys.path.append(str(Path(__file__).resolve().parent.parent))

from metamatch.utils import is_pokepaste_url, fetch_pokepaste, extract_pokemon_names

from metamatch.team import readTeam, detectRole, addComments, coverageCheck, looks_like_champions
from metamatch.suggestions import get_suggestions
from metamatch import config
from metamatch import storage
from metamatch import tour
from metamatch import strategy_data
from metamatch import meta_pulse
from metamatch.sprites import get_sprite
from metamatch.ui import how_it_works, DASHBOARD_TABS, page_header, section_header, calc_guard
from metamatch.tabs import (
    tab_banner,
    tab_quick_match, tab_move_search, tab_replay,
    tab_overview as tab_overview_mod, tab_audit, tab_threats,
    tab_coach_guide, tab_recommender as tab_recommender_mod, tab_matrix as tab_matrix_mod,
    tab_speed_tiers, tab_chat as tab_chat_mod, tab_meta_pulse, tab_spread_lab, tab_preview, tab_strategy_search,
)

# The tab icon is the logo's emblem without the wordmark (assets/images/favicon.png)
st.set_page_config(page_title="MetaMatch", page_icon=str(config.BASE_DIR / "assets" / "images" / "favicon.png"),
                   layout="wide")

# App wide styles
st.html(r'''
<style>

    /* Page spacing, background and font */
    .main .block-container { padding-top: 2rem; padding-bottom: 0rem; }
    .stApp { background: radial-gradient(circle at 50% 50%, #1a1f2e 0%, #0f1219 100%); color: #e0e0e0; font-family: 'Inter', sans-serif; }

    /* Streamlit's header bar blends into the page */
    .stApp > header { background-color: transparent; }

    /* Top bar: pill links, the page you're on lit in the brand cyan, a fading line under the bar */
    .stApp > header { background-image: linear-gradient(90deg, rgba(0,212,255,0.45), rgba(0,255,204,0.12) 45%, transparent 85%);
        background-size: 100% 1px; background-repeat: no-repeat; background-position: bottom; }
    [data-testid="stTopNavLinkContainer"] { gap: 4px; }
    [data-testid="stTopNavLink"] { border-radius: 999px; padding: 6px 14px; border: 1px solid transparent;
        background: transparent; transition: background 0.15s ease, border-color 0.15s ease, color 0.15s ease; }
    [data-testid="stTopNavLink"] p { font-weight: 600; color: #aab3c5; transition: color 0.15s ease; }
    [data-testid="stTopNavLink"] [data-testid="stIconMaterial"] { color: #7f8aa0; transition: color 0.15s ease; }
    [data-testid="stTopNavLink"]:hover { background: rgba(0,212,255,0.07); border-color: rgba(0,212,255,0.22); }
    [data-testid="stTopNavLink"]:hover p, [data-testid="stTopNavLink"]:hover [data-testid="stIconMaterial"] { color: #e8ecf3; }
    [data-testid="stTopNavLink"][aria-current="page"] { background: rgba(0,212,255,0.13); border-color: rgba(0,212,255,0.5);
        box-shadow: 0 0 14px rgba(0,212,255,0.16), inset 0 1px 0 rgba(255,255,255,0.05); }
    [data-testid="stTopNavLink"][aria-current="page"] p { color: #dff9ff; }
    [data-testid="stTopNavLink"][aria-current="page"] [data-testid="stIconMaterial"] { color: #00d4ff; }

    /* Format picker: one pill group like the top bar, the format you're on lit in cyan */
    .st-key-format_row [role="radiogroup"] { gap: 4px; padding: 4px; border-radius: 999px;
        border: 1px solid rgba(255,255,255,0.12); background: rgba(255,255,255,0.03); }
    .st-key-format_row [role="radiogroup"] button { min-height: 40px; padding: 6px 18px; border: none !important;
        border-radius: 999px !important; background: transparent; box-shadow: none;
        transition: background 0.15s ease, box-shadow 0.15s ease; }
    .st-key-format_row [role="radiogroup"] button p { font-size: 1rem; font-weight: 600; color: #aab3c5; }
    .st-key-format_row [role="radiogroup"] button:hover { background: rgba(0,212,255,0.07); }
    .st-key-format_row [role="radiogroup"] button:hover p { color: #e8ecf3; }
    .st-key-format_row [role="radiogroup"] button[aria-checked="true"] { background: rgba(0,212,255,0.15);
        box-shadow: inset 0 0 0 1px rgba(0,212,255,0.55), 0 0 14px rgba(0,212,255,0.16); }
    .st-key-format_row [role="radiogroup"] button[aria-checked="true"] p { color: #dff9ff; }
    .st-key-format_row > div > div [data-testid="stMarkdownContainer"] > p > strong { font-size: 1.05rem; }
    /* On a phone the five formats wrap onto two lines instead of running off the screen */
    @media (max-width: 640px) {
        .st-key-format_row [role="radiogroup"] { flex-wrap: wrap; justify-content: center; border-radius: 22px; }
        .st-key-format_row [role="radiogroup"] button { padding: 6px 14px; min-height: 36px; }
        .st-key-format_row [role="radiogroup"] button p { font-size: .92rem; }
    }

    /* The paste box starts short and grows to full height once you click in or paste a team */
    .st-key-team_hero textarea { transition: height 0.25s ease; }
    .st-key-team_hero textarea:focus, .st-key-team_hero textarea:not(:placeholder-shown) { height: 220px !important; }

    /* The browser store's invisible component (shared deployment) takes no space on the page */
    .st-key-mm_store_slot { position: absolute !important; width: 0 !important; height: 0 !important; overflow: hidden !important; }

    /* Loading: the MetaMatch logo spins in place of Streamlit's default spinner */
    [data-testid="stSpinnerIcon"] { width: 30px !important; height: 30px !important; border: none !important;
        background: url("/app/static/logo_spinner.png") center / contain no-repeat !important;
        animation: mm-spin 1.1s linear infinite !important; filter: drop-shadow(0 0 6px rgba(0, 212, 255, .35)); }
    [data-testid="stSpinnerIcon"] > * { display: none !important; }
    [data-testid="stSpinner"] { color: #9fb0cc; font-weight: 500; }
    @keyframes mm-spin { to { transform: rotate(360deg); } }
    @media (prefers-reduced-motion: reduce) { [data-testid="stSpinnerIcon"] { animation: mm-pulse 1.6s ease-in-out infinite !important; } }
    @keyframes mm-pulse { 50% { opacity: .45; } }

    /* Sidebar: translucent panel with a blurred backdrop */
    [data-testid="stSidebar"] { background: rgba(255, 255, 255, 0.02) !important; backdrop-filter: blur(20px); border-right: 1px solid rgba(255, 255, 255, 0.05); }
    [data-testid="stSidebar"] .stMarkdown h1, [data-testid="stSidebar"] .stMarkdown h2 { color: #00d4ff; text-shadow: 0 0 10px rgba(0, 212, 255, 0.3); }

    /* st.metric cards */
    div[data-testid="stMetric"] { background: rgba(255, 255, 255, 0.03); padding: 15px; border-radius: 12px; border: 1px solid rgba(255, 255, 255, 0.05); box-shadow: 0 4px 15px rgba(0,0,0,0.2); }
    div[data-testid="stMetricValue"] { font-family: 'Inter', sans-serif; font-weight: 800 !important; color: #fff !important; text-shadow: 0 0 15px rgba(255,255,255,0.2); font-size: clamp(1.4rem, 2.2vw, 2.1rem) !important; }
    div[data-testid="stMetricLabel"] { color: #888 !important; text-transform: uppercase; letter-spacing: 1px; font-size: 0.75rem !important; }

    /* Recent team cards: link and remove button stay on one line, a long label ends in an ellipsis */
    [class*="st-key-recentrow_"] { flex-wrap: nowrap !important; }
    [class*="st-key-recentrow_"] [data-testid="stPageLink"] { flex: 1 1 auto; min-width: 0; overflow: hidden; }
    [class*="st-key-recentrow_"] [data-testid="stPageLink"] a, [class*="st-key-recentrow_"] [data-testid="stPageLink"] p {
        min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    [class*="st-key-forget_"] { flex: 0 0 auto; }
    /* History heading: the title, and a small sweep icon that asks before clearing */
    .st-key-hist_head { flex-wrap: nowrap !important; justify-content: space-between; }
    .st-key-hist_head [data-testid="stMarkdownContainer"] p { margin: 0; }
    .st-key-hist_head [data-testid="stMarkdownContainer"] span[role="img"] { color: #7fe6ff; margin-right: 4px; }
    div.st-key-hist_clear button { width: auto !important; min-height: 0 !important; padding: 2px 6px !important;
      border: none !important; background: transparent !important; box-shadow: none !important; color: #8a93a6 !important; }
    div.st-key-hist_clear button:hover, div.st-key-hist_clear button[aria-expanded="true"] { color: #ff9b9b !important;
      transform: none !important; }
    div.st-key-hist_clear button div[aria-hidden="true"] { display: none; }
    /* The confirm opens under the icon, toward the sidebar, at a compact width */
    [data-testid="stPopoverBody"]:has(.hist-ask) { width: 244px !important; min-width: 0 !important; margin-left: -206px; }
    [data-testid="stPopoverBody"]:has(.del-ask) { width: 244px !important; min-width: 0 !important; margin-left: -118px; }
    .sb-ask { display: flex; flex-direction: column; gap: 3px; margin-bottom: 4px; }
    .sb-ask b { color: #fff; font-size: 0.9rem; overflow-wrap: anywhere; }
    .sb-ask span { color: #8a93a6; font-size: 0.78rem; }
    /* Saved teams: Open and Delete as a matching pair of pills on one row (Delete asks first, like Clear history) */
    .st-key-saved_actions { flex-wrap: nowrap !important; gap: 8px !important; }
    .st-key-saved_actions > div { flex: 1 1 0 !important; min-width: 0; width: auto !important; }
    .st-key-saved_actions [data-testid="stPageLink"] a, div.st-key-saved_delete button {
      height: 38px; min-height: 38px !important; width: 100% !important; justify-content: center; border-radius: 10px !important;
      font-weight: 700 !important; box-shadow: none !important; transition: background .15s ease, border-color .15s ease, color .15s ease; }
    .st-key-saved_actions [data-testid="stPageLink"] a { display: flex; align-items: center; padding: 0 10px;
      color: #7fe6ff !important; background: rgba(0,212,255,0.10); border: 1px solid rgba(0,212,255,0.38); }
    .st-key-saved_actions [data-testid="stPageLink"] a:hover { color: #fff !important; background: rgba(0,212,255,0.2);
      border-color: rgba(0,212,255,0.7); }
    .st-key-saved_actions [data-testid="stPageLink"] a p, .st-key-saved_actions [data-testid="stPageLink"] a span { color: inherit !important;
      font-weight: 700 !important; }
    div.st-key-saved_delete button { color: #ffb0b0 !important; background: rgba(255,123,123,0.08) !important;
      border: 1px solid rgba(255,123,123,0.38) !important; }
    div.st-key-saved_delete button:hover, div.st-key-saved_delete button[aria-expanded="true"] { color: #fff !important;
      background: rgba(255,123,123,0.18) !important; border-color: rgba(255,123,123,0.7) !important; transform: none !important; }
    div.st-key-saved_delete button div[aria-hidden="true"] { display: none; }
    div.st-key-saved_delete_yes button, div.st-key-hist_yes button { color: #ffb0b0 !important;
      background: rgba(255,123,123,0.10) !important; border: 1px solid rgba(255,123,123,0.4) !important; box-shadow: none !important; }
    div.st-key-saved_delete_yes button:hover, div.st-key-hist_yes button:hover { background: rgba(255,123,123,0.2) !important;
      border-color: rgba(255,123,123,0.7) !important; color: #fff !important; transform: none !important; }


    /* Small remove buttons on the sidebar's recent team cards */
    [class*="st-key-forget_"] button { width: auto !important; min-height: 0 !important; padding: 2px 4px !important;
        background: transparent !important; border: none !important; color: #6b7487 !important; box-shadow: none !important; }
    [class*="st-key-forget_"] button:hover { color: #ff7b7b !important; transform: none !important; }

    /* Buttons: translucent cyan */
    .stButton > button { background: rgba(0, 212, 255, 0.1) !important; color: #00d4ff !important; border: 1px solid #00d4ff !important; backdrop-filter: blur(5px); border-radius: 8px !important; font-weight: 600 !important; transition: all 0.3s ease !important; width: 100%; }
    .stButton > button:hover { background: rgba(0, 212, 255, 0.2) !important; box-shadow: 0 0 20px rgba(0, 212, 255, 0.4) !important; transform: scale(1.02); }

    /* Form buttons: solid cyan primary with dark text (white on cyan is unreadable), glass secondary */
    [data-testid="stBaseButton-primaryFormSubmit"] { background: #00d4ff !important; color: #04141a !important; border: 1px solid #00d4ff !important; font-weight: 600 !important; }
    [data-testid="stBaseButton-primaryFormSubmit"]:hover { box-shadow: 0 0 20px rgba(0, 212, 255, 0.45) !important; }
    [data-testid="stBaseButton-secondaryFormSubmit"] { background: rgba(0, 212, 255, 0.1) !important; color: #00d4ff !important; border: 1px solid #00d4ff !important; font-weight: 600 !important; }
    [data-testid="stBaseButton-secondaryFormSubmit"]:hover { background: rgba(0, 212, 255, 0.2) !important; }

    /* Saved team preview: sprite tiles glowing in each member's type colour */
    .mm-sprites { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; margin: 4px 0 6px; }
    .mm-sprite { position: relative; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px;
                 padding: 6px 4px 5px; border-radius: 10px; background: rgba(255, 255, 255, 0.03);
                 border: 1px solid color-mix(in srgb, var(--glow) 45%, transparent);
                 box-shadow: 0 0 14px -5px var(--glow), inset 0 0 16px -11px var(--glow); transition: transform 0.2s ease, box-shadow 0.2s ease; }
    .mm-sprite:hover { transform: translateY(-2px); box-shadow: 0 0 18px -3px var(--glow), inset 0 0 18px -10px var(--glow); }
    .mm-sprite img { width: 56px; height: 56px; object-fit: contain; filter: drop-shadow(0 0 6px color-mix(in srgb, var(--glow) 70%, transparent)); }
    .mm-sprite small { max-width: 100%; font-size: 0.62rem; color: #aab3c5; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    /* Six sprites share the card's width: each shrinks below 34px rather than spill past the border */
    .mm-strip { display: flex; gap: 4px; margin: 2px 0 4px; width: 100%; min-width: 0; }
    .mm-mini { flex: 1 1 0; min-width: 0; max-width: 34px; aspect-ratio: 1; border-radius: 50%; display: flex;
               align-items: center; justify-content: center; box-sizing: border-box;
               background: rgba(255, 255, 255, 0.04); border: 1px solid color-mix(in srgb, var(--glow) 55%, transparent);
               box-shadow: 0 0 10px -4px var(--glow); }
    .mm-mini img { width: 88%; height: 88%; object-fit: contain; }
    [data-testid="stSidebar"] [class*="st-key-recent_"] { padding: 8px 10px !important; gap: 2px !important; }
    .mm-sprite-missing { width: 56px; height: 56px; display: flex; align-items: center; justify-content: center; color: #6b7487; font-weight: 700; }
    /* Set card on hover or keyboard focus; edge columns align to their edge so the narrow sidebar never clips it */
    .mm-sprite:focus-visible { outline: 2px solid var(--glow); outline-offset: 2px; }
    .mm-set { position: absolute; top: calc(100% + 6px); left: 50%; transform: translateX(-50%); z-index: 20; width: 220px;
              padding: 10px 12px; border-radius: 10px; background: #141a26; border: 1px solid color-mix(in srgb, var(--glow) 55%, transparent);
              box-shadow: 0 8px 28px rgba(0, 0, 0, 0.55), 0 0 16px -6px var(--glow);
              font-size: 0.74rem; line-height: 1.45; color: #d5dbe7; text-align: left;
              opacity: 0; visibility: hidden; pointer-events: none; transition: opacity 0.15s ease; }
    .mm-set b { color: #fff; font-weight: 600; }
    .mm-set ul { margin: 6px 0 0 !important; padding-left: 16px !important; }
    .mm-set li { margin: 0 !important; padding: 0 !important; font-size: 0.74rem !important; line-height: 1.45 !important; }
    .mm-sprite:nth-child(3n+1) .mm-set { left: 0; transform: none; }
    .mm-sprite:nth-child(3n) .mm-set { left: auto; right: 0; transform: none; }
    .mm-sprite:hover .mm-set, .mm-sprite:focus-visible .mm-set { opacity: 1; visibility: visible; }
    .mm-sprite:hover, .mm-sprite:focus-visible { z-index: 21; }
    @media (prefers-reduced-motion: reduce) { .mm-sprite { transition: none; } .mm-sprite:hover { transform: none; } }

    /* Logo glow */
    [data-testid="stMarkdownContainer"] img[alt="MetaMatch logo"], .st-key-brand_logo img { display: block; margin: 0 auto; width: 210px; max-width: 60vw; height: auto; filter: drop-shadow(0 0 22px rgba(0, 212, 255, 0.35)) drop-shadow(0 0 6px rgba(0, 212, 255, 0.25)); }
    @media (prefers-reduced-motion: reduce) { [data-testid="stMarkdownContainer"] img[alt="MetaMatch logo"] { content: url("/app/static/logo.png"); } }

    /* Tabs */
    .stTabs [data-baseweb="tab-list"] { gap: 10px; background-color: transparent; }
    .stTabs [data-baseweb="tab"] { background: rgba(255, 255, 255, 0.02) !important; border: 1px solid rgba(255, 255, 255, 0.05) !important; border-radius: 8px 8px 0 0 !important; color: #888 !important; padding: 10px 20px !important; }
    .stTabs [aria-selected="true"] { background: rgba(0, 212, 255, 0.05) !important; border-color: #00d4ff !important; color: #00d4ff !important; box-shadow: 0 -4px 10px rgba(0, 212, 255, 0.1); }

    /* Paste box */
    .stTextArea textarea { background: rgba(0, 0, 0, 0.2) !important; color: #00ffcc !important; font-family: 'JetBrains Mono', monospace !important; border: 1px solid rgba(255, 255, 255, 0.1) !important; border-radius: 10px !important; }
    .stTextArea textarea:focus { border-color: #00d4ff !important; box-shadow: 0 0 10px rgba(0, 212, 255, 0.2) !important; }

    /* Pokemon cards */
    .pokemon-card { background: rgba(255, 255, 255, 0.03); backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px); border-radius: 16px; padding: 20px; margin-bottom: 20px; transition: transform 0.3s ease, box-shadow 0.3s ease; position: relative; overflow: hidden; }
    .pokemon-card:hover { transform: translateY(-5px); }
    .poke-name { font-size: 1.4rem; font-weight: 700; margin-bottom: 5px; color: #fff; }
    .role-badge { display: inline-block; background: rgba(255, 255, 255, 0.05); padding: 2px 8px; border-radius: 6px; font-size: 0.75rem; margin-right: 4px; border: 1px solid rgba(255,255,255,0.1); color: #ddd; }

    /* Scrollbars */
    ::-webkit-scrollbar { width: 8px; }
    ::-webkit-scrollbar-track { background: rgba(0,0,0,0.1); }
    ::-webkit-scrollbar-thumb { background: rgba(255,255,255,0.1); border-radius: 10px; }
    ::-webkit-scrollbar-thumb:hover { background: rgba(0, 212, 255, 0.3); }

    /* Card entrance animation */
    @keyframes fadeInUp { from { opacity: 0; transform: translateY(20px); } to { opacity: 1; transform: translateY(0); } }

    @keyframes pulseGlow { 0% { box-shadow: 0 0 10px rgba(0, 212, 255, 0.2); } 50% { box-shadow: 0 0 20px rgba(0, 212, 255, 0.4); } 100% { box-shadow: 0 0 10px rgba(0, 212, 255, 0.2); } }

    .pokemon-card { animation: fadeInUp 0.6s ease-out forwards; }

    /* Progress bars: cyan gradient */
    div[data-testid="stProgress"] > div > div > div > div { background-image: linear-gradient(90deg, #00d4ff, #00ffcc) !important; box-shadow: 0 0 15px rgba(0, 212, 255, 0.5); }

    /* Dividers fade out at both ends */
    hr { border: 0; height: 1px; background: linear-gradient(90deg, transparent, rgba(0, 212, 255, 0.5), transparent); margin: 2rem 0; }

    /* Two faint glows behind the page */
    .stApp::before { content: ""; position: fixed; top: 0; left: 0; width: 100%; height: 100%; background:
            radial-gradient(circle at 20% 30%, rgba(0, 212, 255, 0.05) 0%, transparent 20%),
            radial-gradient(circle at 80% 70%, rgba(0, 255, 204, 0.05) 0%, transparent 20%);
            pointer-events: none; z-index: -1; }
</style>
''')

TYPE_MAP = {
    'Fire': {'color': '#FF4422', 'icon': '🔥'}, 'Water': {'color': '#3399FF', 'icon': '💧'},
    'Grass': {'color': '#77CC55', 'icon': '🌿'}, 'Electric': {'color': '#FFCC33', 'icon': '⚡'},
    'Psychic': {'color': '#FF5599', 'icon': '🔮'}, 'Ice': {'color': '#66CCFF', 'icon': '❄️'},
    'Fighting': {'color': '#BB5544', 'icon': '🥊'}, 'Poison': {'color': '#AA5599', 'icon': '☠️'},
    'Ground': {'color': '#DDBB55', 'icon': '🏜️'}, 'Flying': {'color': '#8899FF', 'icon': '🕊️'},
    'Bug': {'color': '#AABB22', 'icon': '🐞'}, 'Rock': {'color': '#BBAA66', 'icon': '🪨'},
    'Ghost': {'color': '#6666BB', 'icon': '👻'}, 'Dragon': {'color': '#7766EE', 'icon': '🐲'},
    'Dark': {'color': '#775544', 'icon': '🌑'}, 'Steel': {'color': '#AAAABB', 'icon': '⚙️'},
    'Fairy': {'color': '#EE99AA', 'icon': '✨'}, 'Normal': {'color': '#AAAA99', 'icon': '⚪'}
}

@st.cache_data(ttl=300)
def _cached_teams():
    return storage.list_teams_detailed()


def get_cached_teams():
    """Saved teams. A shared deployment keeps them per browser, so they must never go through st.cache_data
    (shared by every visitor)."""
    return storage.list_teams_detailed() if config.BROWSER_SAVE else _cached_teams()


get_cached_teams.clear = _cached_teams.clear

# Session state. The analysed team lives in session; /team?t=<id> can rebuild it from the local store
if 'pokemon_names' not in st.session_state:
    st.session_state.pokemon_names = []
if 'default_input' not in st.session_state:
    st.session_state.default_input = ""
if 'chat_messages' not in st.session_state:
    st.session_state.chat_messages = []
# Shared deployment: mark the run, and take in this visitor's saved teams once their browser has sent them
if config.BROWSER_SAVE:
    from metamatch import browser_store
    browser_store.start_run()
if 'format_id' not in st.session_state:
    # A new session (first load or refresh): a ?format= link wins, then the last format used on this machine
    linked = st.query_params.get("format")
    remembered = storage.get_pref("format") if storage.enabled() else None
    st.session_state.format_id = next((f for f in (linked, remembered) if f in config.FORMATS), config.DEFAULT_FORMAT)
elif config.BROWSER_SAVE and storage.enabled() and not st.session_state.get("_mm_prefs_applied"):
    # The browser's copy arrives a run after the session starts: apply its remembered format then, once
    st.session_state["_mm_prefs_applied"] = True
    remembered = storage.get_pref("format")
    if remembered in config.FORMATS and not st.query_params.get("format"):
        st.session_state.format_id = remembered
        st.session_state["format_picker"] = remembered

# A real OU team, so anyone can see the dashboard without a Showdown export
SAMPLE_TEAM = """Gholdengo @ Choice Scarf
Ability: Good as Gold
Tera Type: Steel
EVs: 252 SpA / 4 SpD / 252 Spe
Timid Nature
- Make It Rain
- Shadow Ball
- Trick
- Focus Blast

Great Tusk @ Booster Energy
Ability: Protosynthesis
Tera Type: Ground
EVs: 252 Atk / 4 SpD / 252 Spe
Jolly Nature
- Headlong Rush
- Ice Spinner
- Rapid Spin
- Knock Off

Kingambit @ Black Glasses
Ability: Supreme Overlord
Tera Type: Dark
EVs: 252 HP / 252 Atk / 4 SpD
Adamant Nature
- Swords Dance
- Kowtow Cleave
- Sucker Punch
- Iron Head

Dragapult @ Heavy-Duty Boots
Ability: Infiltrator
Tera Type: Ghost
EVs: 252 SpA / 4 SpD / 252 Spe
Timid Nature
- Draco Meteor
- Shadow Ball
- U-turn
- Will-O-Wisp

Corviknight @ Leftovers
Ability: Pressure
Tera Type: Dragon
EVs: 252 HP / 168 Def / 88 SpD
Impish Nature
- Body Press
- Brave Bird
- Roost
- Defog

Slowking-Galar @ Heavy-Duty Boots
Ability: Regenerator
Tera Type: Water
EVs: 252 HP / 4 Def / 252 SpD
Sassy Nature
- Future Sight
- Sludge Bomb
- Chilly Reception
- Slack Off"""


def load_team(pokemon_data, fmt_id):
    """Analyses a paste into session state. Returns the team id, or None after showing an error."""
    from metamatch import share
    code = share.code_in(pokemon_data)
    if code:
        got = share.decode(code)
        if not got:
            st.error("That share link is broken or cut off. Ask for the link again.")
            return None
        pokemon_data, fmt_id = got
    if is_pokepaste_url(pokemon_data):
        with st.spinner("Fetching team from pokepast.es..."):
            fetched = fetch_pokepaste(pokemon_data)
        if not fetched:
            st.error("Couldn't fetch that pokepast.es link. Check the URL and try again.")
            return None
        pokemon_data = fetched
        st.toast("Loaded team from pokepast.es")

    with st.spinner("Analyzing team dynamics..."):
        try:
            champions_like = looks_like_champions(pokemon_data)
            team, team_weakness = readTeam(pokemon_data, fmt_id)
        except Exception:
            # A paste this broken would otherwise crash the page for everyone who opens its share link
            logging.exception("Couldn't read a pasted team")
            st.error("Couldn't read that team. Paste a Showdown export, one Pokémon per block.")
            return None
        if not team:
            st.error("No Pokémon found in that paste. Paste a Showdown export, one Pokémon per block.")
            return None
        if len(team) > 6:
            st.error(f"That paste has {len(team)} Pokémon. A team has six, so paste one team at a time.")
            return None
        if champions_like != (config.format_game(fmt_id) == "champions"):
            st.toast(f"This team doesn't look like a {config.FORMATS[fmt_id]['label']} team. Check the format picker.")
        unknown = [p['Pokemon'] for p in team.values() if not p.get('Type')]
        if unknown:
            st.error(f"Couldn't recognise {', '.join(unknown)}. Check the spelling, or paste a Showdown export.")
            return None
        detectRole(team)
        addComments(team)
        analysis = {
            'team': team,
            'weakness': team_weakness,
            'coverage': coverageCheck(team),
            'suggestions': get_suggestions(team),
        }

    # The id is a hash of format + paste, so the same team always gets the same link
    tid = storage.remember_team(pokemon_data, fmt_id) if storage.enabled() else storage.team_id(pokemon_data, fmt_id)
    st.session_state.update(
        analysis=analysis, pokemon_data=pokemon_data, default_input=pokemon_data,
        pokemon_names=extract_pokemon_names(pokemon_data), format_id=fmt_id, team_id=tid,
        # Each team keeps its own coach conversation; a new team never inherits the last one's chat
        chat_messages=storage.chat_messages(tid) if storage.enabled() else [], chat_state=None,
    )
    return tid


def build_from_names(text, fmt_id):
    """Names or a style typed on Home ("rain team with barraskewda"). Six names with sets open the analysis right
    away; fewer are filled from real ladder teams (toward the style, when one is named) and opened in Quick Match, so
    the player sees every pick and can swap any of them. A style alone opens Quick Match on its starter cards."""
    from metamatch.engine import builder, team_fill
    names, unknown, style = team_fill.parse_request(text, fmt_id)
    if not names and not style:
        st.warning(f"None of those Pokémon have a {config.format_info(fmt_id)['label']} record this month. "
                   "Check the format picker.")
        return
    # All six named and each has a set: nothing to fill, so straight to the analysis on their usual sets
    sets = builder.team_sets([(n, None) for n in names], fmt_id)
    if len(names) == team_fill.TEAM_SIZE and all(sets):
        open_team(builder.team_paste(sets, fmt_id), fmt_id)
        return
    team, filled = [], []
    if names:
        with st.spinner("Building your team..."):
            team, filled = team_fill.fill(names, fmt_id, style=style,
                                          has_set=lambda n: builder.member_set(n, fmt_id) is not None)
    st.session_state[f"qm_build_{fmt_id}"] = {"team": team, "filled": filled, "unknown": unknown, "style": style}
    st.switch_page(TOOL_PAGES["quick-match"])


def open_team(pokemon_data, fmt_id):
    """Analyses a paste and opens it on the Team page as /team?t=<id>, a real history entry Back understands."""
    tid = load_team(pokemon_data, fmt_id)
    if tid:
        st.switch_page(TEAM_PAGE, query_params={"t": tid})


def set_card(name, p):
    """Hover card with a saved Pokemon's set, laid out like a Showdown export."""
    if not p:
        return ""
    head = escape(name) + (f" @ {escape(p['Item'])}" if p.get('Item') else "")
    lines = [f'<b>{head}</b>']
    meta = [f"Ability: {escape(p['Ability'])}"] if p.get('Ability') else []
    if p.get('Tera Type'):
        meta.append(f"Tera: {escape(p['Tera Type'])}")
    if meta:
        lines.append(" · ".join(meta))
    spread = p.get('SP') or p.get('EVs') or {}
    unit = " SP" if p.get('SP') else ""
    evs = " / ".join(f"{v} {k}" for k, v in spread.items() if v)
    nature = f"{escape(p['Nature'])} " if p.get('Nature') else ""
    if nature or evs:
        lines.append(f"{nature}{escape(evs)}{unit}".strip())
    moves = "".join(f"<li>{escape(m['name'])}</li>" for m in p.get('Moves', []))
    return f'<div class="mm-set">{"<br>".join(lines)}<ul>{moves}</ul></div>'


@st.cache_data(show_spinner=False, max_entries=256)
def parsed_team(raw_text, fmt_id):
    """Members of a stored paste ({name: set}) for previews; cheap, the dex is local."""
    team, _ = readTeam(raw_text, fmt_id)
    return {p.get('Pokemon'): p for p in team.values()}


def team_tiles(t):
    """Sprite tiles glowing in each member's type colour, with the set on hover, for a stored team."""
    sets = parsed_team(t['raw_text'], t['format'])
    tiles = []
    for name in t['pokemon_names'][:6]:
        p = sets.get(name, {})
        glow = TYPE_MAP.get((p.get('Type') or ['Normal'])[0], {'color': '#00d4ff'})['color']
        sprite = escape(get_sprite(name) or meta_pulse.sprite_urls(name)[0])
        tiles.append(f'<div class="mm-sprite" style="--glow: {glow}" tabindex="0">'
                     f'<img src="{sprite}" alt=""><small>{escape(name)}</small>{set_card(name, p)}</div>')
    return f'<div class="mm-sprites">{"".join(tiles)}</div>'


def team_strip(t):
    """One row of small sprites for a sidebar team card, glowing in each member's type colour."""
    sets = parsed_team(t['raw_text'], t['format'])
    icons = []
    for name in t['pokemon_names'][:6]:
        glow = TYPE_MAP.get((sets.get(name, {}).get('Type') or ['Normal'])[0], {'color': '#00d4ff'})['color']
        icons.append(f'<span class="mm-mini" style="--glow: {glow}" title="{escape(name)}">'
                     f'<img src="{escape(get_sprite(name) or meta_pulse.sprite_urls(name)[0])}" alt="{escape(name)}"></span>')
    return f'<div class="mm-strip">{"".join(icons)}</div>'


def sidebar_rule():
    """A slim divider between sidebar sections (Markdown's --- leaves tall empty gaps)."""
    st.html('<div style="height:1px;margin:2px 0;background:linear-gradient(90deg, rgba(0,212,255,0.35), '
            'rgba(255,255,255,0.06) 60%, transparent)"></div>')


SIDEBAR_RECENT = 3   # recent teams shown in the sidebar (the store keeps more)


def _clear_history(keep=None):
    """Clears History: every recent team but the open one. Saved teams only leave the list (they stay under Saved
    teams); unsaved ones are deleted with their chats, as each card's x does."""
    for t in storage.recent_teams(limit=1000):
        if t['id'] != keep:
            storage.forget_team(t['id'])


def recent_teams_sidebar(exclude=None):
    """History: the last few analysed teams, each a link to its /team page, with a button to clear them all.
    True when it showed anything, so callers only draw a divider between sections that exist."""
    if not storage.enabled():
        return False
    recents = [t for t in storage.recent_teams(limit=SIDEBAR_RECENT + 1) if t['id'] != exclude][:SIDEBAR_RECENT]
    if not recents:
        return False
    with st.container(horizontal=True, vertical_alignment="center", key="hist_head"):
        st.markdown("**:material/history: History**")
        # The confirm floats under the icon, so the list never moves
        with st.popover("", icon=":material/delete_sweep:", type="tertiary", key="hist_clear"):
            st.html('<div class="sb-ask hist-ask"><b>Clear your history?</b><span>Saved teams are kept.</span></div>')
            st.button("Clear history", icon=":material/delete_sweep:", key="hist_yes", width="stretch",
                      on_click=_clear_history, args=(exclude,))
    if config.BROWSER_SAVE:
        st.caption("Saved in this browser only")
    for t in recents:
        with st.container(border=True, key=f"recent_{t['id']}"):
            st.html(team_strip(t))
            names = t['pokemon_names']
            label = t['name'] or (names[0] + (f" + {len(names) - 1}" if len(names) > 1 else "") if names else "Team")
            with st.container(horizontal=True, vertical_alignment="center", gap="small", key=f"recentrow_{t['id']}"):
                st.page_link(TEAM_PAGE, label=f"{label} · {config.FORMATS.get(t['format'], {}).get('label', '')}",
                             icon=":material/history:", query_params={"t": t['id']}, width="stretch")
                # Saved teams only leave this list; unsaved ones are deleted with their chat
                if st.button("", icon=":material/close:", key=f"forget_{t['id']}", type="tertiary",
                             help="Remove from recent" + (" (stays in Saved teams)" if t['name'] else "")):
                    storage.forget_team(t['id'])
                    st.rerun()
    return True


def _delete_saved(name):
    """The Delete confirm's button: takes the team off Saved teams."""
    if storage.delete_team(name):
        get_cached_teams.clear()


def render_home_sidebar():
    """Recent teams, saved teams (each opens as a /team link) and paste help."""
    with st.sidebar:
        shown = recent_teams_sidebar()
        saved_teams_data = get_cached_teams() if storage.enabled() else []
        if saved_teams_data:
            if shown:
                sidebar_rule()
            shown = True
            team_names = [t['name'] for t in saved_teams_data]
            selected_name = st.selectbox("Saved teams", ["Select..."] + team_names)
            selected_team = next((t for t in saved_teams_data if t['name'] == selected_name), None)
            if selected_team:
                st.html(team_tiles(selected_team))
                with st.container(horizontal=True, vertical_alignment="center", key="saved_actions"):
                    # A link, not a button: opening a saved team is a navigation the browser can go Back from
                    st.page_link(TEAM_PAGE, label="Open", icon=":material/folder_open:",
                                 query_params={"t": selected_team['id']}, width="stretch")
                    # Deleting asks first, in the same small floating confirm as Clear history
                    with st.popover("Delete", icon=":material/delete:", key="saved_delete", width="stretch"):
                        st.html(f'<div class="sb-ask del-ask"><b>Delete {escape(selected_name)}?</b>'
                                '<span>It leaves Saved teams.</span></div>')
                        st.button("Delete team", icon=":material/delete:", key="saved_delete_yes", width="stretch",
                                  on_click=_delete_saved, args=(selected_name,))
        if shown:
            sidebar_rule()
        tour.start_button()


def render_team_sidebar():
    """Back to Home, recent teams and the save box for the team on screen."""
    with st.sidebar:
        st.page_link(HOME_PAGE, label="Analyze another team", icon=":material/edit_note:", width="stretch")
        # Each section draws its own divider only when it renders, so empty ones never leave a double line
        if storage.enabled() and [t for t in storage.recent_teams(limit=2) if t['id'] != st.session_state.get("team_id")]:
            sidebar_rule()
            recent_teams_sidebar(exclude=st.session_state.get("team_id"))

        if storage.enabled():
            sidebar_rule()
            with st.expander("💾 Save Team", expanded=True):
                saved = storage.get_team(st.session_state.team_id) or {}
                team_name = st.text_input("Team Name:", value=saved.get("name") or "", placeholder="e.g. My Rain Team v1")
                if st.button("💾 Save Team", width="stretch"):
                    if team_name.strip():
                        storage.save_team(team_name.strip(), st.session_state.pokemon_data, st.session_state.format_id)
                        get_cached_teams.clear()
                        st.success(f"Saved '{team_name.strip()}'!")
                    else:
                        st.error("Please enter a name for the team.")
        sidebar_rule()
        tour.start_button()


@st.cache_resource
def get_master_strategy_data():
    return strategy_data.ensure_strategy_data()

# No st.logo: it forces a sidebar onto every page, and only Home has sidebar content
LOGO_FILE = Path(__file__).parent / "static" / "logo.png"
ANIMATED_LOGO = Path(__file__).parent / "static" / "logo_animated.webp"


def render_logo():
    # Served from src/metamatch/static (server.enableStaticServing) and shown as a plain Markdown image:
    # st.image and HTML elements wait for lazily loaded frontend code, which made the logo pop in late
    # The animated logo (static/logo_animated.webp, flame and sparks on a 1.8 s loop); the CSS swaps in the still
    # logo.png for visitors who turned animations off
    if ANIMATED_LOGO.exists() and st.get_option("server.enableStaticServing"):
        st.markdown("![MetaMatch logo](app/static/logo_animated.webp)")
    elif LOGO_FILE.exists() and st.get_option("server.enableStaticServing"):
        st.markdown("![MetaMatch logo](app/static/logo.png)")
    elif LOGO_FILE.exists():
        # Run without .streamlit/config.toml (e.g. from another folder): no static serving, so use st.image
        with st.container(horizontal_alignment="center", key="brand_logo"):
            st.image(str(LOGO_FILE), width=210)
    else:
        st.title("MetaMatch", anchor=False)


def _format_changed():
    """Only a user's click writes the URL: any query param write adds a browser history entry,
    and writing during a render would wipe the Forward history."""
    picked = st.session_state.get("format_picker")
    if picked and picked in config.FORMATS:
        st.session_state.format_id = picked
        st.query_params["format"] = picked
        if storage.enabled():
            storage.set_pref("format", picked)


# What each format means, for players new to Showdown's ladders (the question mark next to the picker)
FORMAT_HELP = (
    "**OU (OverUsed):** Pokémon Showdown's main Gen 9 ladder (the latest generation), with the most popular "
    "Pokémon. Tera allowed.\n\n"
    "**UU (UnderUsed):** Gen 9 Pokémon that aren't used enough for OU. A good fit if your favorites aren't top "
    "tier.\n\n"
    "**NatDex (National Dex):** Gen 9 plus Pokémon from every past game and Mega Evolution. No Tera.\n\n"
    "**Champions OU / UU:** Showdown's ladders for Pokémon Champions rules: level 50, Megas, stat points instead of "
    "EVs, no Tera. You bring 3 of your 6.\n\n"
    "**Champions Ranked:** the actual game's ranked singles, from its own Battle Data: the sets, items and stat "
    "spreads real players run, refreshed weekly. The game ranks Pokémon without usage shares, so you'll see ranks, "
    "and no two of your Pokémon can hold the same item. Battle data provided by Pokémon Champions Battle Data "
    "(championsbattledata.com).\n\n"
    "Not sure? Start with OU."
)


def format_picker():
    """The one format picker, shared by Home, Quick Match and Move Search through session state."""
    with st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="center", key="format_row"):
        st.markdown("**Format**")
        st.segmented_control(
            "Format",
            list(config.FORMATS.keys()),
            default=st.session_state.format_id,
            format_func=lambda f: config.FORMATS[f]["label"],
            key="format_picker",
            label_visibility="collapsed",
            width="content",
            on_change=_format_changed,
        )
        st.markdown("", help=FORMAT_HELP, width="content")


def _icon(paths):
    """A small cyan line icon as a data URI image (st.html strips inline SVG)."""
    import base64
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#00d4ff" stroke-width="2" '
           f'stroke-linecap="round" stroke-linejoin="round">{paths}</svg>')
    return f'<img alt="" src="data:image/svg+xml;base64,{base64.b64encode(svg.encode()).decode()}">'
HERO_HEAD = """
<style>
.th-row { display:flex; align-items:center; justify-content:space-between; gap:12px 16px; flex-wrap:wrap; margin:0; }
.th-t { font-size:1.35rem; font-weight:700; color:#e8ecf3; letter-spacing:-0.2px; line-height:1.3; }
.th-pills { display:flex; align-items:center; gap:8px; flex-wrap:wrap; }
.th-lbl { font-size:0.72rem; font-weight:700; letter-spacing:1.6px; text-transform:uppercase; color:#7f8aa0; }
.th-pill { display:inline-flex; align-items:center; gap:6px; padding:4px 11px 4px 9px; border-radius:999px;
  font-size:0.8rem; font-weight:600; color:#bdefff; background:rgba(0,212,255,0.08);
  border:1px solid rgba(0,212,255,0.32); box-shadow:inset 0 1px 0 rgba(255,255,255,0.04); white-space:nowrap; }
.th-pill img { width:14px; height:14px; flex-shrink:0; }
a.th-pill { text-decoration:none; transition:background .15s ease, border-color .15s ease; }
a.th-pill:hover { background:rgba(0,212,255,0.16); border-color:rgba(0,212,255,0.6); color:#e6fbff; }
@media (max-width: 520px) { .th-lbl { display:none; } }
</style>
<div class="th-row" style="justify-content:flex-end">
<div class="th-pills"><span class="th-lbl">Accepts</span>
<a class="th-pill" href="https://play.pokemonshowdown.com/teambuilder" target="_blank" rel="noopener" title="Open Showdown's teambuilder to export a team">""" + _icon('<rect x="8" y="2" width="8" height="4" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14'
                                   'a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><path d="M8 12h8M8 16h5"/>') + \
    """Showdown export</a>
<a class="th-pill" href="https://pokepast.es/" target="_blank" rel="noopener" title="Open PokéPaste to share a team as a link">""" + _icon('<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/>'
                                   '<path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>') + \
    """PokéPaste link</a>
<span class="th-pill" title="Type a few Pokémon separated by commas, like Gholdengo, Great Tusk, and the rest of the team is filled in">""" + _icon(
    '<path d="M4 7h16M4 12h10M4 17h7"/>') + """Names</span></div></div>
"""


def _tour_go(page):
    """Opens the page a tour step is on. Team steps run on the team already open, else on the sample team."""
    if page == "home":
        st.switch_page(HOME_PAGE)
    if page != "team":
        st.switch_page(TOOL_PAGES[page])
    if st.session_state.get("analysis") and st.session_state.get("team_id"):
        st.switch_page(TEAM_PAGE, query_params={"t": st.session_state.team_id})
    open_team(SAMPLE_TEAM, "gen9ou")


def home_page():
    tour.redirect("home", _tour_go)
    render_home_sidebar()
    tour.offer()
    render_logo()
    # Start screen: the team input is the hero, this month's MetaFlash sits under it; recent teams live in the sidebar
    format_picker()
    with st.container(border=True, key="team_hero"):
        with st.form("team_form", border=False):
            pokemon_data = st.text_area(
                "Team",
                value=st.session_state.default_input,
                placeholder="Paste a Showdown export or a pokepast.es link, or type a few Pokémon separated by commas, "
                            "or a style like rain team with Pelipper"
                            "\n\nGholdengo, Great Tusk, Kingambit",
                height=96,
                label_visibility="collapsed",
            )
            with st.container(horizontal=True, vertical_alignment="center"):
                analyze_clicked = st.form_submit_button("Analyze team", type="primary", icon=":material/insights:")
                sample_clicked = st.form_submit_button("Try a sample team", icon=":material/science:")
                # No team to paste: Quick Match builds one from a Pokemon the player picks
                build_clicked = st.form_submit_button("Build with Quick Match", icon=":material/group_add:")
                # What the box takes, on the right of the same row (the placeholder already says to paste)
                st.space("stretch")
                st.html(HERO_HEAD, width="content")

        if build_clicked:
            st.switch_page(TOOL_PAGES["quick-match"])
        if sample_clicked:
            open_sample_team()
        elif analyze_clicked:
            from metamatch.engine.team_fill import looks_like_request
            if not pokemon_data.strip():
                st.warning("Paste a team first, or try the sample team.")
            elif looks_like_request(pokemon_data):
                build_from_names(pokemon_data, st.session_state.format_id)
            else:
                open_team(pokemon_data, st.session_state.format_id)

    # Since your last visit: saved teams against new ladder data, only when an edition landed since it was marked seen
    from metamatch.tabs import tab_since_visit
    calc_guard("Your teams' update", tab_since_visit.render, TEAM_PAGE)
    # MetaFlash: this month's featured story, top 10 and movers on the ladder
    calc_guard("MetaFlash", tab_meta_pulse.render, st.session_state.format_id, TYPE_MAP, TEAM_PAGE)
    tour.render()


def team_empty_state(message):
    page_header("Your team", "Team Dashboard")
    st.info(message)
    st.page_link(HOME_PAGE, label="Paste a team on Home", icon=":material/home:")


SAMPLE_TEAMS_FILE = config.JSON_DIR / "sample_teams.json"


@st.cache_data(show_spinner=False)
def sample_teams():
    """[{title, author, source, format, team}]: real ladder teams saved from pokepast.es, so the sample button never
    needs the network. The guided tour keeps the fixed SAMPLE_TEAM, so its steps always match."""
    import json
    try:
        return json.loads(SAMPLE_TEAMS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def open_sample_team(fmt_id=None):
    """'Try a sample team': a random saved sample for the format the pills have picked, never the one opened last,
    credited on the team page. A format with no saved samples opens one of its highest rated ladder teams instead."""
    import random
    fmt_id = fmt_id or st.session_state.get("format_id") or config.DEFAULT_FORMAT
    samples = [s for s in sample_teams() if (s.get("format") or "gen9ou") == fmt_id]
    if not samples:
        pick = _ladder_sample(fmt_id)
        if pick:
            st.session_state.sample_credit = pick
            open_team(pick["team"], fmt_id)
        else:
            open_team(SAMPLE_TEAM, "gen9ou")
        return
    last = st.session_state.get("last_sample")
    pool = [s for s in samples if s["source"] != last] or samples
    pick = random.choice(pool)
    st.session_state.last_sample = pick["source"]
    st.session_state.sample_credit = pick
    open_team(pick["team"], fmt_id)


def _ladder_sample(fmt_id):
    """One of the format's 30 highest rated ladder teams (public Showdown replays), each member on its most common
    set: {title, team, source, ladder}, or None without any."""
    import random
    from metamatch.engine import builder, team_fill
    from metamatch.engine import team_neighbors as tn
    known = team_fill._known(fmt_id)
    teams = sorted(tn.corpus(fmt_id).values(), key=lambda t: -t["rating"])[:30]
    random.shuffle(teams)
    for t in teams:
        names = [team_fill._as_listed(n, fmt_id, known) for n in t["records"][0]["team"]]
        sets = builder.team_sets([(n, None) for n in names], fmt_id) if all(names) and len(names) == 6 else []
        if sets and all(sets):
            rating = f", rated {t['rating']:,}" if t["rating"] else ""
            return {"title": f"a {config.format_info(fmt_id)['label']} ladder team{rating}", "ladder": True,
                    "source": f"https://replay.pokemonshowdown.com/{t['records'][0]['id']}",
                    "team": builder.team_paste(sets, fmt_id)}
    return None


def _sample_toast():
    """Says which sample opened and who built it, once."""
    pick = st.session_state.pop("sample_credit", None)
    if pick and pick.get("ladder"):
        st.toast(f"Sample: {pick['title']}, from a Showdown replay, each member on its usual set",
                 icon=":material/science:")
    elif pick:
        by = (f", built by {pick['author']}" if pick.get("author") and not pick["author"].lower().startswith("guest")
              else "")
        st.toast(f"Sample team \"{pick['title']}\"{by} (pokepast.es)", icon=":material/science:")


def team_page():
    """The dashboard for the team in session, or the one named by ?t=<id> (refresh, bookmark, second tab)."""
    _sample_toast()
    shared = st.query_params.get("s")
    if shared:
        # A share link carries the team itself: open it as this visitor's own team, at its own /team?t= link. On the
        # live site, wait the moment it takes for this browser's saved teams to arrive, so it joins their recent list
        if config.BROWSER_SAVE and not storage.enabled():
            from metamatch import browser_store
            browser_store.mount()
            st.caption("Loading the shared team...")
            st.stop()
        from metamatch import share
        got = share.decode(shared)
        if not got:
            team_empty_state("This share link is broken or cut off. Ask for the link again, or paste the team on Home.")
            return
        open_team(*got)
        return
    linked = st.query_params.get("t")
    if linked and st.session_state.get("team_id") != linked and config.BROWSER_SAVE and not storage.enabled():
        # A team link in a new visit: wait the moment it takes for this browser's saved teams to arrive
        from metamatch import browser_store
        browser_store.mount()
        st.caption("Loading your teams...")
        st.stop()
    if linked and st.session_state.get("team_id") != linked:
        stored = storage.get_team(linked) if storage.enabled() else None
        if not stored:
            team_empty_state("That team isn't saved on this machine. Paste it on Home to analyse it again.")
            return
        if not load_team(stored['raw_text'], stored['format']):
            return
    tour.redirect("team", _tour_go, has_team=bool(st.session_state.get("analysis")))
    if not st.session_state.get("analysis") or not st.session_state.get("pokemon_names"):
        team_empty_state("No team yet. Paste a Showdown export on Home to build the dashboard.")
        return

    render_team_sidebar()

    coverage = st.session_state.analysis['coverage']
    weakness = st.session_state.analysis['weakness']
    team_data = st.session_state.analysis['team']
    # The team banner: archetype and jobs, one card per Pokemon with its set, and the team's numbers this month
    saved = (storage.get_team(st.session_state.get("team_id")) or {}) if storage.enabled() else {}
    calc_guard("Your team card", tab_banner.render, team_data, coverage, weakness, TYPE_MAP, team_name=saved.get("name"))
    team_edit.follow_history(st.session_state.get("team_id"))
    st.markdown("---")

    section_header("Go deeper", "Detailed Analysis")
    # Only the open tab runs: the Threat Board, Team Completer and Speed Tiers each run the damage calc,
    # and hidden tabs would otherwise compute on every load
    # A tour step can ask for a tab; it has to be set before the tabs are drawn
    asked = tour.pending_tab(st.session_state)
    if asked:
        st.session_state["dashboard_tab"] = asked
    (tab8, tab_overview, tab3, tab4, tab_rec, tab_matrix, tab7, tab_chat) = st.tabs(
        list(DASHBOARD_TABS), on_change="rerun", key="dashboard_tab")
    tabs = [
        (tab8, lambda: tab_coach_guide.render(TYPE_MAP)),
        (tab_overview, lambda: tab_overview_mod.render(coverage, weakness, team_data, TYPE_MAP)),
        (tab3, tab_audit.render),
        (tab4, lambda: tab_threats.render(team_data)),
        (tab_rec, lambda: tab_recommender_mod.render(team_data, st.session_state.pokemon_names)),
        (tab_matrix, lambda: tab_matrix_mod.render(team_data, TYPE_MAP)),
        (tab7, lambda: tab_speed_tiers.render(team_data, TYPE_MAP)),
        # Without a local model (the web deploy) the tab searches the strategy analyses instead
        (tab_chat, tab_chat_mod.render if config.CHAT_ENABLED else lambda: tab_strategy_search.render(TYPE_MAP)),
    ]
    for (tab, draw), name in zip(tabs, DASHBOARD_TABS):
        if tab.open:
            with tab:
                calc_guard(name, draw)
    tour.render()


def quick_match_page():
    tour.redirect("quick-match", _tour_go)
    page_header("Team building", "Quick Match",
                "No team yet? Pick a style or a core, add the partners that fit, then analyze or export it.",
                st.session_state.get("format_id"))
    how_it_works("quick-match")
    format_picker()
    calc_guard("Quick Match", tab_quick_match.render, get_master_strategy_data, open_team, TYPE_MAP)
    tour.render()


# Oak's Lab: Move Search and Spread Lab on one page, picked from a switcher under the header
LAB_TOOLS = {
    "move-search": (":material/search:", "Move Search",
                    "Pick moves and find every Pokémon that runs them, or can learn them, in this format."),
    "spread-lab": (":material/tune:", "Spread Lab",
                   "The smallest spread that hits every benchmark you need, checked by the damage calculator."),
}
LAB_CSS = """<style>
.st-key-lab_row { margin: 2px 0 4px; }
.st-key-lab_row [role="radiogroup"] { gap: 4px; padding: 4px; border-radius: 999px;
  border: 1px solid rgba(0,212,255,0.2); background: linear-gradient(135deg, rgba(0,212,255,0.07), rgba(255,255,255,0.02));
  box-shadow: 0 6px 18px rgba(0,0,0,0.3); }
.st-key-lab_row [role="radiogroup"] button { min-height: 40px; padding: 6px 22px; border: none !important;
  border-radius: 999px !important; background: transparent; box-shadow: none;
  transition: background 0.15s ease, box-shadow 0.15s ease; }
.st-key-lab_row [role="radiogroup"] button p { font-size: 1rem; font-weight: 700; color: #aab3c5; letter-spacing: 0.1px; }
.st-key-lab_row [role="radiogroup"] button [data-testid="stIconMaterial"] { font-size: 1.15rem; color: #7f8aa0; }
.st-key-lab_row [role="radiogroup"] button:hover { background: rgba(0,212,255,0.08); }
.st-key-lab_row [role="radiogroup"] button:hover p { color: #e8ecf3; }
.st-key-lab_row [role="radiogroup"] button[aria-checked="true"] {
  background: linear-gradient(135deg, rgba(0,212,255,0.22), rgba(0,255,204,0.09));
  box-shadow: inset 0 0 0 1px rgba(0,212,255,0.6), 0 0 24px rgba(0,212,255,0.2); }
.st-key-lab_row [role="radiogroup"] button[aria-checked="true"] p { color: #fff; }
.st-key-lab_row [role="radiogroup"] button[aria-checked="true"] [data-testid="stIconMaterial"] { color: #00d4ff; }
@media (max-width: 640px) { .st-key-lab_row [role="radiogroup"] button { padding: 6px 14px; min-height: 38px; }
  .st-key-lab_row [role="radiogroup"] button p { font-size: .98rem; } }
</style>"""


def _lab_tool_changed():
    """Clicking the lit tool again would clear the switcher: keep the last one instead."""
    if not st.session_state.get("lab_tool"):
        st.session_state.lab_tool = st.session_state.get("lab_last", "move-search")
    st.session_state.lab_last = st.session_state.lab_tool


def oaks_lab_page():
    tour.redirect("oaks-lab", _tour_go)
    # A tour step, or an old /move-search or /spread-lab link, says which tool to open
    cur = tour.current(st.session_state)
    asked = st.session_state.pop("lab_open", None) or (cur[1].tool if cur and cur[1].page == "oaks-lab" else None)
    if asked in LAB_TOOLS:
        st.session_state.lab_tool = st.session_state.lab_last = asked
    st.session_state.setdefault("lab_tool", "move-search")
    tool = st.session_state.lab_tool or "move-search"
    page_header("Research and tuning", "Oak's Lab", "Look up who runs a move, then tune a spread until it hits every "
                "benchmark.", st.session_state.get("format_id"))
    st.html(LAB_CSS)
    with st.container(horizontal=True, horizontal_alignment="center", key="lab_row"):
        st.segmented_control("Tool", list(LAB_TOOLS), key="lab_tool", label_visibility="collapsed", width="content",
                             format_func=lambda k: f"{LAB_TOOLS[k][0]} {LAB_TOOLS[k][1]}", on_change=_lab_tool_changed)
    how_it_works(tool)
    format_picker()
    if tool == "spread-lab":
        calc_guard("Spread Lab", tab_spread_lab.render, (st.session_state.get("analysis") or {}).get("team"))
    else:
        tab_move_search.render(get_master_strategy_data, TYPE_MAP, lambda: st.switch_page(TOOL_PAGES["quick-match"]))
    tour.render()


def _open_lab(tool):
    st.session_state.lab_open = tool
    st.switch_page(TOOL_PAGES["oaks-lab"])


def move_search_link():
    """The old /move-search address: Oak's Lab on Move Search."""
    _open_lab("move-search")


def spread_lab_link():
    """The old /spread-lab address: Oak's Lab on Spread Lab."""
    _open_lab("spread-lab")


def matchup_preview_page():
    tour.redirect("matchup-preview", _tour_go)
    page_header("Before the battle", "Matchup Preview",
                "Your team against the one you're about to face, every matchup worked out by the damage calculator.",
                st.session_state.get("format_id"))
    how_it_works("matchup-preview")
    team = (st.session_state.get("analysis") or {}).get("team")
    if not team:
        format_picker()
    calc_guard("Matchup Preview", tab_preview.render, team, sample_team=SAMPLE_TEAM)
    tour.render()


def replay_page():
    tour.redirect("replay-auditor", _tour_go)
    page_header("After the battle", "Replay Auditor", "Paste a Showdown replay for a turn by turn review of your battle.")
    how_it_works("replay-auditor")
    calc_guard("Replay Auditor", tab_replay.render, open_preview=lambda: st.switch_page(TOOL_PAGES["matchup-preview"]))
    tour.render()


# Team is always routable (so /team?t=<id> links work in a fresh session) but only shows in the bar once a team is open
HOME_PAGE = st.Page(home_page, title="Home", icon=":material/home:", default=True)
TEAM_PAGE = st.Page(team_page, title="Team", icon=":material/insights:", url_path="team",
                    visibility="visible" if st.session_state.get("analysis") else "hidden")
# Keyed by url path, which is also how the guided tour names a step's page
TOOL_PAGES = {
    "quick-match": st.Page(quick_match_page, title="Quick Match", icon=":material/group_add:", url_path="quick-match"),
    "oaks-lab": st.Page(oaks_lab_page, title="Oak's Lab", icon=":material/biotech:", url_path="oaks-lab"),
    "matchup-preview": st.Page(matchup_preview_page, title="Matchup Preview", icon=":material/swords:",
                               url_path="matchup-preview"),
    "replay-auditor": st.Page(replay_page, title="Replay Auditor", icon=":material/smart_display:", url_path="replay-auditor"),
}
# Old addresses of the two tools now in Oak's Lab, kept so bookmarks and shared links still land on the right tool
OLD_LAB_PAGES = [st.Page(move_search_link, title="Move Search", url_path="move-search", visibility="hidden"),
                 st.Page(spread_lab_link, title="Spread Lab", url_path="spread-lab", visibility="hidden")]
nav = st.navigation([HOME_PAGE, TEAM_PAGE, *TOOL_PAGES.values(), *OLD_LAB_PAGES], position="top")
# Streamlit drops a widget's value on any run that doesn't draw it, so the Quick Match team, its sets and the Move
# Search picks would vanish on a trip to another page. Writing each value back to itself keeps it across pages.
for _key in [k for k in st.session_state if str(k).startswith(("quick_match_select_", "qm_set_", "move_search_select_"))]:
    st.session_state[_key] = st.session_state[_key]
# A swap, a new spread or a replay's team queued by a tab opens as its own team link before any page draws
from metamatch import team_edit  # noqa: E402
_pending = team_edit.take_pending()
_save_as = team_edit.take_save_as()
_replaces = team_edit.take_replaces()
if _pending:
    # An edit to a saved team moves its name to the edited paste, so the saved copy follows the edit
    if _save_as and storage.enabled():
        storage.save_team(_save_as, *_pending)
        get_cached_teams.clear()
    # Recent teams list each team once: the version an edit replaces leaves the list (Back still opens it)
    if _replaces and storage.enabled():
        storage.hide_from_recent(_replaces)
    open_team(*_pending)
_go = team_edit.take_page()
if _go in TOOL_PAGES:
    st.switch_page(TOOL_PAGES[_go])
team_edit.show_toast()
nav.run()
# Shared deployment: after the page has drawn, read this browser's saved teams (first run of a visit) or write
# back whatever changed
if config.BROWSER_SAVE:
    from metamatch import browser_store
    browser_store.mount()
