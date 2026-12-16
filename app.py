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
.stApp { background-color: #030A07; color: #E2F8EE; }
.hud-box { background: rgba(7, 20, 15, 0.9); border: 1px solid #00FF88; border-radius: 10px; padding: 16px; margin-bottom: 14px; }
.hud-warn { background: rgba(45, 30, 5, 0.9); border: 1px solid #FFB800; border-radius: 8px; padding: 12px; margin-bottom: 10px; }
h1, h2, h3, h4 { color: #00FF88 !important; }
.stButton>button { background: #00E676; color: #030A07 !important; font-weight: bold; border-radius: 6px; }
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
    if supabase.table("users").select("username").eq("username", username).execute().data:
        return False
    supabase.table("users").insert({"username": username, "password": hash_pw(password), "tactics": DEFAULT_TACTICS, "squad": {}}).execute()
    return True

def login_user(username, password):
    res = supabase.table("users").select("tactics, squad").eq("username", username).eq("password", hash_pw(password)).execute()
    return (res.data[0]["tactics"], res.data[0]["squad"]) if res.data else None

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
    df["display_name"] = df["player_name"].astype(str) + " (" + df["overall"].astype(str) + " | " + df["rarity"].fillna("").astype(str) + " | " + df["positions"].fillna("").astype(str) + ")"
    return df

df_players = load_players()

c_nav1, c_nav2, c_nav3 = st.columns([3, 1.5, 1])
with c_nav1:
    st.markdown("### ⚡ TACTIX XI · UT Tactical HUD")
with c_nav2:
    if st.session_state.user:
        st.success(f"Agent: {st.session_state.user} (Cloud aktiv)")
    else:
        st.warning("Gast-Modus")
with c_nav3:
    if st.session_state.user:
        if st.button("Abmelden"):
            st.session_state.user = None
            st.rerun()
    else:
        if st.button("➔ Anmelden"):
            st.session_state.show_login = not st.session_state.show_login

if st.session_state.show_login and st.session_state.user is None:
    l1, l2 = st.columns(2)
    with l1:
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
                st.error("Username oder Passwort falsch.")
    with l2:
        st.subheader("Neues Profil registrieren")
        u_reg = st.text_input("Neuer Username", key="u_reg")
        p_reg = st.text_input("Neues Passwort", type="password", key="p_reg")
        if st.button("Account erstellen"):
            if u_reg and p_reg and register_user(u_reg, p_reg):
                st.success("Account erstellt! Jetzt links einloggen.")
            else:
                st.error("Name vergeben oder leer.")

tab_taktik, tab_kader, tab_analyse, tab_db = st.tabs(["FC IQ Taktik", "Team-Kader", "KI-Analyse & Upgrades", "Spieler-Datenbank"])

with tab_taktik:
    t = st.session_state.tactics
    c1, c2 = st.columns([3, 1])
    with c1:
        st.subheader("FC IQ Taktik-Labor")
    with c2:
        if st.button("💾 Profil speichern", use_container_width=True):
            if st.session_state.user:
                save_user_data(st.session_state.user, t, st.session_state.squad)
                st.success("Dauerhaft gespeichert!")
            else:
                st.warning("Bitte anmelden zum Speichern.")

    col_l, col_r = st.columns([1.15, 1])
    with col_l:
        t["profile_name"] = st.text_input("Taktik-Vorlagenname", value=t.get("profile_name", "FC 27 Meta 4-2-1-3"))
        formations = ["4-2-1-3", "4-4-2", "4-2-3-1", "4-3-3 (4)", "4-1-2-1-2 (2)", "3-5-2"]
        t["formation"] = st.selectbox("Grundformation", formations, index=formations.index(t.get("formation", "4-2-1-3")) if t.get("formation", "4-2-1-3") in formations else 0)
        buildups = ["Ausgeglichen", "Konter", "Kurzpassspiel"]
        t["buildup"] = st.radio("Aufbauspiel", buildups, index=buildups.index(t.get("buildup", "Konter")) if t.get("buildup", "Konter") in buildups else 1, horizontal=True)
        def_styles = ["Tief", "Ausgeglichen", "Hoch", "Aggressiv"]
        t["def_style"] = st.radio("Defensivstil", def_styles, index=def_styles.index(t.get("def_style", "Hoch")) if t.get("def_style", "Hoch") in def_styles else 2, horizontal=True)
        t["def_depth"] = st.slider("Defensiv-Tiefe", 1, 100, int(t.get("def_depth", 70)))
        t["notes"] = st.text_input("Taktik-Notiz", value=t.get("notes", ""))

    with col_r:
        st.markdown(f"**Hologramm Taktikfeld `{t['formation']}` · `{t['buildup']}`**")
        r = t["roles"]
        st.info(f"Angriff: {r['LF']['role']} | {r['ST']['role']} | {r['RF']['role']}\n\nMittelfeld: {r['ZOM']['role']} / {r['LZDM']['role']} & {r['RZDM']['role']}\n\nAbwehr: {r['LV']['role']} | {r['LIV']['role']} | {r['RIV']['role']} | {r['RV']['role']}\n\nTorwart: {r['TW']['role']}")

    st.markdown("### FC IQ Spielerrollen pro Mannschaftsteil")
    role_opts = {
        "TW": ["Torwart", "Mitspielender Torwart"],
        "AV": ["Außenverteidiger", "Flügelverteidiger", "Offensiver Flügelverteidiger", "Falscher Verteidiger"],
        "IV": ["Verteidiger", "Ballspielender Verteidiger", "Stopper"],
        "ZDM": ["Absicherer", "Tiefliegender Spielmacher", "Zentraler Mittelfeldspieler"],
        "ZOM": ["Spielmacher", "Schattenstürmer", "Halbflügel"],
        "FL": ["Innenstürmer", "Flügelspieler", "Breiter Spielmacher"],
        "ST": ["Stoßstürmer", "Zielspieler", "Falsche 9", "Knipser"]
    }
    focus_opts = ["Ausgeglichen", "Verteidigen", "Aufbau", "Roaming", "Angriff"]
    fam_opts = ["Basis", "Role+", "Role++"]

    def role_row(pos_key, opts):
        a, b, c, d = st.columns([0.8, 2.2, 1.8, 1.4])
        a.markdown(f"**{pos_key}**")
        cr = t["roles"][pos_key]["role"]
        t["roles"][pos_key]["role"] = b.selectbox("R", opts, index=opts.index(cr) if cr in opts else 0, key=f"r_{pos_key}", label_visibility="collapsed")
        cf = t["roles"][pos_key]["focus"]
        t["roles"][pos_key]["focus"] = c.selectbox("F", focus_opts, index=focus_opts.index(cf) if cf in focus_opts else 0, key=f"f_{pos_key}", label_visibility="collapsed")
        cfa = t["roles"][pos_key]["fam"]
        t["roles"][pos_key]["fam"] = d.selectbox("S", fam_opts, index=fam_opts.index(cfa) if cfa in fam_opts else 1, key=f"fa_{pos_key}", label_visibility="collapsed")

    g1, g2 = st.columns(2)
    with g1:
        st.markdown("#### Torwart & Mittelfeld")
        role_row("TW", role_opts["TW"])
        role_row("LZDM", role_opts["ZDM"])
        role_row("RZDM", role_opts["ZDM"])
        role_row("ZOM", role_opts["ZOM"])
    with g2:
        st.markdown("#### Abwehr & Angriff")
        role_row("LV", role_opts["AV"])
        role_row("LIV", role_opts["IV"])
        role_row("RIV", role_opts["IV"])
        role_row("RV", role_opts["AV"])
        role_row("LF", role_opts["FL"])
        role_row("ST", role_opts["ST"])
        role_row("RF", role_opts["FL"])

with tab_kader:
    st.subheader("📸 Squad-Screenshot Scanner")
    st.write("Lade einen Screenshot deiner Startelf hoch – die Namen werden automatisch erkannt und der Startelf zugewiesen.")
    uploaded_img = st.file_uploader("Team-Screenshot hochladen (PNG, JPG, WEBP)", type=["png", "jpg", "jpeg", "webp"])

    if uploaded_img is not None:
        ci1, ci2 = st.columns([1.2, 1])
        img = Image.open(uploaded_img).convert("RGB")
        ci1.image(img, caption="Hochgeladener Kader", use_container_width=True)
        with ci2:
