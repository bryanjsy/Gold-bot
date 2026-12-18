import streamlit as st
import requests
import pandas as pd
import numpy as np
import plotly.graph_objects as go

st.set_page_config(page_title="XAUUSD Signal Bot", layout="centered")
st.title("🪙 Spot Gold (XAU/USD) 15m Signal App")

API_KEY = "d284f89894e04c2f83ab2b878052abc5"

if st.button("🔄 Refresh Live Price"):
    st.rerun()

# Fetch live Spot Gold (XAU/USD) 15m candles from Twelve Data
domain = ".".join(["api", "twelvedata", "com"])
url = f"https://{domain}/time_series?symbol=XAU/USD&interval=15min&outputsize=100&apikey={API_KEY}"
res = requests.get(url).json()

if "values" not in res:
    st.error(f"Data error: {res.get('message', 'Check your API key in app.py')}")
    st.stop()

df = pd.DataFrame(res["values"])
df["datetime"] = pd.to_datetime(df["datetime"])
df = df.sort_values("datetime").set_index("datetime")
for col in ["open", "high", "low", "close"]:
    df[col] = df[col].astype(float)

# Calculate 13 & 21 EMA + ATR
df["EMA13"] = df["close"].ewm(span=13, adjust=False).mean()
df["EMA21"] = df["close"].ewm(span=21, adjust=False).mean()
df["TR"] = np.maximum(
    df["high"] - df["low"],
    np.maximum(abs(df["high"] - df["close"].shift(1)), abs(df["low"] - df["close"].shift(1))),
)
df["ATR"] = df["TR"].rolling(14).mean()

# Find the most recent closed crossover signal
closed_df = df.iloc[:-1].copy()
closed_df["Signal"] = np.where(
    (closed_df["EMA13"].shift(1) <= closed_df["EMA21"].shift(1)) & (closed_df["EMA13"] > closed_df["EMA21"]),
    "BUY",
    np.where(
        (closed_df["EMA13"].shift(1) >= closed_df["EMA21"].shift(1)) & (closed_df["EMA13"] < closed_df["EMA21"]),
        "SELL",
        None,
    ),
)

signals = closed_df.dropna(subset=["Signal"])
current_price = float(df.iloc[-1]["close"])

st.metric("Live Spot Gold (XAU/USD)", f"${current_price:,.2f}")
st.divider()

entry = sl = be = tp = None

if not signals.empty:
    last_sig = signals.iloc[-1]
    sig_type = last_sig["Signal"]
    sig_time = last_sig.name.strftime("%b %d, %H:%M UTC")
    entry = float(last_sig["close"])
    atr = float(last_sig["ATR"])

    after_df = df.loc[last_sig.name :].iloc[1:]

    if sig_type == "BUY":
        sl = round(entry - (1.5 * atr), 2)
        be = round(entry + (1.5 * atr), 2)
        tp = round(entry + (3.0 * atr), 2)

        hit_tp = not after_df.empty and after_df["high"].max() >= tp
        hit_sl = not after_df.empty and after_df["low"].min() <= sl
        hit_be = not after_df.empty and after_df["high"].max() >= be

        st.subheader(f"🟢 LAST SIGNAL: BUY (Triggered {sig_time})")
    else:
        sl = round(entry + (1.5 * atr), 2)
        be = round(entry - (1.5 * atr), 2)
        tp = round(entry - (3.0 * atr), 2)

        hit_tp = not after_df.empty and after_df["low"].min() <= tp
        hit_sl = not after_df.empty and after_df["high"].max() >= sl
        hit_be = not after_df.empty and after_df["low"].min() <= be

        st.subheader(f"🔴 LAST SIGNAL: SELL (Triggered {sig_time})")

    if hit_tp:
        st.success("✅ TRADE COMPLETED: Take Profit (TP) was hit! Wait for the next crossover.")
    elif hit_sl and not hit_be:
        st.error("❌ TRADE CLOSED: Stop Loss (SL) was hit. Wait for the next crossover.")
    elif hit_be:
        st.warning(f"🛡️ ACTION: Break-Even Triggered! Move your Stop Loss to Entry (${entry:,.2f}).")
    else:
        st.info("⏳ TRADE ACTIVE: Waiting for price to reach Break-Even or Take Profit.")

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Entry Price", f"${entry:,.2f}")
    col2.metric("Stop Loss (SL)", f"${sl:,.2f}")
    col3.metric("Set BE At", f"${be:,.2f}")
    col4.metric("Take Profit (TP)", f"${tp:,.2f}")
else:
    st.info("No 13/21 EMA crossover found in the last 100 candles.")

# Build Live Candlestick Chart (Last 60 Candles)
chart_df = df.tail(60)
fig = go.Figure()

fig.add_trace(
    go.Candlestick(
        x=chart_df.index,
        open=chart_df["open"],
        high=chart_df["high"],
        low=chart_df["low"],
        close=chart_df["close"],
        name="XAU/USD (15m)",
    )
)

fig.add_trace(go.Scatter(x=chart_df.index, y=chart_df["EMA13"], line=dict(color="#00b4d8", width=1.5), name="EMA 13"))
fig.add_trace(go.Scatter(x=chart_df.index, y=chart_df["EMA21"], line=dict(color="#ff9f1c", width=1.5), name="EMA 21"))

if entry is not None:
    fig.add_hline(y=entry, line_dash="solid", line_color="white", annotation_text="Entry", annotation_position="top left")
    fig.add_hline(y=sl, line_dash="dash", line_color="#ff4d4d", annotation_text="Stop Loss", annotation_position="bottom left")
    fig.add_hline(y=be, line_dash="dot", line_color="#ffd166", annotation_text="Break-Even", annotation_position="top right")
    fig.add_hline(y=tp, line_dash="dash", line_color="#06d6a0", annotation_text="Take Profit", annotation_position="top left")

fig.update_layout(
    xaxis_rangeslider_visible=False,
    height=450,
    margin=dict(l=10, r=10, t=30, b=10),
    template="plotly_dark",
)

st.plotly_chart(fig, use_container_width=True)
