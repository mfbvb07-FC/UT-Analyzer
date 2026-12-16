import streamlit as st
import streamlit.components.v1 as components
import pandas as pd
import hashlib
import json
import difflib
import requests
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
.hud-box { background: rgba(7, 20, 15, 0.92); border: 1px solid rgba(0, 255, 136, 0.45); border-radius: 10px; padding: 16px; margin-bottom: 14px; }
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

df_players = load_players()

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

def render_tactical_board(tactics_dict, squad_dict):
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

    n_json = json.dumps(nodes)
    html = f"""
    <style>
    body {{ margin:0; background:transparent; font-family:'Segoe UI',sans-serif; color:#E2F8EE; overflow:hidden; }}
    .bar {{ display:flex; gap:8px; justify-content:center; margin-bottom:8px; }}
    .b {{ background:rgba(0,255,136,0.12); border:1px solid #00FF88; color:#00FF88; padding:5px 12px; border-radius:6px; cursor:pointer; font-weight:bold; font-size:12px; }}
    .b.on {{ background:#00FF88; color:#030A07; }}
