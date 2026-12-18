import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import plotly.graph_objects as go

st.set_page_config(page_title="XAUUSD Signal Bot", layout="centered")
st.title("🪙 Gold (XAUUSD) 15m Signal App")

if st.button("🔄 Refresh Live Price"):
    st.rerun()

# Fetch live Gold futures data (GC=F)
df = yf.download("GC=F", period="5d", interval="15m", progress=False)
if isinstance(df.columns, pd.MultiIndex):
    df.columns = df.columns.get_level_values(0)

# Calculate 13 & 21 EMA + ATR
df['EMA13'] = df['Close'].ewm(span=13, adjust=False).mean()
df['EMA21'] = df['Close'].ewm(span=21, adjust=False).mean()
df['TR'] = np.maximum(df['High'] - df['Low'], 
                      np.maximum(abs(df['High'] - df['Close'].shift(1)), 
                                 abs(df['Low'] - df['Close'].shift(1))))
df['ATR'] = df['TR'].rolling(14).mean()

# Find the most recent closed crossover signal
closed_df = df.iloc[:-1].copy()
closed_df['Signal'] = np.where((closed_df['EMA13'].shift(1) <= closed_df['EMA21'].shift(1)) & (closed_df['EMA13'] > closed_df['EMA21']), 'BUY',
                      np.where((closed_df['EMA13'].shift(1) >= closed_df['EMA21'].shift(1)) & (closed_df['EMA13'] < closed_df['EMA21']), 'SELL', None))

signals = closed_df.dropna(subset=['Signal'])
current_price = float(df.iloc[-1]['Close'])

st.metric("Live Gold Price (GC=F)", f"${current_price:,.2f}")
st.divider()

entry = sl = be = tp = None

if not signals.empty:
    last_sig = signals.iloc[-1]
    sig_type = last_sig['Signal']
    sig_time = last_sig.name.strftime('%b %d, %H:%M UTC')
    entry = float(last_sig['Close'])
    atr = float(last_sig['ATR'])
    
    after_df = df.loc[last_sig.name:].iloc[1:]
    
    if sig_type == 'BUY':
        sl = round(entry - (1.5 * atr), 2)
        be = round(entry + (1.5 * atr), 2)
        tp = round(entry + (3.0 * atr), 2)
        
        hit_tp = not after_df.empty and after_df['High'].max() >= tp
        hit_sl = not after_df.empty and after_df['Low'].min() <= sl
        hit_be = not after_df.empty and after_df['High'].max() >= be
        
        st.subheader(f"🟢 LAST SIGNAL: BUY (Triggered {sig_time})")
    else:
        sl = round(entry + (1.5 * atr), 2)
        be = round(entry - (1.5 * atr), 2)
        tp = round(entry - (3.0 * atr), 2)
        
        hit_tp = not after_df.empty and after_df['Low'].min() <= tp
        hit_sl = not after_df.empty and after_df['High'].max() >= sl
        hit_be = not after_df.empty and after_df['Low'].min() <= be
        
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
    st.info("No 13/21 EMA crossover found in the last 5 days.")

# Build Live Candlestick Chart (Last 60 Candles)
chart_df = df.tail(60)
fig = go.Figure()

fig.add_trace(go.Candlestick(
    x=chart_df.index,
    open=chart_df['Open'],
    high=chart_df['High'],
    low=chart_df['Low'],
    close=chart_df['Close'],
    name="Gold (15m)"
))

fig.add_trace(go.Scatter(x=chart_df.index, y=chart_df['EMA13'], line=dict(color='#00b4d8', width=1.5), name='EMA 13'))
fig.add_trace(go.Scatter(x=chart_df.index, y=chart_df['EMA21'], line=dict(color='#ff9f1c', width=1.5), name='EMA 21'))

# Draw Entry, SL, BE, and TP horizontal lines
if entry is not None:
    fig.add_hline(y=entry, line_dash="solid", line_color="white", annotation_text="Entry", annotation_position="top left")
    fig.add_hline(y=sl, line_dash="dash", line_color="#ff4d4d", annotation_text="Stop Loss", annotation_position="bottom left")
    fig.add_hline(y=be, line_dash="dot", line_color="#ffd166", annotation_text="Break-Even", annotation_position="top right")
    fig.add_hline(y=tp, line_dash="dash", line_color="#06d6a0", annotation_text="Take Profit", annotation_position="top left")

fig.update_layout(
    xaxis_rangeslider_visible=False,
    height=450,
    margin=dict(l=10, r=10, t=30, b=10),
    template="plotly_dark"
)

st.plotly_chart(fig, use_container_width=True)
