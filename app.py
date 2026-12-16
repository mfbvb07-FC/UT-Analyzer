import streamlit as st
import streamlit.components.v1 as components
import pandas as pd
import hashlib
import json
import difflib
import requests
import numpy as np
from PIL import Image
import matplotlib.pyplot as plt
import matplotlib.patches as patches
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
    supabase.table("users").insert({"username": username, "password": hash_pw(password), "tactics": DEFAULT_TACTICS, "squad": {}, "club_players": []}).execute()
    return True

def login_user(username, password):
    res = supabase.table("users").select("tactics, squad, club_players").eq("username", username).eq("password", hash_pw(password)).execute()
    if res.data:
        d = res.data[0]
        return d["tactics"], d["squad"], d.get("club_players") or []
    return None

def save_user_data(username, tactics, squad, club_players):
    supabase.table("users").update({"tactics": tactics, "squad": squad, "club_players": club_players}).eq("username", username).execute()

for key, val in [("user", None), ("tactics", json.loads(json.dumps(DEFAULT_TACTICS))), ("squad", {}), ("club_players", []), ("scanned_roles", []), ("show_login", False)]:
    if key not in st.session_state:
        st.session_state[key] = val

@st.cache_data(ttl=300)
def load_players():
    df_csv = pd.read_csv("spieler.csv")
    try:
        res = supabase.table("custom_players").select("*").execute()
        df = pd.concat([pd.DataFrame(res.data), df_csv], ignore_index=True) if res.data else df_csv
    except Exception:
        df = df_csv
    df["display_name"] = df["player_name"].astype(str) + " (" + df["overall"].astype(str) + " | " + df["rarity"].fillna("").astype(str) + " | " + df["positions"].fillna("").astype(str) + ")"
    return df

@st.cache_data(ttl=3600)
def search_futdb_api(name_query):
    api_key = st.secrets.get("FUTDB_API_KEY", "")
    if not api_key or len(name_query) < 3:
        return []
    try:
        headers = {"X-AUTH-TOKEN": api_key, "Accept": "application/json"}
        r = requests.get("https://futdb.app", params={"name": name_query}, headers=headers, timeout=5)
        if r.status_code == 200:
            return r.json().get("items", [])
    except Exception:
        pass
    return []

POS_HINTS = {
    "TW": ["GK"], "LV": ["LB", "LWB"], "LIV": ["CB"], "RIV": ["CB"], "RV": ["RB", "RWB"],
    "LZDM": ["CDM", "CM"], "RZDM": ["CDM", "CM"], "ZOM": ["CAM", "CM", "CF"],
    "LF": ["LW", "LM"], "ST": ["ST", "CF"], "RF": ["RW", "RM"]
}
def match_player_from_ocr(boxes, df_db):
    ratings_boxes = [(cx, cy, int(txt)) for cx, cy, txt in boxes if txt.isdigit() and 75 <= int(txt) <= 99]
    db_low = [n.lower() for n in df_db["player_name"].astype(str).tolist()]
    ignore = {"chemie", "chemistry", "squad", "kader", "bank", "reserven", "wert", "aufstellung", "ausw", "res", "st", "lf", "rf", "zom", "zdm", "zm", "lv", "rv", "iv", "tw", "gk", "cb", "lb", "rb", "cm", "cam", "lw", "rw"}
    detected = []

    for cx, cy, txt in boxes:
        wl = txt.lower().replace(".", "").strip()
        if len(wl) < 3 or wl.isdigit() or wl in ignore:
            continue
        m = df_db[df_db["player_name"].str.lower().str.contains(wl, regex=False, na=False)]
        if m.empty:
            cl = difflib.get_close_matches(wl, db_low, n=1, cutoff=0.78)
            if cl:
                m = df_db.iloc[[db_low.index(cl[0])]]

        nearest_ovr = None
        best_dist = 999999
        for rx, ry, rovr in ratings_boxes:
            if ry <= cy + 22:
                dist = ((rx - cx) ** 2 + (ry - cy) ** 2) ** 0.5
                if dist < best_dist:
                    best_dist = dist
                    nearest_ovr = rovr

        if not m.empty and nearest_ovr and m[m["overall"] == nearest_ovr].empty:
            api_items = search_futdb_api(wl)
            for item in api_items:
                if item.get("rating") == nearest_ovr:
                    p_name = item.get("name", txt)
                    new_card = {
                        "player_name": p_name, "overall": int(nearest_ovr),
                        "rarity": f"Promo #{item.get('rarity', 'Special')}",
                        "positions": str(item.get("position", "CM")).upper(),
                        "league": "FUT-DB Live", "nation": "Unknown",
                        "face_pace": int(item.get("pace", 85)), "face_shooting": int(item.get("shooting", 85)),
                        "face_passing": int(item.get("passing", 85)), "weak_foot": int(item.get("weakFoot", 4)),
                        "playstyles_plus": "FUT-DB Sync", "fc_iq_roles": "Role+"
                    }
                    try:
                        supabase.table("custom_players").upsert(new_card).execute()
                        st.cache_data.clear()
                    except Exception:
                        pass
                    disp = f"{p_name} ({nearest_ovr} | {new_card['rarity']} | {new_card['positions']})"
                    if not any(d[2] == disp for d in detected):
                        detected.append((cx, cy, disp))
                    break

        if not m.empty:
            exact_m = m[m["overall"] == nearest_ovr] if nearest_ovr else pd.DataFrame()
            best_df = exact_m if not exact_m.empty else m
            disp = best_df.sort_values(by="overall", ascending=False).iloc[0]["display_name"]
            if not any(d[2] == disp for d in detected):
                detected.append((cx, cy, disp))
    return detected
def get_board_nodes(tactics_dict, squad_dict):
    r = tactics_dict["roles"]
    depth = int(tactics_dict.get("def_depth", 70))
    buildup = tactics_dict.get("buildup", "Konter")
    base = {
        "LF": (18, 22), "ST": (50, 15), "RF": (82, 22), "ZOM": (50, 36),
        "LZDM": (35, 52), "RZDM": (65, 52), "LV": (14, 70), "LIV": (38, 74),
        "RIV": (62, 74), "RV": (86, 70), "TW": (50, 90)
    }
    nodes = []
    for pos, (bx, by) in base.items():
        rn, foc = r[pos]["role"], r[pos]["focus"]
        dy = by if pos == "TW" else max(18, min(84, by + 6 - (depth - 50) * 0.14))
        ox, oy = bx, by - (5 if buildup == "Konter" else 0)
        if pos in ["LV", "RV"] and ("Offensiver" in rn or foc == "Angriff"):
            oy -= 25
            ox = 10 if pos == "LV" else 90
        elif pos in ["LV", "RV"] and "Flügel" in rn:
            oy -= 15
        elif pos in ["LZDM", "RZDM"] and ("Spielmacher" in rn or foc == "Aufbau"):
            oy -= 10
        elif pos in ["ZOM"] and ("Schatten" in rn or foc == "Angriff"):
            oy -= 14
        elif pos in ["LF", "RF"] and "Innenstürmer" in rn:
            ox = 32 if pos == "LF" else 68
            oy -= 8
        elif pos == "ST" and "Falsche 9" in rn:
            oy += 10
        elif pos == "ST":
            oy -= 7
        ox, oy = max(8, min(92, ox)), max(8, min(92, oy))

        p_disp = squad_dict.get(pos, "")
        if p_disp and p_disp != "-- Bitte Spieler wählen --":
            pname = p_disp.split("(")[0].strip()
            parts = p_disp.split("(")[1].replace(")", "").split("|")
            badge = f"{parts[0].strip()} · {parts[1].strip()}" if len(parts) >= 2 else parts[0].strip()
        else:
            pname, badge = pos, rn
        nodes.append({"pos": pos, "name": pname, "badge": badge, "role": f"{rn} ({foc})", "ox": round(ox, 1), "oy": round(oy, 1), "dx": round(bx, 1), "dy": round(dy, 1)})
    return nodes

def draw_magnet_board(tactics_dict, squad_dict, phase):
    nodes = get_board_nodes(tactics_dict, squad_dict)
    fig, ax = plt.subplots(figsize=(5.2, 7.6), dpi=150)
    fig.patch.set_facecolor("#030A07")
    ax.set_xlim(-6, 106)
    ax.set_ylim(-6, 106)
    ax.axis("off")

    board_frame = patches.FancyBboxPatch((-4, -4), 108, 108, boxstyle="round,pad=0.5,rounding_size=3", facecolor="#1A1D20", edgecolor="#000000", linewidth=3)
    ax.add_patch(board_frame)
    for cx, cy in [(-4, -4), (96, -4), (-4, 96), (96, 96)]:
        ax.add_patch(patches.Rectangle((cx, cy), 8, 8, facecolor="#E6C229", edgecolor="none", zorder=2))

    ax.add_patch(patches.Rectangle((0, 0), 100, 100, facecolor="#DCDFE3", edgecolor="#222222", linewidth=2, zorder=3))
    lc = "#2A2E33"
    ax.plot([0, 100], [50, 50], color=lc, lw=1.2, zorder=4)
    ax.add_patch(patches.Circle((50, 50), 12, fill=False, edgecolor=lc, lw=1.2, zorder=4))
    ax.scatter([50, 50, 50], [50, 12, 88], color=lc, s=12, zorder=4)

    ax.add_patch(patches.Rectangle((22, 83), 56, 17, fill=False, edgecolor=lc, lw=1.2, zorder=4))
    ax.add_patch(patches.Rectangle((36, 94), 28, 6, fill=False, edgecolor=lc, lw=1.2, zorder=4))
    ax.add_patch(patches.Rectangle((44, 100), 12, 2.2, facecolor="#888888", edgecolor=lc, lw=1.2, zorder=4))
    ax.add_patch(patches.Arc((50, 83), 18, 10, angle=0, theta1=180, theta2=360, edgecolor=lc, lw=1.2, zorder=4))

    ax.add_patch(patches.Rectangle((22, 0), 56, 17, fill=False, edgecolor=lc, lw=1.2, zorder=4))
    ax.add_patch(patches.Rectangle((36, 0), 28, 6, fill=False, edgecolor=lc, lw=1.2, zorder=4))
    ax.add_patch(patches.Rectangle((44, -2.2), 12, 2.2, facecolor="#888888", edgecolor=lc, lw=1.2, zorder=4))
    ax.add_patch(patches.Arc((50, 17), 18, 10, angle=0, theta1=0, theta2=180, edgecolor=lc, lw=1.2, zorder=4))

    ax.text(-2.2, 50, f"TACTIX XI  ·  {tactics_dict['formation']}  ·  {tactics_dict['buildup'].upper()}", rotation=90, va="center", ha="center", color="#E6C229", fontsize=7.5, fontweight="bold", zorder=5)

    for n in nodes:
        ox, oy = n["ox"], 100 - n["oy"]
        dx, dy = n["dx"], 100 - n["dy"]
        px, py = (dx, dy) if "Defensiv" in phase else (ox, oy)
        mag_col = "#D97706" if "Defensiv" in phase else "#00875A"

        if abs(ox - dx) + abs(oy - dy) > 3:
            ax.annotate("", xy=(ox, oy), xytext=(dx, dy), arrowprops=dict(arrowstyle="->", color=mag_col, lw=1.6, ls="--"), zorder=5)

        ax.scatter([px], [py], s=230, facecolor=mag_col, edgecolor="#111111", linewidth=1.8, zorder=7)
        ax.text(px, py, n["pos"], color="white", fontsize=6.2, fontweight="bold", ha="center", va="center", zorder=8)
        lbl = f"{n['name']}\n({n['badge']})" if n["name"] != n["pos"] else n["badge"]
        ax.text(px, py - 3.6, lbl, color="#111111", fontsize=6.3, fontweight="bold", ha="center", va="top", bbox=dict(boxstyle="round,pad=0.2", facecolor="white", edgecolor=mag_col, alpha=0.92, lw=1), zorder=9)

    st.pyplot(fig, use_container_width=True)
    plt.close(fig)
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
                st.session_state.user, st.session_state.tactics, st.session_state.squad, st.session_state.club_players = u_log, res[0], res[1], res[2]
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

tab_taktik, tab_analyse, tab_db = st.tabs(["1. FC IQ Taktik-Labor & Kader", "2. KI-Analyse & Vereins-Upgrades", "3. FUT-DB Live-Suche & Karten"])

with tab_taktik:
    t = st.session_state.tactics
    c1, c2 = st.columns([3, 1])
    with c1:
        st.subheader("FC IQ Taktik-Labor & Trainer-Magnetboard")
    with c2:
        if st.button("💾 Alles speichern", use_container_width=True):
            if st.session_state.user:
                save_user_data(st.session_state.user, t, st.session_state.squad, st.session_state.club_players)
                st.success("Taktik, Kader & Verein gespeichert!")
            else:
                st.warning("Bitte oben rechts anmelden.")

    with st.expander("📸 Smart-Scanner: Taktik-/Rollen-Screenshot + Startelf-Screenshot", expanded=True):
        u1, u2, u3 = st.columns(3)

        # 1. TAKTIK- & ROLLEN-SCREENSHOT (Liest Spieler + Positionen + Rollen aus!)
        with u1:
            up_roles = st.file_uploader("1. Taktik-/Rollen-Screenshot (Spieler & Rollen)", type=["png", "jpg", "jpeg", "webp"], key="up_r")
            if up_roles and st.button("🔍 Taktik-Screenshot einlesen"):
                with st.spinner("Lese Spieler, Positionen & FC IQ Rollen aus..."):
                    ocr = init_ocr()
                    res_r, _ = ocr(np.array(Image.open(up_roles).convert("RGB")))
                    boxes = [(sum(p[0] for p in c)/4.0, sum(p[1] for p in c)/4.0, str(tx).strip()) for c, tx, _ in (res_r or [])]
                    lines = [b[2] for b in boxes if len(b[2]) >= 2]
                    st.session_state.scanned_roles = lines

                    # Sortiere Zeilen von oben nach unten (wie die Liste im Taktik-Menü)
                    boxes.sort(key=lambda b: (round(b[1] / 25), b[0]))
                    df_curr = load_players()
                    det_players = match_player_from_ocr(boxes, df_curr)

                    if det_players:
                        # Ordne erkannte Spieler anhand ihrer Position & Reihenfolge der Startelf zu
                        order = ["ST", "LF", "RF", "ZOM", "LZDM", "RZDM", "LV", "LIV", "RIV", "RV", "TW"]
                        new_sq, used = {}, set()
                        for s in order:
                            for cx, cy, disp in det_players:
                                if disp in used:
                                    continue
                                m_row = df_curr[df_curr["display_name"] == disp]
                                p_pos = str(m_row.iloc[0]["positions"]) if not m_row.empty else ""
                                if any(h in p_pos for h in POS_HINTS[s]):
                                    new_sq[s] = disp
                                    used.add(disp)
                                    break
                        for s in order:
                            if s not in new_sq:
                                for cx, cy, disp in det_players:
                                    if disp not in used:
                                        new_sq[s] = disp
                                        used.add(disp)
                                        break
                        for pos_k, val_disp in new_sq.items():
                            st.session_state.squad[pos_k] = val_disp
                            st.session_state[f"sq_{pos_k}"] = val_disp

                    # Rollen-Keywords aus dem Bild übernehmen
                    full_txt = " ".join(lines).lower()
                    role_keywords = {
                        "mitspielend": ("TW", "Mitspielender Torwart"),
                        "außenverteidiger": ("LV", "Außenverteidiger"),
                        "flügelverteidiger": ("LV", "Flügelverteidiger"),
                        "ballspielend": ("RIV", "Ballspielender Verteidiger"),
                        "absicherer": ("LZDM", "Absicherer"),
                        "tiefliegend": ("RZDM", "Tiefliegender Spielmacher"),
                        "spielmacher": ("ZOM", "Spielmacher"),
                        "klassische 10": ("ZOM", "Spielmacher"),
                        "schattenstürmer": ("ZOM", "Schattenstürmer"),
                        "innenstürm": ("LF", "Innenstürmer"),
                        "flügelsturm": ("LF", "Flügelspieler"),
                        "stoßstürmer": ("ST", "Stoßstürmer"),
                        "vorgerückt": ("ST", "Stoßstürmer"),
                        "falsche 9": ("ST", "Falsche 9"),
                        "knipser": ("ST", "Knipser")
                    }
                    for kw, (p_target, r_val) in role_keywords.items():
                        if kw in full_txt:
                            st.session_state.tactics["roles"][p_target]["role"] = r_val
                            st.session_state[f"r_{p_target}"] = r_val

                    st.success(f"{len(det_players)} Spieler & Rollen aus Taktik-Bild übernommen!")
                    st.rerun()

        # 2. STARTELF-SCREENSHOT (Aktualisiert Ratings, Versionen, PlayStyles+ & Stats!)
        with u2:
            up_team = st.file_uploader("2. Startelf-Screenshot (Version & OVR abgleichen)", type=["png", "jpg", "jpeg", "webp"], key="up_t")
            if up_team and st.button("⚡ Versionen & Stats abgleichen"):
                with st.spinner("Gleiche Karten-Versionen, OVR & PlayStyles+ mit Datenbank ab..."):
                    ocr = init_ocr()
                    res_t, _ = ocr(np.array(Image.open(up_team).convert("RGB")))
                    boxes = [(sum(p[0] for p in c)/4.0, sum(p[1] for p in c)/4.0, str(tx).strip()) for c, tx, _ in (res_t or [])]
                    df_curr = load_players()
                    det_cards = match_player_from_ocr(boxes, df_curr)

                    updated_count = 0
                    # Aktualisiere bestehende Startelf-Spieler mit der exakten Karten-Version (OVR/Promo) aus dem Bild
                    for pos_k, curr_disp in list(st.session_state.squad.items()):
                        if curr_disp == "-- Bitte Spieler wählen --":
                            continue
                        curr_name = curr_disp.split("(")[0].strip().lower()
                        for _, _, scanned_disp in det_cards:
                            scanned_name = scanned_disp.split("(")[0].strip().lower()
                            if curr_name in scanned_name or scanned_name in curr_name:
                                st.session_state.squad[pos_k] = scanned_disp
                                st.session_state[f"sq_{pos_k}"] = scanned_disp
                                updated_count += 1
                                break

                    # Falls Startelf noch leer war, fülle sie direkt mit den erkannten Karten
                    if updated_count == 0 and det_cards:
                        det_cards.sort(key=lambda it: (round(it[1]/65), it[0]))
                        order = ["ST", "LF", "RF", "ZOM", "LZDM", "RZDM", "LV", "LIV", "RIV", "RV", "TW"]
                        used = set()
                        for s in order:
                            for cx, cy, disp in det_cards:
                                if disp in used:
                                    continue
                                m_row = df_curr[df_curr["display_name"] == disp]
                                p_pos = str(m_row.iloc[0]["positions"]) if not m_row.empty else ""
                                if any(h in p_pos for h in POS_HINTS[s]):
                                    st.session_state.squad[s] = disp
                                    st.session_state[f"sq_{s}"] = disp
                                    used.add(disp)
                                    updated_count += 1
                                    break

                    st.success(f"{updated_count} Karten-Versionen & Einzelwerte aktualisiert!")
                    st.rerun()

        # 3. VEREIN / BANK SCREENSHOTS
        with u3:
            up_club = st.file_uploader("3. Verein / Bank Screenshots", type=["png", "jpg", "jpeg", "webp"], accept_multiple_files=True, key="up_c")
            if up_club and st.button("🔍 Vereinsspieler einlesen"):
                with st.spinner("Scanne Verein..."):
                    ocr = init_ocr()
                    df_curr = load_players()
                    club_set = set(st.session_state.club_players)
                    for f_img in up_club:
                        res_c, _ = ocr(np.array(Image.open(f_img).convert("RGB")))
                        boxes = [(sum(p[0] for p in c)/4.0, sum(p[1] for p in c)/4.0, str(tx).strip()) for c, tx, _ in (res_c or [])]
                        for _, _, disp in match_player_from_ocr(boxes, df_curr):
                            club_set.add(disp)
                    st.session_state.club_players = list(club_set)
                    st.success(f"{len(st.session_state.club_players)} Vereinsspieler gespeichert!")


    col_l, col_r = st.columns([1.05, 1.15])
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
        phase = st.radio("Taktiktafel-Ansicht:", ["⚡ Offensiv-Bewegung", "🛡️ Defensiv-Ordnung", "🔄 Beide Phasen"], horizontal=True)
        draw_magnet_board(t, st.session_state.squad, phase)

    st.markdown("---")
    st.subheader("Startelf & FC IQ Rollen-Matrix")
    df_latest = load_players()
    role_opts = {
        "TW": ["Torwart", "Mitspielender Torwart"],
        "LV": ["Außenverteidiger", "Flügelverteidiger", "Offensiver Flügelverteidiger", "Falscher Verteidiger"],
        "RV": ["Außenverteidiger", "Flügelverteidiger", "Offensiver Flügelverteidiger", "Falscher Verteidiger"],
        "LIV": ["Verteidiger", "Ballspielender Verteidiger", "Stopper"],
        "RIV": ["Verteidiger", "Ballspielender Verteidiger", "Stopper"],
        "LZDM": ["Absicherer", "Tiefliegender Spielmacher", "Zentraler Mittelfeldspieler"],
        "RZDM": ["Absicherer", "Tiefliegender Spielmacher", "Zentraler Mittelfeldspieler"],
        "ZOM": ["Spielmacher", "Schattenstürmer", "Halbflügel"],
        "LF": ["Innenstürmer", "Flügelspieler", "Breiter Spielmacher"],
        "RF": ["Innenstürmer", "Flügelspieler", "Breiter Spielmacher"],
        "ST": ["Stoßstürmer", "Zielspieler", "Falsche 9", "Knipser"]
    }
    focus_opts = ["Ausgeglichen", "Verteidigen", "Aufbau", "Roaming", "Angriff"]
    fam_opts = ["Basis", "Role+", "Role++"]

    for pk, allowed in POS_HINTS.items():
        c_p, c_pl, c_ro, c_fo, c_fa = st.columns([0.6, 2.5, 1.8, 1.4, 1.1])
        c_p.markdown(f"**{pk}**")
        mask = df_latest["positions"].astype(str).apply(lambda p: any(tag in [x.strip() for x in p.split(",")] for tag in allowed))
        fl = df_latest[mask]["display_name"].tolist()
        sv = st.session_state.squad.get(pk, "-- Bitte Spieler wählen --")
        if sv != "-- Bitte Spieler wählen --" and sv not in fl:
            fl = [sv] + fl
        pl = ["-- Bitte Spieler wählen --"] + fl
        st.session_state.squad[pk] = c_pl.selectbox("Spieler", pl, index=pl.index(sv) if sv in pl else 0, key=f"sq_{pk}", label_visibility="collapsed")

        cr = t["roles"][pk]["role"]
        opts = role_opts[pk]
        t["roles"][pk]["role"] = c_ro.selectbox("Rolle", opts, index=opts.index(cr) if cr in opts else 0, key=f"r_{pk}", label_visibility="collapsed")

        cf = t["roles"][pk]["focus"]
        t["roles"][pk]["focus"] = c_fo.selectbox("Fokus", focus_opts, index=focus_opts.index(cf) if cf in focus_opts else 0, key=f"f_{pk}", label_visibility="collapsed")

        cfa = t["roles"][pk]["fam"]
        t["roles"][pk]["fam"] = c_fa.selectbox("Stufe", fam_opts, index=fam_opts.index(cfa) if cfa in fam_opts else 1, key=f"fa_{pk}", label_visibility="collapsed")
with tab_analyse:
    sel = {k: v for k, v in st.session_state.squad.items() if v != "-- Bitte Spieler wählen --"}
    if len(sel) < 11:
        st.warning(f"Bitte zuerst alle 11 Spieler im Taktik-Labor einlesen oder auswählen (aktuell: {len(sel)}/11).")
    else:
        t = st.session_state.tactics
        df_curr = load_players()
        team_data = [(s, df_curr[df_curr["display_name"] == d].iloc[0]) for s, d in sel.items() if not df_curr[df_curr["display_name"] == d].empty]
        score = 100
        strengths = []
        weaknesses = []
        scanned_txt = " ".join(st.session_state.scanned_roles)

        for s, r in team_data:
            req = t["roles"][s]
            rs = f"{r['fc_iq_roles']} {scanned_txt}"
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

        st.markdown("### 🚀 Upgrade-Vorschläge (Vereinsspieler zuerst, dann Datenbank)")
        seen = set()
        for s, msg, cp in weaknesses:
            if s in seen:
                continue
            seen.add(s)
            pt = str(cp["positions"]).split(",")[0].strip()
            rf = "++" if t["roles"][s]["fam"] == "Role++" else "+"

            club_matches = [c for c in st.session_state.club_players if c not in sel.values() and pt in c]
            if club_matches:
                st.success(f"🏠 Kostenloses Upgrade bereits in deinem Verein für {s}: {', '.join(club_matches[:2])}")

            cands = df_curr[
                (df_curr["positions"].str.contains(pt, na=False)) &
                (df_curr["fc_iq_roles"].str.contains(rf, regex=False, na=False)) &
                ((df_curr["league"] == cp["league"]) | (df_curr["nation"] == cp["nation"]) | (df_curr["league"] == "Icons")) &
                (df_curr["player_name"] != cp["player_name"]) &
                (df_curr["overall"] >= cp["overall"])
            ].sort_values(by="overall", ascending=False).head(3)

            st.markdown(f"**Datenbank-Upgrades für {s} (ersetzt {cp['player_name']}):**")
            for _, up in cands.iterrows():
                st.write(f"🔹 **{up['player_name']}** ({up['overall']} OVR | {up['rarity']}) – Tempo: {int(up['face_pace'])}, Pass: {int(up['face_passing'])}, WF: {int(up['weak_foot'])}★")

with tab_db:
    st.subheader("🌐 FUT-DB Live-Suche & Karten-Import")
    q_live = st.text_input("Spieler live über FUT-DB API suchen & importieren (z. B. Neuer, Mbappe, Wirtz)")
    if q_live and st.button("🔎 Live bei FUT-DB suchen"):
        items = search_futdb_api(q_live)
        if items:
            for it in items[:8]:
                c_i1, c_i2 = st.columns([3, 1])
                pname = it.get("name", "Unbekannt")
                rat = it.get("rating", 80)
                pos = str(it.get("position", "CM")).upper()
                c_i1.write(f"**{pname}** · {rat} OVR · Pos: {pos} · Pace: {it.get('pace')} · Pass: {it.get('passing')}")
                if c_i2.button("➕ Importieren", key=f"imp_{it.get('id')}"):
                    supabase.table("custom_players").upsert({
                        "player_name": pname, "overall": int(rat), "rarity": f"FUT-DB #{it.get('rarity', 'Live')}",
                        "positions": pos, "league": "FUT-DB Live", "nation": "Unknown",
                        "face_pace": int(it.get("pace", 80)), "face_shooting": int(it.get("shooting", 80)),
                        "face_passing": int(it.get("passing", 80)), "weak_foot": int(it.get("weakFoot", 4)),
                        "playstyles_plus": "FUT-DB", "fc_iq_roles": "Role+"
                    }).execute()
                    st.cache_data.clear()
                    st.success(f"{pname} ({rat}) importiert!")
        else:
            st.info("Keine Treffer über FUT-DB gefunden oder API-Limit erreicht.")

    st.markdown("---")
    st.subheader("Lokale & Importierte Datenbank durchsuchen")
    df_show = load_players()
    sq_s = st.text_input("Filter nach Name, Liga, Nation oder PlayStyle+")
    cols_s = ["player_name", "overall", "rarity", "positions", "league", "nation", "face_pace", "face_shooting", "face_passing", "weak_foot", "playstyles_plus", "fc_iq_roles"]
    if sq_s:
        mask = df_show.apply(lambda row: sq_s.lower() in str(row.values).lower(), axis=1)
        st.dataframe(df_show[mask][cols_s].head(50), use_container_width=True)
    else:
        st.dataframe(df_show[cols_s].head(30), use_container_width=True)
