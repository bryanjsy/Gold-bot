import streamlit as st
import requests
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from datetime import datetime
from zoneinfo import ZoneInfo

st.set_page_config(page_title="Vest Markets Funded Signal Bot", layout="centered")
st.title("📊 Vest Markets Funded Signal App")

API_KEY = "d284f89894e04c2f83ab2b878052abc5"

# Cache price data for 60 seconds
@st.cache_data(ttl=60)
def fetch_market_data(sym, tf):
    domain = ".".join(["api", "twelvedata", "com"])
    url = f"https://{domain}/time_series?symbol={sym}&interval={tf}&outputsize=100&timezone=Europe/London&apikey={API_KEY}"
    return requests.get(url).json()

# Cache Forex Factory This Week + Next Week Calendar JSON for 15 minutes
@st.cache_data(ttl=900)
def fetch_ff_news():
    ff_host = ".".join(["nfs", "faireconomy", "media"])
    events = []
    for file_name in ["ff_calendar_thisweek.json", "ff_calendar_nextweek.json"]:
        url = f"https://{ff_host}/{file_name}"
        try:
            res = requests.get(url, timeout=10)
            if res.status_code == 200 and isinstance(res.json(), list):
                events.extend(res.json())
        except Exception:
            continue
    return events

# --- FOREX FACTORY UPCOMING RED FOLDER RADAR (USD HIGH IMPACT) ---
news_data = fetch_ff_news()
uk_tz = ZoneInfo("Europe/London")
now_uk = datetime.now(uk_tz)

upcoming_red_events = []
active_danger_event = None
seen_keys = set()

for item in news_data:
    if item.get("country") == "USD" and item.get("impact") == "High":
        try:
            dt_event = datetime.fromisoformat(item["date"]).astimezone(uk_tz)
            diff_mins = (dt_event - now_uk).total_seconds() / 60.0
            unique_key = (item.get("title"), dt_event.isoformat())

            if diff_mins >= -30 and unique_key not in seen_keys:
                seen_keys.add(unique_key)
                if diff_mins <= 30:
                    countdown = "🚨 LIVE / IMMINENT"
                elif diff_mins < 60:
                    countdown = f"In {int(round(diff_mins))}m"
                elif diff_mins < 1440:
                    hrs = int(diff_mins // 60)
                    mins = int(diff_mins % 60)
                    countdown = f"In {hrs}h {mins}m"
                else:
                    days = int(diff_mins // 1440)
                    hrs = int((diff_mins % 1440) // 60)
                    countdown = f"In {days}d {hrs}h"

                upcoming_red_events.append({
                    "Time (UK)": dt_event.strftime("%a %b %d, %H:%M"),
                    "Countdown": countdown,
                    "Event": item.get("title", "USD High Impact"),
                    "Forecast": item.get("forecast") or "—",
                    "Previous": item.get("previous") or "—",
                    "dt": dt_event,
                })

                if -30 <= diff_mins <= 30:
                    active_danger_event = (item.get("title"), dt_event.strftime("%H:%M UK"), int(round(diff_mins)))
        except Exception:
            continue

upcoming_red_events.sort(key=lambda x: x["dt"])

if active_danger_event:
    ev_name, ev_time, mins = active_danger_event
    timing_txt = f"in {mins} mins" if mins > 0 else f"{abs(mins)} mins ago"
    st.error(
        f"🚨 **RED FOLDER NEWS DANGER ({ev_time} · {timing_txt}):** **{ev_name} (USD)**! "
        f"Vest drops leverage to 3x–5x around major news—stay flat!"
    )

# Top Controls: Vest Markets Selector, Timeframe & Manual Refresh
market_labels = {
    "NDX": "📈 NAS100-PERP (NDX)",
    "XAU/USD": "🪙 GOLD-PERP (XAU/USD)",
    "BTC/USD": "₿ BTC-PERP (BTC/USD)",
}

top1, top2, top3 = st.columns([1.6, 1.1, 0.9])
with top1:
    market_choice = st.selectbox("Vest Market", list(market_labels.keys()), format_func=lambda x: market_labels[x])
with top2:
    timeframe = st.selectbox("Timeframe", ["15min", "5min", "1h", "4h"], index=0)
with top3:
    st.write("")
    st.write("")
    if st.button("🔄 Refresh", use_container_width=True):
        fetch_market_data.clear()
        fetch_ff_news.clear()
        st.rerun()

# Price decimals & MT5 standard lot multipliers
decimals = 2
lot_multipliers = {
    "NDX": 1.0,
    "XAU/USD": 100.0,
    "BTC/USD": 1.0,
}
contract_size = lot_multipliers[market_choice]

res = fetch_market_data(market_choice, timeframe)

if "values" not in res:
    st.error(f"Data error: {res.get('message', 'Check your API key or wait 1 minute for rate limit.')}")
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
current_ema13 = float(df.iloc[-1]["EMA13"])
current_ema21 = float(df.iloc[-1]["EMA21"])

st.metric(f"Live {market_labels[market_choice]} ({timeframe})", f"${current_price:,.{decimals}f}")
st.divider()

entry = sl = be = tp = reentry_price = None

if not signals.empty:
    last_sig = signals.iloc[-1]
    sig_type = last_sig["Signal"]
    sig_time = last_sig.name.strftime("%b %d, %H:%M UK")
    entry = float(last_sig["close"])
    atr = float(last_sig["ATR"])

    after_df = df.loc[last_sig.name :].iloc[1:]

    if sig_type == "BUY":
        sl = round(entry - (1.5 * atr), decimals)
        be = round(entry + (1.5 * atr), decimals)
        tp = round(entry + (3.0 * atr), decimals)

        hit_tp = not after_df.empty and after_df["high"].max() >= tp
        hit_sl = not after_df.empty and after_df["low"].min() <= sl
        hit_be = not after_df.empty and after_df["high"].max() >= be
        trend_intact = current_ema13 > current_ema21

        st.subheader(f"🟢 LAST SIGNAL: BUY (Triggered {sig_time})")
    else:
        sl = round(entry + (1.5 * atr), decimals)
        be = round(entry - (1.5 * atr), decimals)
        tp = round(entry - (3.0 * atr), decimals)

        hit_tp = not after_df.empty and after_df["low"].min() <= tp
        hit_sl = not after_df.empty and after_df["high"].max() >= sl
        hit_be = not after_df.empty and after_df["low"].min() <= be
        trend_intact = current_ema13 < current_ema21

        st.subheader(f"🔴 LAST SIGNAL: SELL (Triggered {sig_time})")

    if hit_tp:
        st.success("✅ TRADE COMPLETED: Take Profit (TP) was hit! Wait for the next crossover.")
    elif hit_sl and not hit_be:
        st.error("❌ TRADE CLOSED: Stop Loss (SL) was hit. Wait for the next crossover.")
    elif hit_be:
        st.warning(f"🛡️ ACTION: Break-Even Triggered! Move your Stop Loss to Entry (${entry:,.{decimals}f}).")
    else:
        st.info("⏳ TRADE ACTIVE: Waiting for price to reach Break-Even or Take Profit.")

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Entry Price", f"${entry:,.{decimals}f}")
    col2.metric("Stop Loss (SL)", f"${sl:,.{decimals}f}")
    col3.metric("Set BE At", f"${be:,.{decimals}f}")
    col4.metric("Take Profit (TP)", f"${tp:,.{decimals}f}")

    # Smart Re-Entry & Next Signal Advisor
    st.divider()
    st.subheader("🎯 Re-Entry & Next Signal Advisor")

    pullback_target = round((current_ema13 + entry) / 2.0, decimals)
    chase_buffer = 0.5 * atr
    ema_gap = abs(current_ema13 - current_ema21)

    if hit_tp or (hit_sl and not hit_be) or not trend_intact:
        next_dir = "SELL" if sig_type == "BUY" else "BUY"
        st.error(
            f"🚫 **DO NOT RE-ENTER:** This setup is over or trend momentum has broken. "
            f"**Next Signal Watch:** Watching for the next **{next_dir}** crossover (EMA 13 and EMA 21 are currently **${ema_gap:,.{decimals}f}** apart—a new signal triggers as soon as they cross on a closed candle)."
        )
    elif sig_type == "BUY":
        if current_price <= entry + chase_buffer and current_price > sl + (0.3 * atr):
            st.success(
                f"✅ **SAFE TO ENTER NOW (${current_price:,.{decimals}f}):** Price is still right in the Buy zone and the 13/21 EMA uptrend is intact. "
                f"Enter now with SL at **${sl:,.{decimals}f}** and TP at **${tp:,.{decimals}f}**."
            )
        elif current_price > entry + chase_buffer:
            reentry_price = pullback_target
            st.warning(
                f"⏳ **DO NOT CHASE — WAIT FOR PULLBACK TO ${reentry_price:,.{decimals}f}:** Price has already moved too far up. "
                f"**When to enter:** Set a Buy Limit (0% Maker Fee on Vest!) at **${reentry_price:,.{decimals}f}** while staying above SL (**${sl:,.{decimals}f}**)."
            )
        else:
            st.error(
                f"⚠️ **UNSAFE — TOO CLOSE TO STOP LOSS:** Price (${current_price:,.{decimals}f}) is dangerously close to SL (${sl:,.{decimals}f}). "
                f"**When to enter:** Wait for price to recover above **${entry:,.{decimals}f}** before entering."
            )
    else:  # SELL
        if current_price >= entry - chase_buffer and current_price < sl - (0.3 * atr):
            st.success(
                f"✅ **SAFE TO ENTER NOW (${current_price:,.{decimals}f}):** Price is still right in the Sell zone and the 13/21 EMA downtrend is intact. "
                f"Enter now with SL at **${sl:,.{decimals}f}** and TP at **${tp:,.{decimals}f}**."
            )
        elif current_price < entry - chase_buffer:
            reentry_price = pullback_target
            st.warning(
                f"⏳ **DO NOT CHASE — WAIT FOR PULLBACK TO ${reentry_price:,.{decimals}f}:** Price has already dropped too far. "
                f"**When to enter:** Set a Sell Limit (0% Maker Fee on Vest!) at **${reentry_price:,.{decimals}f}** while staying below SL (**${sl:,.{decimals}f}**)."
            )
        else:
            st.error(
                f"⚠️ **UNSAFE — TOO CLOSE TO STOP LOSS:** Price (${current_price:,.{decimals}f}) is dangerously close to SL (${sl:,.{decimals}f}). "
                f"**When to enter:** Wait for price to drop back below **${entry:,.{decimals}f}** before entering."
            )

    # Vest Markets & Funded Account Position Size Guard
    st.divider()
    st.subheader("🛡️ Vest Markets Position & Drawdown Guard")

    f1, f2, f3 = st.columns(3)
    with f1:
        balance = st.number_input("Funded Balance ($)", min_value=100.0, value=10000.0, step=1000.0)
    with f2:
        max_dd_pct = st.number_input("Max Drawdown Left (%)", min_value=1.0, max_value=15.0, value=6.0, step=0.5)
    with f3:
        risk_pct = st.number_input("Risk Per Trade (%)", min_value=0.1, max_value=5.0, value=0.5, step=0.25)

    sl_distance = abs(entry - sl)
    tp_distance = abs(tp - entry)

    max_dd_dollars = balance * (max_dd_pct / 100.0)
    target_risk_dollars = balance * (risk_pct / 100.0)

    # Exact Vest Markets Units & Notional USD Size
    vest_units = round(target_risk_dollars / sl_distance, 4) if sl_distance > 0 else 0.01
    vest_notional_usd = round(vest_units * current_price, 2)

    # Equivalent MT5 Lot Size
    raw_lots = target_risk_dollars / (sl_distance * contract_size) if sl_distance > 0 else 0.01
    lot_size = max(0.01, round(raw_lots, 2))

    actual_loss = round(vest_units * sl_distance, 2)
    actual_profit = round(vest_units * tp_distance, 2)
    trades_to_breach = int(max_dd_dollars // actual_loss) if actual_loss > 0 else 0

    m1, m2, m3 = st.columns(3)
    m1.metric("Vest Size (Units)", f"{vest_units:,.4f}", f"${vest_notional_usd:,.2f} Notional")
    m2.metric("Trade Risk ($)", f"-${actual_loss:,.2f}", f"MT5 Eq: {lot_size:.2f} lots", delta_color="inverse")
    m3.metric("Target Profit ($)", f"+${actual_profit:,.2f}", f"+{(actual_profit/balance)*100:.2f}% Account")

    d1, d2 = st.columns(2)
    d1.metric("Max Drawdown Buffer", f"${max_dd_dollars:,.2f}")
    d2.metric("Consecutive Losses Left", f"{trades_to_breach} trades")

    if actual_loss >= max_dd_dollars:
        st.error("🚨 DANGER: One Stop Loss at this size will wipe out your remaining Max Drawdown! Do NOT take this trade.")
    else:
        st.success(f"✅ VEST SAFE: Enter **{vest_units:,.4f} units** (**${vest_notional_usd:,.2f}** USD size) on Vest. You have **{trades_to_breach}** losses of buffer before hitting your {max_dd_pct}% drawdown limit.")

    # Optional Consistency Rule Meter (For Prop Firms That Require It)
    with st.expander("📏 Optional: Consistency Rule Meter (Open if Your Account Has One)", expanded=False):
        c1, c2 = st.columns(2)
        with c1:
            consistency_pct = st.number_input("Consistency Rule (%)", min_value=5.0, max_value=100.0, value=20.0, step=5.0)
        with c2:
            target_profit_pct = st.number_input("Profit Target (%)", min_value=1.0, max_value=50.0, value=8.0, step=1.0)

        total_target_dollars = balance * (target_profit_pct / 100.0)
        max_single_day_profit = total_target_dollars * (consistency_pct / 100.0)

        cap_usage = min(1.0, actual_profit / max_single_day_profit) if max_single_day_profit > 0 else 1.0
        st.progress(cap_usage, text=f"TP uses {(actual_profit / max_single_day_profit)*100:.0f}% of a ${max_single_day_profit:,.2f} daily cap")

        if actual_profit > max_single_day_profit:
            safe_move = max_single_day_profit / vest_units if vest_units > 0 else 0
            capped_tp = round(entry + safe_move, decimals) if sig_type == "BUY" else round(entry - safe_move, decimals)
            st.warning(f"⚠️ Exceeds a {consistency_pct:.0f}% cap (${max_single_day_profit:,.2f}). Set early TP at **${capped_tp:,.{decimals}f}** if your rules enforce consistency.")
        else:
            st.success(f"✅ Stays safely under a {consistency_pct:.0f}% consistency cap (${max_single_day_profit:,.2f}).")
else:
    st.info(f"No 13/21 EMA crossover found in the last 100 candles on {market_labels[market_choice]} ({timeframe}).")

# --- UPCOMING FOREX FACTORY RED FOLDER TABLE ---
st.divider()
st.subheader("📰 Upcoming Forex Factory Red Folder News (USD)")
if upcoming_red_events:
    news_df = pd.DataFrame(upcoming_red_events)[["Time (UK)", "Countdown", "Event", "Forecast", "Previous"]]
    st.dataframe(news_df, use_container_width=True, hide_index=True)
else:
    st.info("No upcoming Red Folder (High Impact) USD events published yet—Forex Factory posts next week's schedule over the weekend.")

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
        name=f"{market_choice} ({timeframe})",
    )
)

fig.add_trace(go.Scatter(x=chart_df.index, y=chart_df["EMA13"], line=dict(color="#00b4d8", width=1.5), name="EMA 13"))
fig.add_trace(go.Scatter(x=chart_df.index, y=chart_df["EMA21"], line=dict(color="#ff9f1c", width=1.5), name="EMA 21"))

if entry is not None:
    fig.add_hline(y=entry, line_dash="solid", line_color="white", annotation_text="Entry", annotation_position="top left")
    fig.add_hline(y=sl, line_dash="dash", line_color="#ff4d4d", annotation_text="Stop Loss", annotation_position="bottom left")
    fig.add_hline(y=be, line_dash="dot", line_color="#ffd166", annotation_text="Break-Even", annotation_position="top right")
    fig.add_hline(y=tp, line_dash="dash", line_color="#06d6a0", annotation_text="Take Profit", annotation_position="top left")
    if reentry_price is not None:
        fig.add_hline(y=reentry_price, line_dash="dashdot", line_color="#a855f7", annotation_text="Pullback Re-Entry", annotation_position="bottom right")

fig.update_layout(
    xaxis_rangeslider_visible=False,
    height=450,
    margin=dict(l=10, r=10, t=30, b=10),
    template="plotly_dark",
)

st.plotly_chart(fig, use_container_width=True)
