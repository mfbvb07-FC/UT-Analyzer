import streamlit as st
import pandas as pd
import hashlib
import json
import difflib
import numpy as np
from PIL import Image
from rapidocr_onnxruntime import RapidOCR
from supabase import create_client, Client

st.set_page_config(page_title="TACTIX XI · UT Tactical HUD", page_icon="⚡", layout="wide")

@st.cache_resource
def init_supabase() -> Client:
    return create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"])

@st.cache_resource
def init_ocr():
    return RapidOCR()

supabase = init_supabase()

st.markdown("""
<style>
    .stApp {
        background-color: #030A07;
        background-image: linear-gradient(rgba(0, 255, 136, 0.03) 1px, transparent 1px),
                          linear-gradient(90deg, rgba(0, 255, 136, 0.03) 1px, transparent 1px);
        background-size: 30px 30px;
        color: #E2F8EE;
        font-family: 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
    }
    .hud-box {
        background: rgba(7, 20, 15, 0.85);
        border: 1px solid rgba(0, 255, 136, 0.35);
        border-radius: 10px;
        padding: 18px;
        box-shadow: 0 0 20px rgba(0, 255, 136, 0.08);
        margin-bottom: 16px;
    }
    .hud-warn {
        background: rgba(40, 28, 5, 0.8);
        border: 1px solid #FFB800;
        border-radius: 8px;
        padding: 12px;
        margin-bottom: 10px;
    }
    h1, h2, h3, h4 {
        color: #00FF88 !important;
        letter-spacing: 0.5px;
    }
    .stButton>button {
        background: #00E676;
        color: #030A07 !important;
        font-weight: 700;
        border: none;
        border-radius: 6px;
        padding: 0.4rem 1rem;
    }
</style>
""", unsafe_allow_html=True)

def hash_pw(pw):
    return hashlib.sha256(pw.encode()).hexdigest()

DEFAULT_TACTICS = {
    "profile_name": "FC 27 Meta 4-2-1-3",
    "formation": "4-2-1-3",
    "buildup": "Konter",
    "def_style": "Hoch",
    "def_depth": 70,
    "notes": "",
    "roles": {
        "TW": {"role": "Mitspielender Torwart", "focus": "Ausgeglichen", "fam": "Role+"},
        "LV": {"role": "Außenverteidiger", "focus": "Verteidigen", "fam": "Role+"},
        "LIV": {"role": "Verteidiger", "focus": "Verteidigen", "fam": "Role+"},
        "RIV": {"role": "Ballspielender Verteidiger", "focus": "Verteidigen", "fam": "Role+"},
        "RV": {"role": "Außenverteidiger", "focus": "Verteidigen", "fam": "Role+"},
        "LZDM": {"role": "Absicherer", "focus": "Verteidigen", "fam": "Role++"},
        "RZDM": {"role": "Tiefliegender Spielmacher", "focus": "Aufbau", "fam": "Role++"},
        "ZOM": {"role": "Spielmacher", "focus": "Roaming", "fam": "Role++"},
        "LF": {"role": "Innenstürmer", "focus": "Angriff", "fam": "Role+"},
        "ST": {"role": "Stoßstürmer", "focus": "Angriff", "fam": "Role++"},
        "RF": {"role": "Innenstürmer", "focus": "Angriff", "fam": "Role+"}
    }
}

def register_user(username, password):
    existing = supabase.table("users").select("username").eq("username", username).execute()
    if existing.data:
        return False
    supabase.table("users").insert({"username": username, "password": hash_pw(password), "tactics": DEFAULT_TACTICS, "squad": {}}).execute()
    return True

def login_user(username, password):
    res = supabase.table("users").select("tactics, squad").eq("username", username).eq("password", hash_pw(password)).execute()
    if res.data:
        return res.data[0]["tactics"], res.data[0]["squad"]
    return None

def save_user_data(username, tactics, squad):
    supabase.table("users").update({"tactics": tactics, "squad": squad}).eq("username", username).execute()

if "user" not in st.session_state:
    st.session_state.user = None
if "tactics" not in st.session_state:
    st.session_state.tactics = json.loads(json.dumps(DEFAULT_TACTICS))
if "squad" not in st.session_state:
    st.session_state.squad = {}
if "show_login" not in st.session_state:
    st.session_state.show_login = False

@st.cache_data
def load_players():
    df = pd.read_csv("spieler.csv")
    df['display_name'] = df['player_name'].astype(str) + " (" + df['overall'].astype(str) + " | " + df['rarity'].fillna('').astype(str) + " | " + df['positions'].fillna('').astype(str) + ")"
    return df

df_players = load_players()

col_nav1, col_nav2, col_nav3 = st.columns([3, 1.5, 1])
with col_nav1:
    st.markdown("### ⚡ TACTIX XI · UT Tactical HUD")
with col_nav2:
    if st.session_state.user:
        st.markdown(f"<p style='text-align:right; color:#00FF88; padding-top:10px;'>● Agent: <b>{st.session_state.user}</b> (Cloud aktiv)</p>", unsafe_allow_html=True)
    else:
        st.markdown("<p style='text-align:right; color:#FFB800; padding-top:10px;'>● Gast-Modus</p>", unsafe_allow_html=True)
with col_nav3:
    if st.session_state.user:
        if st.button("Abmelden"):
            st.session_state.user = None
            st.rerun()
    else:
        if st.button("➔ Anmelden"):
            st.session_state.show_login = not st.session_state.show_login

if st.session_state.show_login and st.session_state.user is None:
    st.markdown("<div class='hud-box'>", unsafe_allow_html=True)
    l_col1, l_col2 = st.columns(2)
    with l_col1:
        st.subheader("Agenten-Login")
        u_log = st.text_input("Username", key="u_log")
        p_log = st.text_input("Passwort", type="password", key="p_log")
        if st.button("Jetzt einloggen"):
            res = login_user(u_log, p_log)
            if res:
                st.session_state.user = u_log
                st.session_state.tactics = res[0]
                st.session_state.squad = res[1]
                st.session_state.show_login = False
                st.rerun()
            else:
                st.error("Login fehlgeschlagen: Username oder Passwort falsch.")
    with l_col2:
        st.subheader("Neues Profil registrieren")
        u_reg = st.text_input("Neuer Username", key="u_reg")
        p_reg = st.text_input("Neues Passwort", type="password", key="p_reg")
        if st.button("Account erstellen"):
            if u_reg and p_reg and register_user(u_reg, p_reg):
                st.success("Account dauerhaft erstellt! Du kannst dich jetzt links einloggen.")
            else:
                st.error("Name bereits vergeben oder Felder leer.")
    st.markdown("</div>", unsafe_allow_html=True)

tab_taktik, tab_kader, tab_analyse, tab_db = st.tabs([
    "FC IQ Taktik",
    "Team-Kader",
    "KI-Analyse & Upgrades",
    "Spieler-Datenbank"
])

with tab_taktik:
    t = st.session_state.tactics
    st.markdown("<div class='hud-box'>", unsafe_allow_html=True)
    head_c1, head_c2 = st.columns([3, 1])
    with head_c1:
        status_txt = f"Verbunden als {st.session_state.user} (Dauerhafte Cloud-Speicherung aktiv)" if st.session_state.user else "Gast-Modus — zum dauerhaften Speichern bitte oben rechts anmelden"
        st.markdown(f"**FC IQ Taktik-Labor**  \n<span style='color:#88B3A0; font-size:13px;'>{status_txt}</span>", unsafe_allow_html=True)
    with head_c2:
        if st.button("💾 Profil speichern", use_container_width=True):
            if st.session_state.user:
                save_user_data(st.session_state.user, t, st.session_state.squad)
                st.success("Dauerhaft gespeichert!")
            else:
                st.warning("Bitte oben rechts anmelden zum Speichern.")
    st.markdown("</div>", unsafe_allow_html=True)

    col_left, col_right = st.columns([1.15, 1])
    with col_left:
        st.markdown("<div class='hud-box'>", unsafe_allow_html=True)
        t["profile_name"] = st.text_input("Taktik-Vorlagenname", value=t.get("profile_name", "FC 27 Meta 4-2-1-3"))
        formations = ["4-2-1-3", "4-4-2", "4-4-2 (2)", "4-4-1-1 (2)", "4-2-3-1", "4-3-3 (4)", "4-1-2-1-2 (2)", "3-5-2"]
        curr_f = t.get("formation", "4-2-1-3")
        t["formation"] = st.selectbox("Grundformation (FC Ultimate Team)", formations, index=formations.index(curr_f) if curr_f in formations else 0)
        buildups = ["Ausgeglichen", "Konter", "Kurzpassspiel"]
        curr_b = t.get("buildup", "Konter")
        t["buildup"] = st.radio("Aufbauspiel (Build-Up Style)", buildups, index=buildups.index(curr_b) if curr_b in buildups else 1, horizontal=True)
        def_styles = ["Tief", "Ausgeglichen", "Hoch", "Aggressiv"]
        curr_d = t.get("def_style", "Hoch")
        t["def_style"] = st.radio("Defensivstil", def_styles, index=def_styles.index(curr_d) if curr_d in def_styles else 2, horizontal=True)
        t["def_depth"] = st.slider("Exakte Defensiv-Tiefe", 1, 100, int(t.get("def_depth", 70)))
        t["notes"] = st.text_input("Zusätzliche Taktik-Notiz (optional)", value=t.get("notes", ""), placeholder="z. B. Außenverteidiger bleiben hinten...")
        st.markdown("</div>", unsafe_allow_html=True)

    with col_right:
        st.markdown("<div class='hud-box'>", unsafe_allow_html=True)
        st.markdown(f"**3D-Hologramm Taktikfeld `{t['formation']}` · `{t['buildup']}`**")
        r = t["roles"]
        st.info(f"Angriff: {r['LF']['role']} | {r['ST']['role']} | {r['RF']['role']}\n\nMittelfeld: {r['ZOM']['role']} / {r['LZDM']['role']} & {r['RZDM']['role']}\n\nAbwehr: {r['LV']['role']} | {r['LIV']['role']} | {r['RIV']['role']} | {r['RV']['role']}\n\nTorwart: {r['TW']['role']}")
        st.markdown("</div>", unsafe_allow_html=True)

    st.markdown("### FC IQ Spielerrollen & Mindest-Vertrautheit pro Mannschaftsteil")
    role_options = {
        "TW": ["Torwart", "Mitspielender Torwart"],
        "AV": ["Außenverteidiger", "Flügelverteidiger", "Offensiver Flügelverteidiger", "Falscher Verteidiger"],
        "IV": ["Verteidiger", "Ballspielender Verteidiger", "Stopper"],
        "ZDM": ["Absicherer", "Tiefliegender Spielmacher", "Zentraler Mittelfeldspieler"],
        "ZOM": ["Spielmacher", "Schattenstürmer", "Halbflügel"],
        "FL": ["Innenstürmer", "Flügelspieler", "Breiter Spielmacher"],
        "ST": ["Stoßstürmer", "Zielspieler", "Falsche 9", "Knipser"]
    }
