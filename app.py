import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np

st.set_page_config(page_title="XAUUSD Signal Bot", layout="centered")
st.title("🪙 Gold (XAUUSD) 15m Signal App")

if st.button("🔄 Refresh Live Price"):
    st.rerun()

# Fetch live Gold futures data (GC=F) as proxy for XAUUSD
df = yf.download("GC=F", period="5d", interval="15m", progress=False)
if isinstance(df.columns, pd.MultiIndex):
    df.columns = df.columns.get_level_values(0)

# Calculate 13 & 21 EMA + ATR for Stop Loss/Take Profit
df['EMA13'] = df['Close'].ewm(span=13, adjust=False).mean()
df['EMA21'] = df['Close'].ewm(span=21, adjust=False).mean()
df['TR'] = np.maximum(df['High'] - df['Low'], 
                      np.maximum(abs(df['High'] - df['Close'].shift(1)), 
                                 abs(df['Low'] - df['Close'].shift(1))))
df['ATR'] = df['TR'].rolling(14).mean()

last = df.iloc[-2]  # Last closed candle
prev = df.iloc[-3]
current_price = float(df.iloc[-1]['Close'])
atr = float(last['ATR'])

# Check Crossover Signal
signal = "WAIT — No Setup"
entry = sl = tp = be = 0.0

if prev['EMA13'] <= prev['EMA21'] and last['EMA13'] > last['EMA21']:
    signal = "🟢 BUY SIGNAL TRIGGERED"
    entry = float(last['Close'])
    sl = round(entry - (1.5 * atr), 2)
    tp = round(entry + (3.0 * atr), 2)
    be = round(entry + (1.5 * atr), 2)
elif prev['EMA13'] >= prev['EMA21'] and last['EMA13'] < last['EMA21']:
    signal = "🔴 SELL SIGNAL TRIGGERED"
    entry = float(last['Close'])
    sl = round(entry + (1.5 * atr), 2)
    tp = round(entry - (3.0 * atr), 2)
    be = round(entry - (1.5 * atr), 2)

st.subheader(f"Status: {signal}")
st.metric("Live Gold Price", f"${current_price:,.2f}")

if entry > 0:
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Entry", f"${entry:,.2f}")
    col2.metric("Stop Loss", f"${sl:,.2f}")
    col3.metric("Set BE At", f"${be:,.2f}")
    col4.metric("Take Profit", f"${tp:,.2f}")
else:
    st.info("Scanning 13/21 EMA crossovers on the 15m chart. Tap Refresh to check the latest candle.")
