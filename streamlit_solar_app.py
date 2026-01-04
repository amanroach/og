import streamlit as st
import pandas as pd
import joblib
import os
import sqlite3
import hashlib
import binascii
from datetime import datetime

# ==========================================
# PAGE CONFIG
# ==========================================
st.set_page_config(page_title="Solar Power Predictor", layout="wide")

# ==========================================
# DATASET UNIT FIX
# ==========================================
UNIT_CONVERSION_FACTOR = 1000  # Watts → kW

# ==========================================
# DATABASE
# ==========================================
DB = "users.db"

def init_db():
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            salt TEXT,
            pw_hash TEXT,
            created_at TEXT
        )
    """)
    conn.commit()
    conn.close()

# ==========================================
# PASSWORD UTILITIES
# ==========================================
def hash_password(password, salt=None):
    if salt is None:
        salt = os.urandom(16)
    hashed = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 100_000)
    return binascii.hexlify(salt).decode(), binascii.hexlify(hashed).decode()

def verify_password(salt_hex, hash_hex, password):
    salt = binascii.unhexlify(salt_hex.encode())
    _, new_hash = hash_password(password, salt)
    return new_hash == hash_hex

def create_user(username, password):
    try:
        salt, pw_hash = hash_password(password)
        conn = sqlite3.connect(DB)
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO users VALUES(NULL,?,?,?,?)",
            (username, salt, pw_hash, datetime.now().isoformat())
        )
        conn.commit()
        conn.close()
        return True
    except sqlite3.IntegrityError:
        return False

def authenticate(username, password):
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute("SELECT salt,pw_hash FROM users WHERE username=?", (username,))
    row = cur.fetchone()
    conn.close()
    if row:
        return verify_password(row[0], row[1], password)
    return False

# ==========================================
# MODEL LOADING
# ==========================================
def load_model():
    if os.path.exists("solar_model_top5.joblib"):
        try:
            return joblib.load("solar_model_top5.joblib")
        except:
            return None
    return None

bundle = load_model()

# ==========================================
# APPLIANCES (NO FIXED HOURS)
# ==========================================
APPLIANCES = [
    ("LED Bulb (5W)", 0.005),
    ("Ceiling Fan", 0.075),
    ("TV", 0.10),
    ("Laptop", 0.065),
    ("Refrigerator (avg)", 0.15),
    ("Washing Machine", 0.50),
    ("Water Pump", 0.75),
    ("Window AC", 1.0),
    ("Split AC", 1.5),
]

# ==========================================
# WEATHER → SUNLIGHT MAP
# ==========================================
SUNLIGHT_MAP = {
    "Cloudy": 1.5,
    "Normal": 3.5,
    "Sunny": 5.5
}

# ==========================================
# SESSION STATE
# ==========================================
init_db()

if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
if "username" not in st.session_state:
    st.session_state.username = ""
if "page" not in st.session_state:
    st.session_state.page = "Home"
if "raw_pred" not in st.session_state:
    st.session_state.raw_pred = None

# ==========================================
# NAVIGATION
# ==========================================
nav = st.columns(6)
with nav[0]:
    if st.button("🏠 Home"): st.session_state.page = "Home"
with nav[1]:
    if st.session_state.logged_in and st.button("⚡ Predict"): st.session_state.page = "Predict"
with nav[2]:
    if st.session_state.logged_in and st.button("📊 Dashboard"): st.session_state.page = "Dashboard"
with nav[3]:
    if st.button("ℹ️ About Us"): st.session_state.page = "About Us"
with nav[4]:
    if not st.session_state.logged_in and st.button("🔐 Login / Signup"): st.session_state.page = "Login / Signup"
with nav[5]:
    if st.session_state.logged_in and st.button("🚪 Logout"): st.session_state.page = "Logout"

st.markdown("---")
page = st.session_state.page

# ==========================================
# HOME
# ==========================================
if page == "Home":
    st.title("🌞 Solar Power Predictor")
    st.write(
        "This system predicts solar power and allows users to define appliance usage hours "
        "for realistic energy feasibility analysis."
    )

# ==========================================
# LOGIN / SIGNUP
# ==========================================
elif page == "Login / Signup":
    st.title("Login / Signup")
    tab1, tab2 = st.tabs(["Login", "Signup"])

    with tab1:
        u = st.text_input("Username")
        p = st.text_input("Password", type="password")
        if st.button("Login"):
            if authenticate(u, p):
                st.session_state.logged_in = True
                st.session_state.username = u
                st.success("Logged in successfully")
            else:
                st.error("Invalid credentials")

    with tab2:
        u = st.text_input("New Username")
        p1 = st.text_input("New Password", type="password")
        p2 = st.text_input("Confirm Password", type="password")
        if st.button("Create Account"):
            if p1 != p2:
                st.error("Passwords do not match")
            elif create_user(u, p1):
                st.success("Account created")
            else:
                st.error("Username already exists")

# ==========================================
# LOGOUT
# ==========================================
elif page == "Logout":
    st.session_state.logged_in = False
    st.session_state.username = ""
    st.session_state.raw_pred = None
    st.success("Logged out")

# ==========================================
# PREDICT
# ==========================================
elif page == "Predict":
    if not st.session_state.logged_in:
        st.warning("Please login first")
        st.stop()

    st.title("⚡ Solar Power Prediction")

    # ----- Model Prediction -----
    if bundle:
        st.subheader("Model Prediction")
        features = bundle.get("features", [])
        inputs = {f: st.number_input(f, value=0.0) for f in features}

        if st.button("Predict"):
            X = pd.DataFrame([inputs])
            scaler = bundle.get("scaler")
            if scaler:
                X = scaler.transform(X)
            st.session_state.raw_pred = float(bundle["model"].predict(X)[0])

    raw_pred = st.session_state.raw_pred

    if raw_pred is None:
        raw_pred = st.number_input("Model Output (Dataset Scale)", 0.0, 5000.0, 500.0)

    pred_kw = raw_pred / UNIT_CONVERSION_FACTOR

    st.markdown("### 📊 Prediction Details")
    st.info(
        f"""
        **Original Model Output (Dataset Scale):** {raw_pred:.2f}

        **Converted Power Output:** {pred_kw:.2f} kW

        **Why Conversion?**  
        Dataset values are in watt-scale; conversion ensures physical correctness.
        """
    )

    # ----- Weather -----
    st.markdown("### 🌤️ Weather Condition")
    condition = st.selectbox("Select Today's Weather", list(SUNLIGHT_MAP.keys()))
    sun_hours = SUNLIGHT_MAP[condition]

    st.caption(f"Estimated Useful Sunlight Hours: {sun_hours} hours")

    predicted_energy = pred_kw * sun_hours
    usable_energy = predicted_energy * 0.8

    st.markdown(
        f"**Predicted Energy:** {predicted_energy:.2f} kWh  \n"
        f"**Usable Energy:** {usable_energy:.2f} kWh"
    )

    # ======================================
    # USER-DEFINED APPLIANCE HOURS
    # ======================================
    st.markdown("### ⚙️ Select Appliances & Usage Hours")

    selected = []

    for name, power in APPLIANCES:
        if st.checkbox(name, key=name):
            hours = st.slider(
                f"Usage hours for {name}",
                0.5, 12.0, 1.0, 0.5,
                key=f"{name}_hours"
            )
            selected.append((name, power, hours))

    required_energy = sum(power * hours for _, power, hours in selected)

    st.markdown("### 🔍 Feasibility Result")

    if not selected:
        st.info("Select appliances and usage hours.")
    else:
        if required_energy <= usable_energy:
            st.success("✅ Selected appliances can run.")
        else:
            st.error("❌ Not enough solar energy.")

        st.caption(
            f"Energy Required: {required_energy:.2f} kWh | "
            f"Available Energy: {usable_energy:.2f} kWh"
        )

# ==========================================
# DASHBOARD
# ==========================================
elif page == "Dashboard":
    st.title("📊 Dashboard")
    st.write("Prediction history can be extended here.")

# ==========================================
# ABOUT US
# ==========================================
elif page == "About Us":
    st.title("About Us")
    st.write(
        "This project allows user-defined appliance usage hours to improve realism "
        "in solar energy feasibility analysis."
    )

# ==========================================
# FOOTER
# ==========================================
st.markdown("---")
st.caption("Final Year BCA Project – Solar Power Prediction (User-Defined Appliance Hours)")
