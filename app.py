import joblib
import streamlit as st
import pandas as pd
import numpy as np
import json
import plotly.graph_objects as go
import networkx as nx
import time
import os
from deap import base, creator, tools, algorithms

# ---------------------------------------------------------
# PAGE CONFIG
# ---------------------------------------------------------

st.set_page_config(layout="wide")

st.markdown("""
<style>

/* -------------------------------------------------- */
/* GLOBAL LIGHT MODE DASHBOARD STYLE */
/* -------------------------------------------------- */

body {
    background-color: #F7F9FC;
}

[data-testid="stAppViewContainer"] {
    background: linear-gradient(to bottom right, #E2E8F0, #CBD5E1);
}
            
/* Main container */

.block-container {
    padding-top: 1.5rem;
    padding-bottom: 2rem;
    max-width: 95%;
}

/* -------------------------------------------------- */
/* GLOBAL PRESENTATION FONT BOOST (PROJECTOR FRIENDLY) */
/* -------------------------------------------------- */

html, body {
    font-size: 20px;
}

p, li, label, div {
    font-size: 18px;
}
/* Titles */

h1 {
    color: #1A2A44;
    font-weight: 700;
    font-size: 42px !important;
}

h2 {
    color: #2E4A7D;
    font-size: 32px !important;
}

h3 {
    color: #2E4A7D;
    font-size: 26px !important;
}

/* -------------------------------------------------- */
/* METRIC CARDS */
/* -------------------------------------------------- */

div[data-testid="stMetric"] {

    background-color: #F8FAFC;
    border-radius: 14px;

    padding: 22px;

    border: 1px solid #E5E7EB;

    box-shadow: 0 6px 14px rgba(0,0,0,0.06);

    text-align: center;
}

/* Metric label */

div[data-testid="stMetricLabel"] {

    font-size: 20px;
    font-weight: 600;
    color: #374151;
}

/* Metric value */

div[data-testid="stMetricValue"] {

    font-size: 40px;
    font-weight: 700;
    color: #111827;
}

/* -------------------------------------------------- */
/* SIDEBAR */
/* -------------------------------------------------- */

section[data-testid="stSidebar"] {

    background-color: #FFFFFF;
    border-right: 1px solid #E5E7EB;
}

section[data-testid="stSidebar"] * {
    font-size: 18px !important;
}

/* -------------------------------------------------- */
/* BUTTON STYLE */
/* -------------------------------------------------- */

.stButton>button {

    border-radius: 8px;
    font-size: 16px;
    padding: 0.4rem 1rem;
}

/* -------------------------------------------------- */
/* TABLE READABILITY */
/* -------------------------------------------------- */

[data-testid="stDataFrame"] {

    font-size: 18px;
}

/* -------------------------------------------------- */
/* PLOTLY CHART CARD STYLE */
/* -------------------------------------------------- */

.stPlotlyChart {

    border-radius: 12px;
    border: 1px solid #E5E7EB;

    padding: 10px;

    background-color: white;

    box-shadow: 0 4px 10px rgba(0,0,0,0.05);
}

/* -------------------------------------------------- */
/* EXPANDER STYLE */
/* -------------------------------------------------- */

details {

    background-color: white;
    border-radius: 10px;

    padding: 8px;

    border: 1px solid #E5E7EB;
}

/* -------------------------------------------------- */
/* SUCCESS / INFO BOX STYLE */
/* -------------------------------------------------- */

div[data-testid="stAlert"] {

    border-radius: 10px;
}

/* -------------------------------------------------- */
/* PROGRESS BAR */
/* -------------------------------------------------- */

div[data-testid="stProgressBar"] {

    height: 16px;
}

/* -------------------------------------------------- */
/* REMOVE STREAMLIT FOOTER */
/* -------------------------------------------------- */

footer {visibility: hidden;}

</style>
""", unsafe_allow_html=True)


st.markdown("""
<div style="
background: linear-gradient(135deg,#0F172A,#1E293B);
padding:28px;
border-radius:18px;
margin-bottom:20px;
box-shadow:0 8px 24px rgba(0,0,0,0.15);
">

<h1 style="
color:white;
font-size:46px;
font-weight:800;
margin-bottom:8px;
">
Peer-to-Peer Renewable Energy Trading Platform
</h1>

<p style="
color:#CBD5E1;
font-size:20px;
margin-bottom:14px;
">
Real-Time Energy Trading • Market Analytics • Grid Intelligence • Investment Analysis
</p>

<div style="
display:flex;
gap:12px;
flex-wrap:wrap;
">

<div style="
background:#059669;
padding:8px 16px;
border-radius:30px;
color:white;
font-weight:600;
">
NSGA-II Optimization
</div>

</div>
</div>
""", unsafe_allow_html=True)

GRID_PRICE = 7.6
TRADE_THRESHOLD = 0.01

# ---------------------------------------------------------
# DYNAMIC MARKET PRICING ENGINE
# ---------------------------------------------------------

def calculate_dynamic_price(
    supply,
    demand,
    base_price=5.2,
    min_price=3.5,
    max_price=7.2
):

    imbalance_ratio = (
        demand / (supply + 1e-9)
    )

    dynamic_price = (
        base_price * imbalance_ratio
    )

    dynamic_price = max(
        min_price,
        min(dynamic_price, max_price)
    )

    return round(dynamic_price, 2)


# ---------------------------------------------------------
# LOAD DATA
# ---------------------------------------------------------

@st.cache_data
def load_data():
    data = pd.read_csv(
        "virtual_37_users_energy_data.csv",
        index_col=0,
        parse_dates=True
    )
    with open("fixed_p2p_prices.json", "r") as f:
        prices = json.load(f)
    return data, prices

data, FIXED_PRICES = load_data()

NUM_USERS = len([c for c in data.columns if c.endswith("_Solar_kW")])

st.success(f"Detected {NUM_USERS} prosumers")


# ---------------------------------------------------------
# PROSUMER INVESTMENT DATA (Required for Payback Module)
# ---------------------------------------------------------

# Real Installation Costs (User1 → User37)

installation_cost_values = [
    246000, 246000, 246000, 410000, 410000, 656000, 656000,
    246000, 410000, 270600, 246000, 656000, 410000, 410000,
    410000, 270600, 270600, 328000, 410000, 410000, 410000,
    270600, 410000, 328000, 328000, 246000, 656000, 246000,
    270600, 108000, 328000, 410000, 328000, 410000, 270600,
    246000, 270600
]

installation_cost_dict = {
    f"User{i+1}": installation_cost_values[i]
    for i in range(NUM_USERS)
}


annual_generation_dict = {
    f"User{i}": data[f"User{i}_Solar_kW"].sum() * 1
    for i in range(1, NUM_USERS+1)
}

# Prevent zero-generation instability
for k in annual_generation_dict:
    if annual_generation_dict[k] <= 0:
        annual_generation_dict[k] = 1e-6


# ============================================================
# LOAD FORECAST MODEL (LSTM)
# ============================================================

# Forecast model disabled for cloud deployment
forecast_model = None
scaler = None
FORECAST_AVAILABLE = False


def generate_forecast(full_data, lookback=24, future_hours=24, error_level=0.1):

    if scaler is None or forecast_model is None:
        return full_data.tail(24).copy()

    scaled = scaler.transform(full_data.values)

    window = scaled[-lookback:].copy()
    future = []

    for _ in range(future_hours):
        pred = forecast_model.predict(window[np.newaxis], verbose=0)[0]
        future.append(pred)
        window = np.vstack([window[1:], pred])

    # 🔹 Convert back to real values
    forecast_raw = scaler.inverse_transform(np.array(future))

    forecast_df = pd.DataFrame(
        forecast_raw,
        columns=full_data.columns
    )

    for i in range(1, NUM_USERS + 1):
        solar_col = f"User{i}_Solar_kW"
        load_col  = f"User{i}_Load_kW"
        
        if solar_col in forecast_df.columns:
            hours = np.arange(len(forecast_df))
            solar_curve = np.exp(-0.5 * ((hours - 12) / 4)**2)
            capacity_factor = np.random.uniform(0.8, 1.5)
            
            forecast_df[solar_col] *= solar_curve * capacity_factor
            # Controlled forecast noise
            forecast_df[solar_col] *= (
                1 + np.random.normal(0, error_level, len(forecast_df))
            )
        if load_col in forecast_df.columns:
            demand_factor = np.random.uniform(0.9, 1.2)
            forecast_df[load_col] *= demand_factor
            forecast_df[load_col] *= (
                1 + np.random.normal(0, error_level, len(forecast_df))
            )

    return forecast_df

modes = [
    "720-Hour Historical Simulation",
    "24-Hour Forecasted Market Simulation"
]

# ---------------------------------------------------------
# MODE SELECTOR
# ---------------------------------------------------------

st.sidebar.title("Simulation Controls")

st.sidebar.markdown("""
---
### Simulation Controls

Renewable energy trading and smart-grid analytics platform.

---
""")

mode = st.sidebar.radio(
    "Market Simulation Mode",
    modes
)

matching_mode = st.sidebar.radio(
    "Matching Algorithm",
    ["Deterministic Matching", "GA Optimized Matching"]
)

# ---------------------------------------------------------
# SCENARIO SIMULATION ENGINE
# ---------------------------------------------------------

st.sidebar.markdown("---")
st.sidebar.subheader("Scenario Simulation")

scenario_mode = st.sidebar.selectbox(
    "Scenario Type",
    [
        "Normal Operation",
        "Cloudy Day",
        "Peak Demand Surge",
        "Grid Stress Event",
        "High Renewable Day",
        "Battery Failure Event"
    ]
)

page = st.sidebar.selectbox(
    "Dashboard Section",
    [
        "Market Overview",
        "Trading Network",
        "Investment Analysis",
    ]
)

k1, k2, k3, k4 = st.columns(4)

k1.markdown(f"""
<div style="
background:white;
padding:22px;
border-radius:16px;
box-shadow:0 4px 14px rgba(0,0,0,0.06);
border-left:6px solid #2563EB;
">
<h3 style="margin:0;color:#64748B;">Active Prosumers</h3>
<h1 style="margin:0;color:#0F172A;">{NUM_USERS}</h1>
</div>
""", unsafe_allow_html=True)

k2.markdown(f"""
<div style="
background:white;
padding:22px;
border-radius:16px;
box-shadow:0 4px 14px rgba(0,0,0,0.06);
border-left:6px solid #059669;
">
<h3 style="margin:0;color:#64748B;">Grid Tariff</h3>
<h1 style="margin:0;color:#0F172A;">₹{GRID_PRICE}</h1>
</div>
""", unsafe_allow_html=True)

k3.markdown(f"""
<div style="
background:white;
padding:22px;
border-radius:16px;
box-shadow:0 4px 14px rgba(0,0,0,0.06);
border-left:6px solid #EA580C;
">
<h3 style="margin:0;color:#64748B;">Simulation Engine</h3>
<h2 style="margin:0;color:#0F172A;">{matching_mode}</h2>
</div>
""", unsafe_allow_html=True)

k4.markdown(f"""
<div style="
background:white;
padding:22px;
border-radius:16px;
box-shadow:0 4px 14px rgba(0,0,0,0.06);
border-left:6px solid #0EA5E9;
">
<h3 style="margin:0;color:#64748B;">Market Mode</h3>
<h2 style="margin:0;color:#0F172A;">{mode}</h2>
</div>
""", unsafe_allow_html=True)


# ---------------------------------------------------------
# TRADING LOGIC
# ---------------------------------------------------------


def run_simple_trading(row):

    trades = []
    net = {}

    for i in range(1, NUM_USERS+1):
        net_val = (
            row[f"User{i}_Solar_kW"]
            + row.get(f"User{i}_Battery_Charge_kW", 0)
            - row[f"User{i}_Load_kW"]
        )
        net[f"User{i}"] = net_val


    sellers = {k:v for k,v in net.items() if v > TRADE_THRESHOLD}
    buyers  = {k:-v for k,v in net.items() if v < -TRADE_THRESHOLD}

    # Sequential Bias: prioritize large sellers first
    sellers = dict(sorted(sellers.items(),
                          key=lambda x: x[1],
                          reverse=True))
    
    total_supply = sum(sellers.values())
    total_demand = sum(buyers.values())

    market_price = calculate_dynamic_price(
        total_supply,
        total_demand
    )


    for s in sellers:
        for b in buyers:

            if sellers[s] <= 0 or buyers[b] <= 0:
                continue

            raw_amt = min(sellers[s], buyers[b])
            amt = 0.35 * raw_amt   # 60% cap


            trades.append({
                "Seller": s,
                "Buyer": b,
                "Energy (kWh)": round(amt,3),
                "Price (₹/kWh)": market_price
            })

            sellers[s] -= amt
            buyers[b] -= amt

    return pd.DataFrame(trades)

def run_ga_trading(row):

    net = {}

    for i in range(1, NUM_USERS+1):
        net_val = (
            row[f"User{i}_Solar_kW"]
            + row.get(f"User{i}_Battery_Charge_kW", 0)
            - row[f"User{i}_Load_kW"]
        )
        net[f"User{i}"] = net_val


    sellers = {k:v for k,v in net.items() if v > TRADE_THRESHOLD}
    buyers  = {k:-v for k,v in net.items() if v < -TRADE_THRESHOLD}
    
    total_supply = sum(sellers.values())
    total_demand = sum(buyers.values())

    market_price = calculate_dynamic_price(
        total_supply,
        total_demand
    )
    
         
    if not sellers or not buyers:
        return pd.DataFrame()

    seller_list = list(sellers.keys())
    buyer_list = list(buyers.keys())

    ns = len(seller_list)
    nb = len(buyer_list)

    if not hasattr(creator, "FitnessMulti"):
        creator.create("FitnessMulti", base.Fitness, weights=(1.0, -1.0, -1.0))
    if not hasattr(creator, "Individual"):
        creator.create("Individual", list, fitness=creator.FitnessMulti)

    toolbox = base.Toolbox()
    toolbox.register("attr_float", np.random.rand)

    toolbox.register("individual", tools.initRepeat,
                     creator.Individual,
                     toolbox.attr_float,
                     n=ns*nb)
    toolbox.register("population", tools.initRepeat,
                     list,
                     toolbox.individual)


    def evaluate(best):

      ex = sellers.copy()
      de = buyers.copy()

      total_energy = 0
      benefits = []

      initial_stress = abs(total_supply - total_demand)

      for i in range(ns):
          for j in range(nb):

              idx = i*nb + j

              possible = min(
                  ex[seller_list[i]],
                  de[buyer_list[j]]
              )

              allocation = max(0, min(1, best[idx]))
              trade = allocation * possible

              ex[seller_list[i]] -= trade
              de[buyer_list[j]] -= trade

              total_energy += trade

              if trade > 0:

                  buyer_gain = trade * (
                      GRID_PRICE -
                      market_price

                  )

                  seller_gain = trade * (
                      market_price - 3.15
                  )

                  benefits.append(buyer_gain)
                  benefits.append(seller_gain)

      if len(benefits) > 1:
          mean_benefit = np.mean(benefits)
          normalized = [(b - mean_benefit)**2 for b in benefits]
          variance = np.mean(normalized)
      else:
          variance = 0

      residual_supply = sum(ex.values())
      residual_demand = sum(de.values())
      stability_penalty = abs(residual_supply - residual_demand)

      
      return total_energy, variance * 10, stability_penalty + 0.1 * initial_stress


    toolbox.register("evaluate", evaluate)
    toolbox.register("mate", tools.cxTwoPoint)
    toolbox.register("mutate", tools.mutGaussian,
                     mu=0, sigma=0.3, indpb=0.2)
    toolbox.register("select", tools.selNSGA2)


    pop = toolbox.population(n=20)
    algorithms.eaSimple(pop, toolbox,
                        cxpb=0.7,
                        mutpb=0.3,
                        ngen=5,   # reduced for stability
                        verbose=False)
    
    pareto_front = tools.sortNondominated(pop, len(pop), first_front_only=True)[0]

    energies = np.array([ind.fitness.values[0] for ind in pareto_front])
    variances = np.array([ind.fitness.values[1] for ind in pareto_front])

    stabilities = np.array([ind.fitness.values[2] for ind in pareto_front])

    if len(pareto_front) == 1:
        best = pareto_front[0]
    else:
        e_norm = (energies - energies.min()) / (energies.max() - energies.min() + 1e-9)
        f_norm = 1 - ((variances - variances.min()) /
                      (variances.max() - variances.min() + 1e-9))
        s_norm = 1 - ((stabilities - stabilities.min()) /
              (stabilities.max() - stabilities.min() + 1e-9))
        
        scores = 0.5 * e_norm + 0.3 * f_norm + 0.2 * s_norm

        best = pareto_front[np.argmax(scores)]
    
    trades = []
    ex = sellers.copy()
    de = buyers.copy()
    for i in range(ns):
        for j in range(nb):
            idx = i * nb + j
            possible = min(
                ex[seller_list[i]],
                de[buyer_list[j]]
            )
            
            allocation = max(0, min(1, best[idx]))
            trade = allocation * possible

            
            if trade > 0.001:
                trades.append({
                    "Seller": seller_list[i],
                    "Buyer": buyer_list[j],
                    "Energy (kWh)": round(trade, 3),
                    "Price (₹/kWh)": market_price
                })
                ex[seller_list[i]] -= trade
                de[buyer_list[j]] -= trade

    
    return pd.DataFrame(trades)

# ---------------------------------------------------------
# KPI DISPLAY FUNCTION
# ---------------------------------------------------------

def show_market_kpis(trades):

    if trades.empty:
        return

    total_energy = trades["Energy (kWh)"].sum()

    avg_price = np.average(
        trades["Price (₹/kWh)"],
        weights=trades["Energy (kWh)"]
    )

    savings_pct = ((GRID_PRICE - avg_price) / GRID_PRICE) * 100


    col1, col2, col3, col4,  = st.columns(4)

    col1.metric("Energy Traded", f"{total_energy:.2f} kWh")
    col2.metric("Average P2P Price", f"₹{avg_price:.2f}")
    col3.metric("Buyer Savings", f"{savings_pct:.1f}%")
    col4.metric("Total Trades", len(trades))

# ---------------------------------------------------------
# AI MARKET INTELLIGENCE PANEL
# ---------------------------------------------------------

def show_market_intelligence(row, trades):

    total_supply = 0
    total_demand = 0

    for i in range(1, NUM_USERS+1):

        net_val = (
            row[f"User{i}_Solar_kW"]
            + row.get(f"User{i}_Battery_Charge_kW", 0)
            - row[f"User{i}_Load_kW"]
        )

        if net_val > 0:
            total_supply += net_val
        else:
            total_demand += abs(net_val)

    # MARKET PRESSURE

    if total_supply > total_demand * 1.1:
        market_condition = "Supply Dominant"
        color = "green"

    elif total_demand > total_supply * 1.1:
        market_condition = "Demand Dominant"
        color = "red"

    else:
        market_condition = "Balanced Market"
        color = "orange"

    # RENEWABLE SURPLUS

    renewable_ratio = total_supply / (total_supply + total_demand + 1e-9)

    if renewable_ratio > 0.6:
        renewable_status = "High Renewable Surplus"

    elif renewable_ratio > 0.3:
        renewable_status = "Moderate Renewable Supply"

    else:
        renewable_status = "Low Renewable Availability"

    # MARKET ACTIVITY

    energy_traded = trades["Energy (kWh)"].sum() if not trades.empty else 0

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Market Condition",
        market_condition
    )

    col2.metric(
        "Renewable Availability",
        renewable_status
    )

    col3.metric(
        "Energy Cleared",
        f"{energy_traded:.2f} kWh"
    )



# ---------------------------------------------------------
# AI MARKET INSIGHT ENGINE
# ---------------------------------------------------------

def generate_ai_insight(row, trades, efficiency):

    total_supply = 0
    total_demand = 0

    for i in range(1, NUM_USERS+1):

        net_val = (
            row[f"User{i}_Solar_kW"]
            + row.get(f"User{i}_Battery_Charge_kW", 0)
            - row[f"User{i}_Load_kW"]
        )

        if net_val > 0:
            total_supply += net_val
        else:
            total_demand += abs(net_val)

    insight = []

    # Market condition
    if total_supply > total_demand * 1.1:
        insight.append(
            "Supply is currently dominant in the network."
        )

    elif total_demand > total_supply * 1.1:
        insight.append(
            "Demand pressure is currently higher than supply."
        )

    else:
        insight.append(
            "Market supply and demand are balanced."
        )

    # Renewable availability
    renewable_ratio = total_supply / (total_supply + total_demand + 1e-9)

    if renewable_ratio > 0.6:
        insight.append(
            "Renewable energy availability is high across prosumers."
        )

    elif renewable_ratio > 0.3:
        insight.append(
            "Renewable production is moderate in the network."
        )

    else:
        insight.append(
            "Renewable generation is currently limited."
        )

    # Efficiency insight
    if efficiency > 70:
        insight.append(
            "Market efficiency is high, indicating effective energy matching."
        )

    elif efficiency > 40:
        insight.append(
            "Market efficiency is moderate."
        )

    else:
        insight.append(
            "Energy matching efficiency is relatively low."
        )

    return insight

# ---------------------------------------------------------
# MARKET HEALTH INDEX (MHI)
# ---------------------------------------------------------

def calculate_market_health(row, trades):

    total_supply = 0
    total_demand = 0

    for i in range(1, NUM_USERS + 1):

        net_val = (
            row[f"User{i}_Solar_kW"]
            + row.get(f"User{i}_Battery_Charge_kW", 0)
            - row[f"User{i}_Load_kW"]
        )

        if net_val > 0:
            total_supply += net_val
        else:
            total_demand += abs(net_val)

    imbalance = abs(total_supply - total_demand)

    # ---------------------------------------------
    # BALANCE SCORE
    # ---------------------------------------------

    balance_score = max(
        0,
        100 - (imbalance * 5)
    )

    # ---------------------------------------------
    # LIQUIDITY SCORE
    # ---------------------------------------------

    liquidity_score = min(
        100,
        len(trades) * 8
    )

    # ---------------------------------------------
    # RENEWABLE SCORE
    # ---------------------------------------------

    renewable_ratio = (
        total_supply /
        (total_supply + total_demand + 1e-9)
    )

    renewable_score = renewable_ratio * 100

    # ---------------------------------------------
    # COMPOSITE MARKET HEALTH INDEX
    # ---------------------------------------------

    MHI = (
        0.4 * balance_score +
        0.3 * liquidity_score +
        0.3 * renewable_score
    )

    return round(MHI, 2)

# ---------------------------------------------------------
# MARKET RISK FORECAST ENGINE
# ---------------------------------------------------------

def predict_market_risk(sim_data, current_hour):

    future_window = min(current_hour + 6, len(sim_data)-1)

    imbalances = []

    for h in range(current_hour, future_window + 1):

        row = sim_data.iloc[h]

        total_supply = 0
        total_demand = 0

        for i in range(1, NUM_USERS + 1):

            net_val = (
                row[f"User{i}_Solar_kW"]
                + row.get(f"User{i}_Battery_Charge_kW", 0)
                - row[f"User{i}_Load_kW"]
            )

            if net_val > 0:
                total_supply += net_val
            else:
                total_demand += abs(net_val)

        imbalance = abs(total_supply - total_demand)

        imbalances.append(imbalance)

    avg_risk = np.mean(imbalances)

    if avg_risk < 5:
        risk_level = "Low Risk"
        color = "#059669"

    elif avg_risk < 15:
        risk_level = "Moderate Risk"
        color = "#EA580C"

    else:
        risk_level = "High Risk"
        color = "#DC2626"

    return {
        "risk": round(avg_risk, 2),
        "status": risk_level,
        "color": color
    }

# ---------------------------------------------------------
# GRID DEPENDENCY INTELLIGENCE ENGINE
# ---------------------------------------------------------

def calculate_grid_dependency(row, trades):

    total_demand = 0
    total_p2p_supply = 0

    for i in range(1, NUM_USERS + 1):

        load = row[f"User{i}_Load_kW"]

        total_demand += load

    if not trades.empty:

        total_p2p_supply = trades["Energy (kWh)"].sum()

    grid_dependency = max(
        0,
        total_demand - total_p2p_supply
    )

    dependency_ratio = (
        grid_dependency /
        (total_demand + 1e-9)
    ) * 100

    self_sufficiency = 100 - dependency_ratio

    return {
        "grid_energy": round(grid_dependency, 2),
        "dependency_ratio": round(dependency_ratio, 2),
        "self_sufficiency": round(self_sufficiency, 2)
    }

# ---------------------------------------------------------
# AI MARKET ANOMALY DETECTION ENGINE
# ---------------------------------------------------------

def detect_market_anomalies(
    trades,
    total_supply,
    total_demand
):

    anomalies = []

    if trades.empty:
        anomalies.append(
            "No market activity detected."
        )
        return anomalies

    avg_price = np.average(
        trades["Price (₹/kWh)"],
        weights=trades["Energy (kWh)"]
    )

    total_energy = trades["Energy (kWh)"].sum()

    market_stress = abs(
        total_supply - total_demand
    )

    # ---------------------------------------------
    # PRICE SPIKE
    # ---------------------------------------------

    if avg_price > GRID_PRICE * 0.9:
        anomalies.append(
            "High market price spike detected."
        )

    # ---------------------------------------------
    # LOW LIQUIDITY
    # ---------------------------------------------

    if len(trades) < 3:
        anomalies.append(
            "Low market liquidity detected."
        )

    # ---------------------------------------------
    # MARKET STRESS
    # ---------------------------------------------

    if market_stress > 15:
        anomalies.append(
            "Severe supply-demand imbalance detected."
        )

    # ---------------------------------------------
    # LOW RENEWABLE FLOW
    # ---------------------------------------------

    if total_energy < 2:
        anomalies.append(
            "Very low renewable trading activity."
        )

    # ---------------------------------------------
    # HEALTHY MARKET
    # ---------------------------------------------

    if len(anomalies) == 0:
        anomalies.append(
            "No major anomalies detected."
        )

    return anomalies

# ---------------------------------------------------------
# TEMPORAL MARKET STABILITY ENGINE
# ---------------------------------------------------------

def calculate_market_stability(
    sim_data,
    matching_mode,
    PRECOMPUTED_DET,
    PRECOMPUTED_GA
):

    hourly_energy = []
    hourly_prices = []

    total_hours = len(sim_data)

    for h in range(total_hours):

        if matching_mode == "Deterministic Matching":
            trades_h = PRECOMPUTED_DET[h]
        else:
            trades_h = PRECOMPUTED_GA[h]

        if trades_h.empty:
            hourly_energy.append(0)
            hourly_prices.append(GRID_PRICE)
            continue

        energy = trades_h["Energy (kWh)"].sum()

        avg_price = np.average(
            trades_h["Price (₹/kWh)"],
            weights=trades_h["Energy (kWh)"]
        )

        hourly_energy.append(energy)
        hourly_prices.append(avg_price)

    energy_volatility = np.std(hourly_energy)

    price_volatility = np.std(hourly_prices)

    stability_score = max(
        0,
        100 - (
            energy_volatility * 5
            +
            price_volatility * 15
        )
    )

    return {
        "score": round(stability_score, 2),
        "energy_volatility": round(energy_volatility, 2),
        "price_volatility": round(price_volatility, 2)
    }

# ---------------------------------------------------------
# AI STRATEGIC RECOMMENDATION ENGINE
# ---------------------------------------------------------

def generate_strategic_recommendations(
    market_health,
    market_stability,
    grid_stats,
    risk_forecast,
    renewable_ratio,
    market_stress
):

    recommendations = []

    # -------------------------------------------------
    # MARKET HEALTH
    # -------------------------------------------------

    if market_health < 40:
        recommendations.append(
            "Increase distributed renewable participation to improve market balance."
        )

    elif market_health < 70:
        recommendations.append(
            "Moderate optimization recommended for improving liquidity and energy circulation."
        )

    else:
        recommendations.append(
            "Market operating conditions are currently healthy."
        )

    # -------------------------------------------------
    # STABILITY ANALYSIS
    # -------------------------------------------------

    if market_stability["score"] < 50:
        recommendations.append(
            "High temporal volatility detected. Battery-assisted stabilization recommended."
        )

    elif market_stability["score"] < 75:
        recommendations.append(
            "Moderate volatility observed. Dynamic demand response may improve stability."
        )

    else:
        recommendations.append(
            "Temporal market stability is strong."
        )

    # -------------------------------------------------
    # GRID DEPENDENCY
    # -------------------------------------------------

    if grid_stats["dependency_ratio"] > 60:
        recommendations.append(
            "Grid dependency is high. Renewable surplus incentives should be increased."
        )

    elif grid_stats["dependency_ratio"] > 30:
        recommendations.append(
            "Moderate utility dependency detected. Local trading expansion recommended."
        )

    else:
        recommendations.append(
            "Grid independence level is excellent."
        )

    # -------------------------------------------------
    # RISK FORECAST
    # -------------------------------------------------

    if risk_forecast["risk"] > 15:
        recommendations.append(
            "Potential future instability detected. Pre-emptive energy balancing recommended."
        )

    elif risk_forecast["risk"] > 5:
        recommendations.append(
            "Mild forecasted instability observed. Adaptive pricing may reduce stress."
        )

    else:
        recommendations.append(
            "Short-term market risk remains low."
        )

    # -------------------------------------------------
    # RENEWABLE PENETRATION
    # -------------------------------------------------

    if renewable_ratio < 0.3:
        recommendations.append(
            "Renewable penetration is low. Additional solar integration recommended."
        )

    elif renewable_ratio < 0.6:
        recommendations.append(
            "Renewable utilization is moderate. Storage optimization can improve efficiency."
        )

    else:
        recommendations.append(
            "Renewable contribution is operating efficiently."
        )

    # -------------------------------------------------
    # MARKET STRESS
    # -------------------------------------------------

    if market_stress > 15:
        recommendations.append(
            "Severe supply-demand imbalance detected. Demand-side management required."
        )

    elif market_stress > 5:
        recommendations.append(
            "Moderate imbalance observed. AI-assisted redistribution recommended."
        )

    else:
        recommendations.append(
            "Supply-demand equilibrium is stable."
        )

    return recommendations


# ---------------------------------------------------------
# ENERGY TRADING NETWORK VISUALIZATION
# ---------------------------------------------------------

def show_trading_network(trades):

    if trades.empty:
        st.warning("No trading activity in this hour.")
        return

    G = nx.DiGraph()

    sellers_list = trades["Seller"].unique().tolist()
    buyers_list = trades["Buyer"].unique().tolist()

    for i in range(1, NUM_USERS+1):
        user = f"User{i}"

        if user in sellers_list:
            G.add_node(user, role="Seller")

        elif user in buyers_list:
            G.add_node(user, role="Buyer")

        else:
            G.add_node(user, role="Inactive")

    for _, r in trades.iterrows():
        G.add_edge(
            r["Seller"],
            r["Buyer"],
            weight=r["Energy (kWh)"]
        )

    pos = nx.spring_layout(G, seed=42)

    fig = go.Figure()

    # ENERGY FLOW LINES

    for edge in G.edges(data=True):

        x0, y0 = pos[edge[0]]
        x1, y1 = pos[edge[1]]

        energy = edge[2]["weight"]

        fig.add_trace(go.Scatter(
            x=[x0, x1],
            y=[y0, y1],
            mode="lines",
            line=dict(width=2 + energy*4, color="#1f77b4"),
            hoverinfo="text",
            text=f"{edge[0]} → {edge[1]}<br>{energy:.2f} kWh",
            showlegend=False
        ))

    # NODES

    for role, color in [("Seller","green"),
                        ("Buyer","red"),
                        ("Inactive","lightgray")]:

        xs, ys, texts = [], [], []

        for node, data in G.nodes(data=True):

            if data["role"] == role:
                x, y = pos[node]
                xs.append(x)
                ys.append(y)
                texts.append(node)

        fig.add_trace(go.Scatter(
            x=xs,
            y=ys,
            mode="markers+text",
            text=texts,
            textposition="top center",
            marker=dict(size=18, color=color),
            name=role
        ))

    fig.update_layout(

        title="Real-Time Peer-to-Peer Energy Trading Network",

        font=dict(size=18),

        plot_bgcolor="white",
        paper_bgcolor="white",

        height=650
    )

    st.plotly_chart(fig, use_container_width=True)


# ---------------------------------------------------------
# SELECT DATA
# ---------------------------------------------------------

if mode == "720-Hour Historical Simulation":
    sim_data = data.reset_index(drop=True)
    max_hour = len(sim_data) - 1
   
elif mode == "24-Hour Forecasted Market Simulation":
    
    sim_data = generate_forecast(
        data,
        error_level=0.10
    )

    sim_data.reset_index(drop=True, inplace=True)
    max_hour = 23

# ---------------------------------------------------------
# DIGITAL TWIN SCENARIO ENGINE
# ---------------------------------------------------------

def apply_market_scenario(
    sim_data,
    scenario_mode
):

    modified = sim_data.copy()

    # ---------------------------------------------
    # CLOUDY DAY
    # ---------------------------------------------

    if scenario_mode == "Cloudy Day":

        for i in range(1, NUM_USERS + 1):

            solar_col = f"User{i}_Solar_kW"

            if solar_col in modified.columns:

                modified[solar_col] *= 0.20
            
            battery_col = f"User{i}_Battery_Charge_kW"

            if battery_col in modified.columns:

                modified[battery_col] *= 0.40

    # ---------------------------------------------
    # PEAK DEMAND SURGE
    # ---------------------------------------------

    elif scenario_mode == "Peak Demand Surge":

        for i in range(1, NUM_USERS + 1):

            load_col = f"User{i}_Load_kW"

            if load_col in modified.columns:

                modified[load_col] *= 1.80

            battery_col = f"User{i}_Battery_Charge_kW"

            if battery_col in modified.columns:
                modified[battery_col] *= 0.75

    # ---------------------------------------------
    # GRID STRESS EVENT
    # ---------------------------------------------

    elif scenario_mode == "Grid Stress Event":

        for i in range(1, NUM_USERS + 1):

            load_col = f"User{i}_Load_kW"
            solar_col = f"User{i}_Solar_kW"
            battery_col = f"User{i}_Battery_Charge_kW"

            if load_col in modified.columns:
                modified[load_col] *= 1.75

            if solar_col in modified.columns:
                modified[solar_col] *= 0.35
            
            if battery_col in modified.columns:
                modified[battery_col] *= 0.25

    # ---------------------------------------------
    # HIGH RENEWABLE DAY
    # ---------------------------------------------

    elif scenario_mode == "High Renewable Day":

        for i in range(1, NUM_USERS + 1):

            solar_col = f"User{i}_Solar_kW"

            if solar_col in modified.columns:

                modified[solar_col] *= 1.70
                
    # ---------------------------------------------
    # BATTERY FAILURE EVENT
    # ---------------------------------------------

    elif scenario_mode == "Battery Failure Event":

        battery_cols = [
            c for c in modified.columns
            if "Battery" in c
        ]

        for c in battery_cols:
            modified[c] = 0
        
        for i in range(1, NUM_USERS + 1):

            solar_col = f"User{i}_Solar_kW"

            if solar_col in modified.columns:
                modified[solar_col] *= 0.85

    return modified

# Apply scenario transformation
sim_data = apply_market_scenario(
    sim_data,
    scenario_mode
)

# ---------------------------------------------------------
# PRECOMPUTE MARKET RESULTS
# ---------------------------------------------------------

@st.cache_resource(show_spinner=False)
def precompute_market_results(sim_data_json):

    sim_data = pd.read_json(sim_data_json)

    det_results = {}
    ga_results = {}

    total_hours = len(sim_data)

    for h in range(total_hours):

        row_h = sim_data.iloc[h]

        det_results[h] = run_simple_trading(row_h)
        ga_results[h] = run_ga_trading(row_h)

    return det_results, ga_results

with st.spinner("Initializing market optimization engine..."):

    PRECOMPUTED_DET, PRECOMPUTED_GA = (
        precompute_market_results(
            sim_data.to_json()
        )
    )


fairness_weight = 1.5

hour = st.slider(
    "Select Hour",
    0,
    max_hour,
    0
)

row = sim_data.iloc[hour]

if matching_mode == "Deterministic Matching":
    trades = PRECOMPUTED_DET[hour].copy()
else:
    trades = PRECOMPUTED_GA[hour].copy()

# ---------------------------------------------------------
# BASIC ANALYTICS ENGINE
# ---------------------------------------------------------

if not trades.empty:

    trades["Payment (₹)"] = (
        trades["Energy (kWh)"] *
        trades["Price (₹/kWh)"]
    )

    buyer_savings = (
        (GRID_PRICE - trades["Price (₹/kWh)"]) *
        trades["Energy (kWh)"]
    ).sum()

    seller_extra = (
        (trades["Price (₹/kWh)"] - 3.15) *
        trades["Energy (kWh)"]
    ).sum()

    total_welfare = (
        buyer_savings + seller_extra
    )

    # -----------------------------------------
    # SIMPLE COMPARISON TABLE
    # -----------------------------------------

    comparison_df = pd.DataFrame({
        "Metric": [
            "Total Energy",
            "Buyer Savings",
            "Seller Revenue",
            "Total Welfare"
        ],
        "Value": [
            trades["Energy (kWh)"].sum(),
            buyer_savings,
            seller_extra,
            total_welfare
        ]
    })

    # -----------------------------------------
    # SIMPLE VOLATILITY TABLE
    # -----------------------------------------

    vol_df = pd.DataFrame({
        "Metric": [
            "Energy Std Dev",
            "Price Std Dev"
        ],
        "Value": [
            trades["Energy (kWh)"].std(),
            trades["Price (₹/kWh)"].std()
        ]
    })

    # -----------------------------------------
    # SIMPLE PAYBACK TABLE
    # -----------------------------------------

    payback_rows = []

    for user, install_cost in installation_cost_dict.items():

        annual_gen = annual_generation_dict[user]

        annual_savings = annual_gen * 2.5

        project_lifetime = 20

        roi_percentage = (
            (annual_savings * project_lifetime) /
            (install_cost + 1e-9)
        ) * 100

        payback_rows.append({
            "Prosumer": user,
            "Installation Cost (₹)": round(install_cost, 2),
            "Payback (%)": round(roi_percentage, 2)
        })

    payback_df = pd.DataFrame(payback_rows)

    total_installation_cost = sum(
        installation_cost_dict.values()
    )

    total_annual_p2p_savings = buyer_savings * 365

    cei = (
        total_annual_p2p_savings /
        (total_installation_cost + 1e-9)
    ) * 100

    

# ---------------------------------------------------------
# DEFAULT VALUES TO PREVENT PAGE CRASH
# ---------------------------------------------------------

if "buyer_savings" not in locals():
    buyer_savings = 0

if "seller_extra" not in locals():
    seller_extra = 0

if "total_welfare" not in locals():
    total_welfare = 0

if "payback_df" not in locals():
    payback_df = pd.DataFrame()

if "comparison_df" not in locals():
    comparison_df = pd.DataFrame()

if "vol_df" not in locals():
    vol_df = pd.DataFrame()


# ---------------------------------------------------------
# SAFE CURRENT HOUR TRACKING
# ---------------------------------------------------------

if page == "Market Overview":

    st.header("Market Overview")

    st.markdown(f"""
    <div style="
    background:white;
    padding:20px;
    border-radius:16px;
    margin-bottom:18px;
    box-shadow:0 4px 12px rgba(0,0,0,0.06);
    border-left:8px solid #7C3AED;
    ">

    <h2 style="
    margin-bottom:8px;
    color:#4C1D95;
    ">
    Scenario Simulation
    </h2>

    <h1 style="
    font-size:42px;
    margin-bottom:0;
    color:#7C3AED;
    font-weight:800;
    ">
    {scenario_mode}
    </h1>

    <p style="
    font-size:18px;
    color:#475569;
    margin-top:12px;
    ">
    Smart-grid scenario simulation environment.
    </p>

    </div>
    """, unsafe_allow_html=True)

    show_market_kpis(trades)

    st.markdown("---")

    show_market_intelligence(row, trades)

    st.markdown("## Market Analytics")

    total_supply = 0
    total_demand = 0

    for i in range(1, NUM_USERS+1):

        net_val = (
            row[f"User{i}_Solar_kW"]
            + row.get(f"User{i}_Battery_Charge_kW", 0)
            - row[f"User{i}_Load_kW"]
        )

        if net_val > 0:
            total_supply += net_val
        else:
            total_demand += abs(net_val)

    market_stress = abs(total_supply - total_demand)

    market_anomalies = detect_market_anomalies(
        trades,
        total_supply,
        total_demand
    )

    renewable_ratio = (
        total_supply /
        (total_supply + total_demand + 1e-9)
    )

    if market_stress < 5:
        stress_label = "Stable"
        stress_color = "#059669"

    elif market_stress < 15:
        stress_label = "Moderate"
        stress_color = "#EA580C"

    else:
        stress_label = "High Risk"
        stress_color = "#DC2626"

    e1, e2, e3 = st.columns(3)

    e1.markdown(f"""
    <div style="
    background:white;
    padding:24px;
    border-radius:18px;
    box-shadow:0 4px 14px rgba(0,0,0,0.06);
    border-top:6px solid {stress_color};
    ">
    <h3 style="color:#64748B;">Market Stress</h3>
    <h1 style="color:{stress_color};">
    {stress_label}
    </h1>
    <p style="font-size:18px;">
    Imbalance: {market_stress:.2f} kWh
    </p>
    </div>
    """, unsafe_allow_html=True)

    e2.markdown(f"""
    <div style="
    background:white;
    padding:24px;
    border-radius:18px;
    box-shadow:0 4px 14px rgba(0,0,0,0.06);
    border-top:6px solid #2563EB;
    ">
    <h3 style="color:#64748B;">Renewable Penetration</h3>
    <h1 style="color:#2563EB;">
    {renewable_ratio*100:.1f}%
    </h1>
    <p style="font-size:18px;">
    Renewable energy contribution
    </p>
    </div>
    """, unsafe_allow_html=True)

    e3.markdown(f"""
    <div style="
    background:white;
    padding:24px;
    border-radius:18px;
    box-shadow:0 4px 14px rgba(0,0,0,0.06);
    border-top:6px solid #7C3AED;
    ">
    <h3 style="color:#64748B;">Market Liquidity</h3>
    <h1 style="color:#7C3AED;">
    {len(trades)}
    </h1>
    <p style="font-size:18px;">
    Active market transactions
    </p>
    </div>
    """, unsafe_allow_html=True)

    market_health = calculate_market_health(row, trades)

    st.markdown("## Live Market Health Index")

    if market_health >= 80:
        status = "Excellent"
        color = "#059669"

    elif market_health >= 60:
        status = "Stable"
        color = "#2563EB"

    elif market_health >= 40:
        status = "Moderate Risk"
        color = "#EA580C"

    else:
        status = "Critical"
        color = "#DC2626"

    st.markdown(f"""
    <div style="
    background:white;
    padding:30px;
    border-radius:20px;
    box-shadow:0 6px 18px rgba(0,0,0,0.08);
    border-left:10px solid {color};
    margin-bottom:20px;
    ">

    <h2 style="
    margin-bottom:10px;
    color:#0F172A;
    ">
    Market Health Index (MHI)
    </h2>

    <h1 style="
    font-size:64px;
    margin-bottom:0;
    color:{color};
    font-weight:800;
    ">
    {market_health}/100
    </h1>

    <h3 style="
    color:{color};
    margin-top:10px;
    ">
    {status}
    </h3>

    <p style="
    font-size:18px;
    color:#475569;
    margin-top:14px;
    ">
    Composite market intelligence indicator derived from:
    market balance,
    trading liquidity,
    and renewable penetration stability.
    </p>

    </div>
    """, unsafe_allow_html=True)

    grid_stats = calculate_grid_dependency(
        row,
        trades
    )

    risk_forecast = predict_market_risk(
        sim_data,
        hour
    )

    total_energy_traded = (
        trades["Energy (kWh)"].sum()
        if not trades.empty else 0
    )

    st.markdown("## Capital Efficiency Index")

    st.markdown(f"""
    <div style="
    background:white;
    padding:28px;
    border-radius:20px;
    box-shadow:0 6px 18px rgba(0,0,0,0.08);
    border-left:10px solid #059669;
    margin-bottom:20px;
    ">

    <h2 style="
    margin-bottom:10px;
    color:#0F172A;
    ">
    CEI Score
    </h2>

    <h1 style="
    font-size:60px;
    margin-bottom:0;
    color:#059669;
    font-weight:800;
    ">
    {cei:.1f}%
    </h1>

    <p style="
    font-size:18px;
    color:#475569;
    margin-top:14px;
    ">
    Represents annual economic return generated
    relative to total renewable energy investment.
    </p>

    </div>
    """, unsafe_allow_html=True)

    st.markdown("## Market Alerts")

    for anomaly in market_anomalies:

        if "No major" in anomaly:

            st.success(anomaly)

        elif (
            "spike" in anomaly
            or
            "Severe" in anomaly
        ):

            st.error(anomaly)

        else:

            st.warning(anomaly)

    
    with st.expander("Trade Details"):
        st.dataframe(trades, use_container_width=True)

    st.markdown("## Grid Independence Analysis")

    g1, g2, g3 = st.columns(3)

    g1.metric(
        "Grid Energy Required",
        f"{grid_stats['grid_energy']:.2f} kWh"
    )

    g2.metric(
        "Grid Dependency",
        f"{grid_stats['dependency_ratio']:.2f}%"
    )

    g3.metric(
        "Self Sufficiency",
        f"{grid_stats['self_sufficiency']:.2f}%"
    )

    if grid_stats['self_sufficiency'] > 80:
        st.success(
            "High renewable autonomy achieved."
        )

    elif grid_stats['self_sufficiency'] > 50:
        st.warning(
            "Moderate grid dependency detected."
        )

    else:
        st.error(
            "Strong dependence on utility grid."
        )


elif page == "Trading Network":

    st.header("Peer-to-Peer Energy Flow Network")

    st.subheader(f"Trading Network — Hour {hour}")

    if trades.empty:

        active_sellers = 0
        active_buyers = 0

    else:

        active_sellers = trades["Seller"].nunique()
        active_buyers = trades["Buyer"].nunique()

    col1, col2 = st.columns(2)

    col1.metric("Active Sellers", active_sellers)
    col2.metric("Active Buyers", active_buyers)

    show_trading_network(trades)

elif page == "Investment Analysis":

    st.header("Investment Performance")

    st.dataframe(payback_df, use_container_width=True)
