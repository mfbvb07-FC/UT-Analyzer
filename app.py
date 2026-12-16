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



@st.cache_data(ttl=60)
def load_players():
    df_csv = pd.read_csv("spieler.csv")
    try:
        res = supabase.table("custom_players").select("*").execute()
        df = pd.concat([pd.DataFrame(res.data), df_csv], ignore_index=True) if res.data else df_csv
    except Exception:
        df = df_csv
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
        st.markdown(f"**3D-Hologramm Taktiktafel `{t['formation']}` (Karten per Maus verschiebbar!)**")
        import streamlit.components.v1 as components
        r = t["roles"]
        sq = st.session_state.squad
        coords = {
            "LF": (18, 16), "ST": (50, 10), "RF": (82, 16),
            "ZOM": (50, 32),
            "LZDM": (34, 50), "RZDM": (66, 50),
            "LV": (14, 68), "LIV": (38, 72), "RIV": (62, 72), "RV": (86, 68),
            "TW": (50, 88)
        }
        cards_html = ""
        for pos_k, (cx, cy) in coords.items():
            p_disp = sq.get(pos_k, "")
            if p_disp and p_disp != "-- Bitte Spieler wählen --":
                p_short = p_disp.split("(")[0].strip().split(" ")[-1]
                p_meta = p_disp.split("(")[1].replace(")", "").split("|")[:2]
                badge = " · ".join([x.strip() for x in p_meta])
            else:
                p_short = pos_k
                badge = r[pos_k]["role"]
            cards_html += f"""
            <div class="node" style="left:{cx}%; top:{cy}%;">
                <div class="pos">{pos_k}</div>
                <div class="name">{p_short}</div>
                <div class="meta">{badge}</div>
            </div>"""

        board_html = f"""
        <style>
            body {{ margin:0; background:transparent; font-family: 'Segoe UI', sans-serif; overflow:hidden; }}
            .stage {{ perspective: 750px; width: 100%; height: 430px; display:flex; justify-content:center; align-items:center; }}
            .pitch {{
                position: relative; width: 94%; height: 390px;
                transform: rotateX(18deg);
                background: radial-gradient(circle at center, rgba(0,255,136,0.16) 0%, rgba(4,16,11,0.96) 88%);
                border: 2px solid #00FF88; border-radius: 14px;
                box-shadow: 0 20px 40px rgba(0,255,136,0.2), inset 0 0 30px rgba(0,255,136,0.15);
            }}
            .midline {{ position:absolute; top:50%; left:0; right:0; border-top:1px dashed rgba(0,255,136,0.35); }}
            .circle {{ position:absolute; top:50%; left:50%; width:70px; height:70px; margin:-35px 0 0 -35px; border:1px dashed rgba(0,255,136,0.35); border-radius:50%; }}
            .node {{
                position: absolute; transform: translate(-50%, -50%);
                background: rgba(5, 28, 19, 0.92); border: 1px solid #00FF88;
                border-radius: 8px; padding: 4px 7px; text-align: center;
                color: #E2F8EE; cursor: grab; user-select: none; min-width: 74px;
                box-shadow: 0 0 12px rgba(0,255,136,0.35); z-index: 10;
            }}
            .node:active {{ cursor: grabbing; border-color: #FFB800; box-shadow: 0 0 18px rgba(255,184,0,0.7); z-index: 99; }}
            .pos {{ font-size: 9px; color: #FFB800; font-weight: bold; }}
            .name {{ font-size: 11px; font-weight: 700; color: #FFFFFF; white-space: nowrap; }}
            .meta {{ font-size: 9px; color: #00FF88; white-space: nowrap; }}
        </style>
        <div class="stage">
            <div class="pitch" id="pitch">
                <div class="midline"></div><div class="circle"></div>
                {cards_html}
            </div>
        </div>
        <script>
            const pitch = document.getElementById('pitch');
            let active = null;
            document.querySelectorAll('.node').forEach(el => {{
                el.addEventListener('pointerdown', e => {{ active = el; el.setPointerCapture(e.pointerId); }});
                el.addEventListener('pointermove', e => {{
                    if (!active) return;
                    const rect = pitch.getBoundingClientRect();
                    let x = ((e.clientX - rect.left) / rect.width) * 100;
                    let y = ((e.clientY - rect.top) / rect.height) * 100;
                    x = Math.max(8, Math.min(92, x));
                    y = Math.max(8, Math.min(92, y));
                    active.style.left = x + '%';
                    active.style.top = y + '%';
                }});
                el.addEventListener('pointerup', () => {{ active = null; }});
            }});
        </script>
        """
        components.html(board_html, height=440)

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
    st.subheader("📸 Doppel-Scanner: Startelf & Spielerrollen")
    if "scanned_roles" not in st.session_state:
        st.session_state.scanned_roles = []

    pos_hints = {
        "TW": ["GK"], "LV": ["LB", "LWB"], "LIV": ["CB"], "RIV": ["CB"], "RV": ["RB", "RWB"],
        "LZDM": ["CDM", "CM"], "RZDM": ["CDM", "CM"], "ZOM": ["CAM", "CM", "CF"],
        "LF": ["LW", "LM"], "ST": ["ST", "CF"], "RF": ["RW", "RM"]
    }

    sc_col1, sc_col2 = st.columns(2)
    with sc_col1:
        st.markdown("#### 1. Team-Screenshot (Spieler erkennen)")
        up_team = st.file_uploader("Screenshot deiner Startelf", type=["png", "jpg", "jpeg", "webp"], key="up_team")
        if up_team is not None:
            img_t = Image.open(up_team).convert("RGB")
            st.image(img_t, use_container_width=True)
            if st.button("🔍 Team-Screenshot scannen"):
                with st.spinner("Scanne Spieler..."):
                    ocr = init_ocr()
                    res_t, _ = ocr(np.array(img_t))
                                   all_tokens = [str(item[1]).strip() for item in (res_t or [])]
                    detected_ratings = [int(x) for x in all_tokens if x.isdigit() and 75 <= int(x) <= 99]
                    words = [x for x in all_tokens if len(x) >= 3 and not x.isdigit()]
                    db_low = [n.lower() for n in df_players["player_name"].astype(str).tolist()]
                    found = []
                    ignore = {"chemie", "chemistry", "squad", "kader", "bank", "reserven", "st", "lf", "rf", "zom", "zdm", "zm", "lv", "rv", "iv", "tw", "gk", "cb", "lb", "rb", "cm", "cam", "lw", "rw"}
                    for w in words:
                        wl = w.lower()
                        if wl in ignore:
                            continue
                        m = df_players[df_players["player_name"].str.lower().str.contains(wl, regex=False, na=False)]
                        if not m.empty:
                            # Prüfe, ob eine im Screenshot erkannte Karten-OVR exakt zu einer Spezialkarte passt
                            exact_ovr = m[m["overall"].isin(detected_ratings)]
                            best_df = exact_ovr if not exact_ovr.empty else m
                            disp = best_df.sort_values(by="overall", ascending=False).iloc[0]["display_name"]
                            if disp not in found:
                                found.append(disp)


                        else:
                            cl = difflib.get_close_matches(wl, db_low, n=1, cutoff=0.78)
                            if cl:
                                disp = df_players.iloc[db_low.index(cl[0])]["display_name"]
                                if disp not in found:
                                    found.append(disp)
                    if found:
                        unassigned = list(found)
                        new_sq = dict(st.session_state.squad)
                        for s in pos_hints.keys():
                            for pd_name in list(unassigned):
                                p_pos = str(df_players[df_players["display_name"] == pd_name].iloc[0]["positions"])
                                if any(h in p_pos for h in pos_hints[s]):
                                    new_sq[s] = pd_name
                                    unassigned.remove(pd_name)
                                    break
                        st.session_state.squad = new_sq
                        st.rerun()

    with sc_col2:
        st.markdown("#### 2. Rollen-Screenshot (FC IQ Rollen & ++)")
        up_roles = st.file_uploader("Screenshot der Spielerrollen", type=["png", "jpg", "jpeg", "webp"], key="up_roles")
        if up_roles is not None:
            img_r = Image.open(up_roles).convert("RGB")
            st.image(img_r, use_container_width=True)
            if st.button("🔍 Rollen-Screenshot scannen"):
                with st.spinner("Lese Rollen aus..."):
                    ocr = init_ocr()
                    res_r, _ = ocr(np.array(img_r))
                    st.session_state.scanned_roles = [str(item[1]).strip() for item in (res_r or []) if len(str(item[1]).strip()) >= 3]
                    st.success("Rollen ausgelesen!")
        if st.session_state.scanned_roles:
            st.info("Erkannte Rollen: " + " · ".join(st.session_state.scanned_roles[:16]))

    st.markdown("---")
    st.subheader("Startelf prüfen & anpassen (Positions-Filter aktiv)")
    squad = st.session_state.squad
    sc = st.columns(2)
    for i, (s, allowed) in enumerate(pos_hints.items()):
        with sc[i % 2]:
            wu = st.session_state.tactics["roles"][s]
            mask = df_players["positions"].astype(str).apply(lambda p: any(tag in [x.strip() for x in p.split(",")] for tag in allowed))
            plist = ["-- Bitte Spieler wählen --"] + df_players[mask]["display_name"].tolist()
            sv = squad.get(s, "-- Bitte Spieler wählen --")
            squad[s] = st.selectbox(f"{s} ({wu['role']} · {wu['fam']})", plist, index=plist.index(sv) if sv in plist else 0, key=f"sq_{s}")

    if st.button("💾 Startelf speichern"):
        st.session_state.squad = squad
        if st.session_state.user:
            save_user_data(st.session_state.user, st.session_state.tactics, squad)
            st.success("Kader dauerhaft gespeichert!")
        else:
            st.info("Für diese Sitzung übernommen.")


with tab_analyse:
    sel = {k: v for k, v in st.session_state.squad.items() if v != "-- Bitte Spieler wählen --"}
    if len(sel) < 11:
        st.warning(f"Bitte zuerst alle 11 Spieler im Tab 'Team-Kader' auswählen oder scannen ({len(sel)}/11).")
    else:
        t = st.session_state.tactics
        team_data = [(s, df_players[df_players["display_name"] == d].iloc[0]) for s, d in sel.items() if not df_players[df_players["display_name"] == d].empty]
        score = 100
        strengths, weaknesses = [], []

        for s, r in team_data:
            req = t["roles"][s]
            rs = str(r["fc_iq_roles"])
            if req["fam"] == "Role++" and "++" not in rs:
                score -= 5
                weaknesses.append((s, f"{r['player_name']} hat keine Role++ für {req['role']}.", r))
            elif req["fam"] == "Role+" and "+" not in rs:
                score -= 4
                weaknesses.append((s, f"{r['player_name']} fehlt Role+ auf {s}.", r))
            else:
                strengths.append(f"{r['player_name']} ({s}) erfüllt {req['fam']}.")

            if t["def_style"] in ["Hoch", "Aggressiv"] and s in ["LV", "LIV", "RIV", "RV"] and r["face_pace"] < 84:
                score -= 5
                weaknesses.append((s, f"{r['player_name']} ({int(r['face_pace'])} Tempo) ist zu langsam für hohe Abwehrlinie.", r))
            if t["buildup"] == "Konter" and s in ["LF", "ST", "RF"] and r["face_pace"] < 89:
                score -= 5
                weaknesses.append((s, f"{r['player_name']} ({int(r['face_pace'])} Tempo) ist zu langsam für Konterspiel.", r))

        score = max(20, min(100, score))
        st.success(f"TAKTIK-SYNCHRONISATION: {score} %")

        ca1, ca2 = st.columns(2)
        with ca1:
            st.markdown("#### ✅ System-Stärken")
            for st_txt in strengths[:6]:
                st.info(f"⚡ {st_txt}")
        with ca2:
            st.markdown("#### ⚠️ Taktische Schwachstellen")
            for s, msg, _ in weaknesses[:6]:
                st.warning(f"[{s}] {msg}")

        st.markdown("### 🚀 Empfohlene FC 27 Upgrades")
        seen = set()
        for s, msg, cp in weaknesses:
            if s in seen:
                continue
            seen.add(s)
            pt = str(cp["positions"]).split(",")[0].strip()
            rf = "++" if t["roles"][s]["fam"] == "Role++" else "+"
            cands = df_players[
                (df_players["positions"].str.contains(pt, na=False)) &
                (df_players["fc_iq_roles"].str.contains(rf, regex=False, na=False)) &
                ((df_players["league"] == cp["league"]) | (df_players["nation"] == cp["nation"]) | (df_players["league"] == "Icons")) &
                (df_players["player_name"] != cp["player_name"]) &
                (df_players["overall"] >= cp["overall"])
            ].sort_values(by="overall", ascending=False).head(3)

            st.markdown(f"**Upgrade für {s} (ersetzt {cp['player_name']}):**")
            for _, up in cands.iterrows():
                st.write(f"🔹 **{up['player_name']}** ({up['overall']} OVR | {up['rarity']}) – Tempo: {int(up['face_pace'])}, Pass: {int(up['face_passing'])}, WF: {int(up['weak_foot'])}★")
with tab_db:
    st.subheader("➕ Fehlende Spezialkarte hinzufügen (z. B. Thunderstruck Manuel Neuer)")
    with st.form("add_promo"):
        c1, c2, c3 = st.columns(3)
        pn = c1.text_input("Spielername (z. B. Manuel Neuer)")
        po = c2.number_input("Overall (OVR)", 50, 99, 91)
        pr = c3.text_input("Kartentyp", value="Thunderstruck")
        c4, c5, c6 = st.columns(3)
        pp = c4.text_input("Position(en) (z. B. GK oder ST, LW)", value="GK")
        pl = c5.text_input("Liga", value="Bundesliga")
        pna = c6.text_input("Nation", value="Germany")
        c7, c8, c9, c10 = st.columns(4)
        pac = c7.number_input("Tempo / Diving", 40, 99, 88)
        sho = c8.number_input("Schuss / Handling", 40, 99, 89)
        pas = c9.number_input("Pass / Kicking", 40, 99, 92)
        wf = c10.number_input("Schwacher Fuß (1-5)", 1, 5, 4)
        ps = st.text_input("PlayStyles+ (z. B. Footwork+, Far Throw+)")
        rol = st.text_input("FC IQ Rollen++", value="GK Sweeper Keeper++")
        if st.form_submit_button("💾 Spezialkarte dauerhaft speichern"):
            if pn:
                supabase.table("custom_players").upsert({
                    "player_name": pn, "overall": int(po), "rarity": pr, "positions": pp.upper(),
                    "league": pl, "nation": pna, "face_pace": int(pac), "face_shooting": int(sho),
                    "face_passing": int(pas), "weak_foot": int(wf), "playstyles_plus": ps, "fc_iq_roles": rol
                }).execute()
                st.cache_data.clear()
                st.success(f"{pn} ({pr}) gespeichert! Jetzt im Team-Kader auswählbar.")
                st.rerun()

    st.markdown("---")
    st.subheader("FC 27 Spieler-Datenbank durchsuchen")
    sq = st.text_input("Suche nach Spieler, Liga, Nation oder PlayStyle+")
    cols_show = ["player_name", "overall", "rarity", "positions", "league", "nation", "face_pace", "face_shooting", "face_passing", "weak_foot", "playstyles_plus", "fc_iq_roles"]
    if sq:
        mask = df_players.apply(lambda row: sq.lower() in str(row.values).lower(), axis=1)
        st.dataframe(df_players[mask][cols_show].head(50), use_container_width=True)
    else:
        st.dataframe(df_players[cols_show].head(30), use_container_width=True)


