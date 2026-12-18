import streamlit as st
import requests
import yfinance as yf
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from datetime import datetime
from zoneinfo import ZoneInfo

st.set_page_config(page_title="Funded Signal Bot", layout="centered")
st.title("📊 Funded Signal App (Gold, Bitcoin & NAS100)")

API_KEY = "d284f89894e04c2f83ab2b878052abc5"

# Cache price data for 60 seconds
@st.cache_data(ttl=60)
def fetch_market_data(sym, tf):
    if sym == "NQ=F":
        yf_tf_map = {"5min": "5m", "15min": "15m", "1h": "60m", "4h": "1h"}
        yf_interval = yf_tf_map.get(tf, "15m")
        df_yf = yf.download("NQ=F", period="5d", interval=yf_interval, progress=False)
        if isinstance(df_yf.columns, pd.MultiIndex):
            df_yf.columns = df_yf.columns.get_level_values(0)
        return {"yf_df": df_yf}
    else:
        domain = ".".join(["api", "twelvedata", "com"])
        url = f"https://{domain}/time_series?symbol={sym}&interval={tf}&outputsize=120&timezone=Europe/London&apikey={API_KEY}"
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
        f"Prop firms often ban trading around red-folder news and spreads spike wildly—stay flat!"
    )

# Top Controls: Market Selector, Timeframe Selector & Manual Refresh
market_labels = {
    "XAU/USD": "🪙 Gold (XAU/USD)",
    "BTC/USD": "₿ Bitcoin (BTC/USD)",
    "NQ=F": "📈 NAS100 (NASDAQ Futures)",
}

top1, top2, top3 = st.columns([1.5, 1.1, 1])
with top1:
    market_choice = st.selectbox("Market", list(market_labels.keys()), format_func=lambda x: market_labels[x])
with top2:
    timeframe = st.selectbox("Timeframe", ["15min", "5min", "1h", "4h"], index=0)
with top3:
    st.write("")
    st.write("")
    if st.button("🔄 Refresh", use_container_width=True):
        fetch_market_data.clear()
        fetch_ff_news.clear()
        st.rerun()

# Contract multiplier: Gold 1 lot = 100 oz; Bitcoin & NAS100 1 lot = 1 unit
contract_size = 100.0 if market_choice == "XAU/USD" else 1.0

res = fetch_market_data(market_choice, timeframe)

if market_choice == "NQ=F":
    df = res.get("yf_df", pd.DataFrame()).copy()
    if df.empty:
        st.error("Could not load NASDAQ Futures feed right now. Tap Refresh in a few seconds.")
        st.stop()
    df = df.rename(columns={"Open": "open", "High": "high", "Low": "low", "Close": "close"})
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC").tz_convert("Europe/London")
    else:
        df.index = df.index.tz_convert("Europe/London")
    if timeframe == "4h":
        df = df.resample("4h").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    df = df.tail(120)

    # Auto-align CME NQ=F ($28,126.00) to Vest Markets NAS100-PERP ($28,123.75)
    nq_offset = st.number_input("NAS100 Spread Offset ($)", value=-2.25, step=0.25, format="%.2f")
    for col in ["open", "high", "low", "close"]:
        df[col] = df[col].astype(float) + nq_offset
else:
    if "values" not in res:
        st.error(f"Data error: {res.get('message', 'Check your API key or wait 1 minute for rate limit.')}")
        st.stop()
    df = pd.DataFrame(res["values"])
    df["datetime"] = pd.to_datetime(df["datetime"])
    df = df.sort_values("datetime").set_index("datetime")
    for col in ["open", "high", "low", "close"]:
        df[col] = df[col].astype(float)

# Calculate 13 & 21 EMA + ATR, then drop the first 14 warm-up rows so ATR is never NaN
df["EMA13"] = df["close"].ewm(span=13, adjust=False).mean()
df["EMA21"] = df["close"].ewm(span=21, adjust=False).mean()
df["TR"] = np.maximum(
    df["high"] - df["low"],
    np.maximum(abs(df["high"] - df["close"].shift(1)), abs(df["low"] - df["close"].shift(1))),
)
df["ATR"] = df["TR"].rolling(14).mean()
df = df.dropna(subset=["ATR"])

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

st.metric(f"Live {market_labels[market_choice]} ({timeframe})", f"${current_price:,.2f}")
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
        sl = round(entry - (1.5 * atr), 2)
        be = round(entry + (1.5 * atr), 2)
        tp = round(entry + (3.0 * atr), 2)

        hit_tp = not after_df.empty and after_df["high"].max() >= tp
        hit_sl = not after_df.empty and after_df["low"].min() <= sl
        hit_be = not after_df.empty and after_df["high"].max() >= be
        trend_intact = current_ema13 > current_ema21

        st.subheader(f"🟢 LAST SIGNAL: BUY (Triggered {sig_time})")
    else:
        sl = round(entry + (1.5 * atr), 2)
        be = round(entry - (1.5 * atr), 2)
        tp = round(entry - (3.0 * atr), 2)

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
        st.warning(f"🛡️ ACTION: Break-Even Triggered! Move your Stop Loss to Entry (${entry:,.2f}).")
    else:
        st.info("⏳ TRADE ACTIVE: Waiting for price to reach Break-Even or Take Profit.")

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Entry Price", f"${entry:,.2f}")
    col2.metric("Stop Loss (SL)", f"${sl:,.2f}")
    col3.metric("Set BE At", f"${be:,.2f}")
    col4.metric("Take Profit (TP)", f"${tp:,.2f}")

    # Smart Re-Entry & Next Signal Advisor
    st.divider()
    st.subheader("🎯 Re-Entry & Next Signal Advisor")

    pullback_target = round((current_ema13 + entry) / 2.0, 2)
    chase_buffer = 0.5 * atr
    ema_gap = abs(current_ema13 - current_ema21)

    if hit_tp or (hit_sl and not hit_be) or not trend_intact:
        next_dir = "SELL" if sig_type == "BUY" else "BUY"
        st.error(
            f"🚫 **DO NOT RE-ENTER:** This setup is over or trend momentum has broken. "
            f"**Next Signal Watch:** Watching for the next **{next_dir}** crossover (EMA 13 and EMA 21 are currently **${ema_gap:,.2f}** apart—a new signal triggers as soon as they cross on a closed candle)."
        )
    elif sig_type == "BUY":
        if current_price <= entry + chase_buffer and current_price > sl + (0.3 * atr):
            st.success(
                f"✅ **SAFE TO ENTER NOW (${current_price:,.2f}):** Price is still right in the Buy zone and the 13/21 EMA uptrend is intact. "
                f"Enter now with SL at **${sl:,.2f}** and TP at **${tp:,.2f}**."
            )
        elif current_price > entry + chase_buffer:
            reentry_price = pullback_target
            st.warning(
                f"⏳ **DO NOT CHASE — WAIT FOR PULLBACK TO ${reentry_price:,.2f}:** Price has already moved too far up. "
                f"**When to enter:** Set a Buy Limit or wait for price to dip back to **${reentry_price:,.2f}** (near the 13 EMA) while staying above SL (**${sl:,.2f}**)."
            )
        else:
            st.error(
                f"⚠️ **UNSAFE — TOO CLOSE TO STOP LOSS:** Price (${current_price:,.2f}) is dangerously close to SL (${sl:,.2f}). "
                f"**When to enter:** Wait for price to recover above **${entry:,.2f}** before entering."
            )
    else:  # SELL
        if current_price >= entry - chase_buffer and current_price < sl - (0.3 * atr):
            st.success(
                f"✅ **SAFE TO ENTER NOW (${current_price:,.2f}):** Price is still right in the Sell zone and the 13/21 EMA downtrend is intact. "
                f"Enter now with SL at **${sl:,.2f}** and TP at **${tp:,.2f}**."
            )
        elif current_price < entry - chase_buffer:
            reentry_price = pullback_target
            st.warning(
                f"⏳ **DO NOT CHASE — WAIT FOR PULLBACK TO ${reentry_price:,.2f}:** Price has already dropped too far. "
                f"**When to enter:** Set a Sell Limit or wait for price to bounce back up to **${reentry_price:,.2f}** (near the 13 EMA) while staying below SL (**${sl:,.2f}**)."
            )
        else:
            st.error(
                f"⚠️ **UNSAFE — TOO CLOSE TO STOP LOSS:** Price (${current_price:,.2f}) is dangerously close to SL (${sl:,.2f}). "
                f"**When to enter:** Wait for price to drop back below **${entry:,.2f}** before entering."
            )

    # Prop Firm / Funded Account Risk & Lot Size Guard
    st.divider()
    st.subheader("🛡️ Funded Account Risk & Lot Size Guard")

    f1, f2, f3 = st.columns(3)
    with f1:
        balance = st.number_input("Funded Balance ($)", min_value=100.0, value=10000.0, step=1000.0)
    with f2:
        daily_dd_pct = st.number_input("Max Daily Drawdown (%)", min_value=1.0, max_value=15.0, value=3.0, step=0.5)
    with f3:
        risk_pct = st.number_input("Risk Per Trade (%)", min_value=0.1, max_value=5.0, value=0.5, step=0.25)

    sl_distance = abs(entry - sl)
    tp_distance = abs(tp - entry)

    max_daily_loss = balance * (daily_dd_pct / 100.0)
    target_risk_dollars = balance * (risk_pct / 100.0)

    raw_lots = target_risk_dollars / (sl_distance * contract_size) if sl_distance > 0 else 0.01
    lot_size = max(0.01, round(raw_lots, 2))

    actual_loss = round(lot_size * sl_distance * contract_size, 2)
    actual_profit = round(lot_size * tp_distance * contract_size, 2)
    trades_to_breach = int(max_daily_loss // actual_loss) if actual_loss > 0 else 0
    pct_of_daily_dd = (actual_loss / max_daily_loss * 100.0) if max_daily_loss > 0 else 100.0

    m1, m2, m3 = st.columns(3)
    m1.metric("Safe Lot Size", f"{lot_size:.2f} lots")
    m2.metric("Trade Risk ($)", f"-${actual_loss:,.2f}", f"{pct_of_daily_dd:.0f}% of Daily Limit", delta_color="inverse")
    m3.metric("Target Profit ($)", f"+${actual_profit:,.2f}", f"+{(actual_profit/balance)*100:.2f}% Account")

    d1, d2 = st.columns(2)
    d1.metric("Max Daily Loss Limit", f"${max_daily_loss:,.2f}")
    d2.metric("Losses Before Daily Breach", f"{trades_to_breach} trades")

    if actual_loss >= max_daily_loss:
        st.error("🚨 DANGER: One Stop Loss at this lot size will breach your entire Daily Drawdown limit! Do NOT take this trade.")
    elif pct_of_daily_dd > 50:
        st.warning("⚠️ HIGH RISK: This single trade risks over 50% of your daily drawdown limit. Consider lowering your risk %.")
    else:
        st.success(f"✅ FUNDED SAFE: You can lose {trades_to_breach} trades in a row today before hitting your {daily_dd_pct}% daily drawdown limit.")

    # Consistency Rule Meter
    st.divider()
    st.subheader("📏 Consistency Rule Meter")

    c1, c2 = st.columns(2)
    with c1:
        consistency_pct = st.number_input("Consistency Rule (%)", min_value=5.0, max_value=100.0, value=20.0, step=5.0)
    with c2:
        target_profit_pct = st.number_input("Challenge / Payout Target (%)", min_value=1.0, max_value=50.0, value=5.0, step=1.0)

    total_target_dollars = balance * (target_profit_pct / 100.0)
    max_single_day_profit = total_target_dollars * (consistency_pct / 100.0)
    min_winning_days = int(np.ceil(100.0 / consistency_pct))

    cap_usage = min(1.0, actual_profit / max_single_day_profit) if max_single_day_profit > 0 else 1.0
    st.progress(cap_usage, text=f"This Trade's TP uses {(actual_profit / max_single_day_profit)*100:.0f}% of your ${max_single_day_profit:,.2f} daily profit cap")

    cm1, cm2, cm3 = st.columns(3)
    cm1.metric("Target Profit Goal", f"${total_target_dollars:,.2f}")
    cm2.metric(f"Max Profit/Day ({consistency_pct:.0f}%)", f"${max_single_day_profit:,.2f}")
    cm3.metric("Min Winning Days", f"{min_winning_days} days")

    if actual_profit > max_single_day_profit:
        safe_move = max_single_day_profit / (lot_size * contract_size)
        capped_tp = round(entry + safe_move, 2) if sig_type == "BUY" else round(entry - safe_move, 2)
        capped_lots = max(0.01, round(max_single_day_profit / (tp_distance * contract_size), 2))
        st.warning(
            f"⚠️ **CONSISTENCY CAP ALERT:** Full TP (+${actual_profit:,.2f}) exceeds your ${max_single_day_profit:,.2f} single-day limit! "
            f"**What to do:** Either close early / set Take Profit at **${capped_tp:,.2f}**, OR lower your lot size to **{capped_lots:.2f} lots**."
        )
    else:
        st.success(
            f"✅ **CONSISTENCY SAFE:** Full TP (+${actual_profit:,.2f}) stays under your ${max_single_day_profit:,.2f} limit. "
            f"**What to do:** Hold to full TP, then stop trading for the day if you hit it!"
        )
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
        name=f"{market_labels[market_choice]} ({timeframe})",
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
