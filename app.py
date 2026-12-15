import streamlit as st
import pandas as pd
import sqlite3
import hashlib
import json

# --- SEITEN-KONFIGURATION & TONY STARK HUD DESIGN ---
st.set_page_config(page_title="J.A.R.V.I.S. UT Tactical HUD", page_icon="⚡", layout="wide")

st.markdown("""
<style>
    /* Futuristischer Dark Mode */
    .stApp {
        background-color: #050A14;
        color: #E0F7FA;
        font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
    }
    /* Hologramm-Karten */
    .hud-card {
        background: rgba(10, 25, 47, 0.75);
        border: 1px solid #00F0FF;
        border-radius: 12px;
        padding: 20px;
        box-shadow: 0 0 15px rgba(0, 240, 255, 0.2);
        margin-bottom: 15px;
    }
    .hud-warning {
        background: rgba(45, 25, 5, 0.75);
        border: 1px solid #FFB800;
        border-radius: 12px;
        padding: 15px;
        box-shadow: 0 0 12px rgba(255, 184, 0, 0.25);
        margin-bottom: 10px;
    }
    h1, h2, h3 {
        color: #00F0FF !important;
        text-shadow: 0 0 10px rgba(0, 240, 255, 0.5);
        letter-spacing: 1px;
    }
    .stButton>button {
        background: linear-gradient(90deg, #005b96 0%, #00F0FF 100%);
        color: #050A14 !important;
        font-weight: bold;
        border: none;
        border-radius: 8px;
        box-shadow: 0 0 10px rgba(0, 240, 255, 0.4);
    }
    .stButton>button:hover {
        box-shadow: 0 0 20px rgba(0, 240, 255, 0.8);
    }
</style>
""", unsafe_allow_html=True)

# --- DATENBANK FÜR PRIVATE LOGINS & TAKTIK-PROFILE ---
def init_db():
    conn = sqlite3.connect("jarvis_ut.db")
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users (
                    username TEXT PRIMARY KEY,
                    password TEXT,
                    tactics TEXT,
                    squad TEXT
                )''')
    conn.commit()
    conn.close()

def hash_pw(password):
    return hashlib.sha256(password.encode()).hexdigest()

def register_user(username, password):
    conn = sqlite3.connect("jarvis_ut.db")
    c = conn.cursor()
    default_tactics = {
        "formation": "4-2-1-3",
        "style": "Ballbesitz & Gegenpressing",
        "gk_pref": "Mitspielender Torwart, hohes Tempo",
        "def_pace": 88,
        "def_playstyle": "Intercept",
        "mid_passing": 88,
        "mid_wf": 4,
        "mid_playstyle": "Tiki Taka",
        "att_pace": 91,
        "att_wf": 4,
        "att_playstyle": "Finesse Shot"
    }
    try:
        c.execute("INSERT INTO users VALUES (?, ?, ?, ?)", (username, hash_pw(password), json.dumps(default_tactics), json.dumps({})))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()

def login_user(username, password):
    conn = sqlite3.connect("jarvis_ut.db")
    c = conn.cursor()
    c.execute("SELECT tactics, squad FROM users WHERE username=? AND password=?", (username, hash_pw(password)))
    data = c.fetchone()
    conn.close()
    return data

def save_user_data(username, tactics, squad):
    conn = sqlite3.connect("jarvis_ut.db")
    c = conn.cursor()
    c.execute("UPDATE users SET tactics=?, squad=? WHERE username=?", (json.dumps(tactics), json.dumps(squad), username))
    conn.commit()
    conn.close()

init_db()

# --- SPIELER-DATENBANK LADEN ---
@st.cache_data
def load_players():
    df = pd.read_csv("spieler.csv")
    df['display_name'] = df['player_name'] + " (" + df['overall'].astype(str) + " | " + df['rarity'].fillna('') + " | " + df['positions'].fillna('') + ")"
    return df

try:
    df_players = load_players()
except Exception as e:
    st.error(f"Fehler beim Laden der 'spieler.csv'. Liegt sie im gleichen Ordner? Details: {e}")
    st.stop()

# --- LOGIN-BEREICH ---
if "user" not in st.session_state:
    st.session_state.user = None

if st.session_state.user is None:
    st.markdown("<h1 style='text-align:center;'>⚡ J.A.R.V.I.S. // UT TACTICAL HUD</h1>", unsafe_allow_html=True)
    st.markdown("<p style='text-align:center; color:#80DEEA;'>Privates Taktik- & Kaderanalyse-System</p>", unsafe_allow_html=True)
    
    col1, col2, col3 = st.columns([1, 1.5, 1])
    with col2:
        st.markdown("<div class='hud-card'>", unsafe_allow_html=True)
        mode = st.radio("System-Zugang wählen:", ["Anmelden (Login)", "Neuen Agenten registrieren"], horizontal=True)
        user_input = st.text_input("Agenten-Name (Username)")
        pw_input = st.text_input("Zugangscode (Passwort)", type="password")
        
        if mode == "Anmelden (Login)":
            if st.button("HUD INITIALISIEREN"):
                res = login_user(user_input, pw_input)
                if res:
                    st.session_state.user = user_input
                    st.session_state.tactics = json.loads(res[0])
                    st.session_state.squad = json.loads(res[1])
                    st.rerun()
                else:
                    st.error("Zugriff verweigert: Name oder Passwort falsch.")
        else:
            if st.button("PROFIL ERSTELLEN"):
                if user_input and pw_input:
                    if register_user(user_input, pw_input):
                        st.success("Agent registriert! Du kannst dich jetzt anmelden.")
                    else:
                        st.error("Dieser Name ist bereits vergeben.")
                else:
                    st.warning("Bitte Name und Passwort eingeben.")
        st.markdown("</div>", unsafe_allow_html=True)
    st.stop()

# --- HAUPT-HUD (EINGELOGGT) ---
col_head1, col_head2 = st.columns([4, 1])
with col_head1:
    st.markdown(f"<h1>⚡ J.A.R.V.I.S. TACTICAL HUD // AGENT: {st.session_state.user.upper()}</h1>", unsafe_allow_html=True)
with col_head2:
    if st.button("Logout"):
        st.session_state.user = None
        st.rerun()

tab1, tab2, tab3 = st.tabs(["1. TAKTIK-VORLIEBEN", "2. KADER-AUFSTELLUNG", "3. J.A.R.V.I.S. ANALYSE & UPGRADES"])

# --- TAB 1: TAKTIK-VORLIEBEN ---
with tab1:
    st.markdown("<div class='hud-card'>", unsafe_allow_html=True)
    st.subheader("Reale Taktik-Vorgaben pro Mannschaftsteil definieren")
    t = st.session_state.tactics
    
    c1, c2 = st.columns(2)
    with c1:
        t["formation"] = st.selectbox("Bevorzugte Grundformation", ["4-2-1-3", "4-4-2", "4-2-3-1", "4-3-3 (4)", "4-1-2-1-2 (2)", "3-5-2"], index=0)
    with c2:
        t["style"] = st.text_input("Spielphilosophie (z. B. Ballbesitz, Konter, Gegenpressing)", value=t.get("style", "Ballbesitz"))

    st.markdown("---")
    col_t1, col_t2 = st.columns(2)
    with col_t1:
        st.markdown("### 🛡️ Abwehr (IV & AV)")
        t["def_pace"] = st.slider("Mindest-Tempo (Pace) Abwehr", 70, 99, int(t.get("def_pace", 88)))
        t["def_playstyle"] = st.selectbox("Wunsch-PlayStyle Abwehr", ["Intercept", "Anticipate", "Bruiser", "Jockey", "Quick Step", "Long Ball Pass"], index=0)
        
        st.markdown("### 🧤 Torwart")
        t["gk_pref"] = st.text_input("Vorgabe Torwart", value=t.get("gk_pref", "Mitspielender Torwart, gute Reflexe"))

    with col_t2:
        st.markdown("### ⚙️ Mittelfeld (ZDM / ZM / ZOM)")
        t["mid_passing"] = st.slider("Mindest-Passwert Mittelfeld", 75, 99, int(t.get("mid_passing", 88)))
        t["mid_wf"] = st.slider("Mindest-Sterne Schwacher Fuß (Mittelfeld)", 2, 5, int(t.get("mid_wf", 4)))
        t["mid_playstyle"] = st.selectbox("Wunsch-PlayStyle Mittelfeld", ["Tiki Taka", "Incisive Pass", "Pinged Pass", "Intercept", "Press Proven", "Technical"], index=0)

        st.markdown("### ⚔️ Angriff (Flügel & ST)")
        t["att_pace"] = st.slider("Mindest-Tempo (Pace) Angriff", 80, 99, int(t.get("att_pace", 91)))
        t["att_wf"] = st.slider("Mindest-Sterne Schwacher Fuß (Angriff)", 2, 5, int(t.get("att_wf", 4)))
        t["att_playstyle"] = st.selectbox("Wunsch-PlayStyle Angriff", ["Finesse Shot", "Low Driven", "Quick Step", "Rapid", "Technical", "Power Shot", "Trickster"], index=0)

    if st.button("💾 TAKTIK-PROFIL DAUERHAFT SPEICHERN"):
        st.session_state.tactics = t
        save_user_data(st.session_state.user, t, st.session_state.squad)
        st.success("Taktik-Matrix erfolgreich in deinem privaten Profil gespeichert!")
    st.markdown("</div>", unsafe_allow_html=True)

# --- TAB 2: KADER-AUFSTELLUNG ---
with tab2:
    st.markdown("<div class='hud-card'>", unsafe_allow_html=True)
    st.subheader("Dein aktuelles Ultimate Team einscannen")
    
    positions_map = {
        "TW": "GK", "LV": "LB", "IV 1": "CB", "IV 2": "CB", "RV": "RB",
        "ZM/ZDM 1": "CM|CDM", "ZM/ZDM 2": "CM|CDM", "ZOM/LM": "CAM|LM|LW",
        "LF/LM": "LW|LM", "RF/RM": "RW|RM", "ST": "ST"
    }
    
    player_list = ["-- Bitte Spieler wählen --"] + df_players['display_name'].tolist()
    squad = st.session_state.squad
    
    cols = st.columns(2)
    for idx, (slot_label, pos_filter) in enumerate(positions_map.items()):
        with cols[idx % 2]:
            saved_val = squad.get(slot_label, "-- Bitte Spieler wählen --")
            default_idx = player_list.index(saved_val) if saved_val in player_list else 0
            squad[slot_label] = st.selectbox(f"Position: {slot_label}", player_list, index=default_idx, key=f"sel_{slot_label}")

    if st.button("💾 KADER SPEICHERN"):
        st.session_state.squad = squad
        save_user_data(st.session_state.user, st.session_state.tactics, squad)
        st.success("Startelf im HUD gespeichert!")
    st.markdown("</div>", unsafe_allow_html=True)

# --- TAB 3: ANALYSE & UPGRADES ---
with tab3:
    st.subheader("J.A.R.V.I.S. Taktik-Diagnose & Upgrade-Projektion")
    
    selected_entries = {k: v for k, v in st.session_state.squad.items() if v != "-- Bitte Spieler wählen --"}
    
    if len(selected_entries) < 11:
        st.warning(f"Bitte wähle zuerst alle 11 Spieler im Tab '2. KADER-AUFSTELLUNG' aus (aktuell: {len(selected_entries)}/11).")
    else:
        team_rows = []
        for slot, disp in selected_entries.items():
