import streamlit as st
import pandas as pd
import sqlite3
import hashlib
import json

st.set_page_config(page_title="TACTIX XI · UT Tactical HUD", page_icon="⚡", layout="wide")

# --- SMARAGDGRÜN / HOLOGRAMM HUD DESIGN ---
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
    .hud-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 12px 20px;
        background: rgba(5, 16, 12, 0.95);
        border-bottom: 1px solid rgba(0, 255, 136, 0.4);
        border-radius: 8px;
        margin-bottom: 20px;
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
    .stButton>button:hover {
        background: #00FF88;
        box-shadow: 0 0 15px rgba(0, 255, 136, 0.6);
    }
    div[data-testid="stMetricValue"] {
        color: #00FF88 !important;
    }
</style>
""", unsafe_allow_html=True)

# --- DATENBANK ---
def init_db():
    conn = sqlite3.connect("tactix_xi.db")
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users (
                    username TEXT PRIMARY KEY,
                    password TEXT,
                    tactics TEXT,
                    squad TEXT
                )''')
    conn.commit()
    conn.close()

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
    conn = sqlite3.connect("tactix_xi.db")
    c = conn.cursor()
    try:
        c.execute("INSERT INTO users VALUES (?, ?, ?, ?)", (username, hash_pw(password), json.dumps(DEFAULT_TACTICS), json.dumps({})))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()

def login_user(username, password):
    conn = sqlite3.connect("tactix_xi.db")
    c = conn.cursor()
    c.execute("SELECT tactics, squad FROM users WHERE username=? AND password=?", (username, hash_pw(password)))
    row = c.fetchone()
    conn.close()
    return row

def save_user_data(username, tactics, squad):
    conn = sqlite3.connect("tactix_xi.db")
    c = conn.cursor()
    c.execute("UPDATE users SET tactics=?, squad=? WHERE username=?", (json.dumps(tactics), json.dumps(squad), username))
    conn.commit()
    conn.close()

init_db()

# --- SESSION STATE INITIALISIERUNG (GAST-MODUS & LOGIN) ---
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

try:
    df_players = load_players()
except Exception as e:
    st.error(f"Fehler beim Laden der 'spieler.csv': {e}")
    st.stop()

# --- TOP NAVIGATION BAR ---
col_nav1, col_nav2, col_nav3 = st.columns([3, 1.5, 1])
with col_nav1:
    st.markdown("### ⚡ TACTIX XI · UT Tactical HUD")
with col_nav2:
    if st.session_state.user:
        st.markdown(f"<p style='text-align:right; color:#00FF88; padding-top:10px;'>● Agent: <b>{st.session_state.user}</b></p>", unsafe_allow_html=True)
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

# --- LOGIN / REGISTRIERUNG PANEL (AUFKLAPPBAR) ---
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
                st.session_state.tactics = json.loads(res[0])
                st.session_state.squad = json.loads(res[1])
                st.session_state.show_login = False
                st.rerun()
            else:
                st.error("Login fehlgeschlagen.")
    with l_col2:
        st.subheader("Neues Profil registrieren")
        u_reg = st.text_input("Neuer Username", key="u_reg")
        p_reg = st.text_input("Neues Passwort", type="password", key="p_reg")
        if st.button("Account erstellen"):
            if u_reg and p_reg and register_user(u_reg, p_reg):
                st.success("Account erstellt! Du kannst dich jetzt links einloggen.")
            else:
                st.error("Name vergeben oder Felder leer.")
    st.markdown("</div>", unsafe_allow_html=True)

# --- HAUPT-TABS WIE IM GOOGLE AI STUDIO ---
tab_taktik, tab_kader, tab_analyse, tab_db = st.tabs([
    "FC IQ Taktik",
    "Team-Kader",
    "KI-Analyse & Upgrades",
    "Spieler-Datenbank"
])

# ==========================================
# TAB 1: FC IQ TAKTIK & 3D HOLOGRAMM FELD
# ==========================================
with tab_taktik:
    t = st.session_state.tactics
    st.markdown("<div class='hud-box'>", unsafe_allow_html=True)
    head_c1, head_c2 = st.columns([3, 1])
    with head_c1:
        status_txt = f"Verbunden als {st.session_state.user}" if st.session_state.user else "Gast-Modus — zum dauerhaften Speichern in der Datenbank ist eine Anmeldung nötig"
        st.markdown(f"**FC IQ Taktik-Labor**  \n<span style='color:#88B3A0; font-size:13px;'>{status_txt}</span>", unsafe_allow_html=True)
    with head_c2:
        if st.button("💾 Profil speichern", use_container_width=True):
            if st.session_state.user:
                save_user_data(st.session_state.user, t, st.session_state.squad)
                st.success("Gespeichert!")
            else:
                st.warning("Bitte oben rechts anmelden zum Speichern.")
    st.markdown("</div>", unsafe_allow_html=True)

    col_left, col_right = st.columns([1.15, 1])

    # LINKE SPALTE: GRUNDEINSTELLUNGEN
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
        t["notes"] = st.text_input("Zusätzliche Taktik-Notiz (optional)", value=t.get("notes", ""), placeholder="z. B. Außenverteidiger bleiben hinten, ZOM sucht freie Räume...")
        st.markdown("</div>", unsafe_allow_html=True)

    # RECHTE SPALTE: 3D-HOLOGRAMM TAKTIKFELD
