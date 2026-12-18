import streamlit as st
import streamlit.components.v1 as components
import numpy as np

st.set_page_config(page_title="XAUUSD Funded Dashboard", layout="wide")
st.title("🪙 Spot Gold (XAU/USD) Funded Trading Dashboard")

# Two-column layout: Live TradingView Spot XAUUSD Chart on Left, Funded Calculator on Right
left_col, right_col = st.columns([1.4, 1])

with left_col:
    st.subheader("📈 Live Spot Gold (OANDA:XAUUSD)")
    tf_choice = st.selectbox("Select Chart Timeframe", ["15", "5", "60", "240"], format_func=lambda x: {"15": "15 Minutes", "5": "5 Minutes", "60": "1 Hour", "240": "4 Hours"}[x])

    # Official TradingView Live Spot XAUUSD Widget (Free, Unlimited, No API Key)
    tv_html = f"""
    <div class="tradingview-widget-container" style="height:560px;width:100%;">
      <div id="tradingview_xauusd" style="height:560px;width:100%;"></div>
      <script type="text/javascript" src="https://tradingview.com"></script>
      <script type="text/javascript">
      new TradingView.widget({{
        "autosize": true,
        "symbol": "OANDA:XAUUSD",
        "interval": "{tf_choice}",
        "timezone": "Etc/UTC",
        "theme": "dark",
        "style": "1",
        "locale": "en",
        "enable_publishing": false,
        "hide_top_toolbar": false,
        "save_image": false,
        "studies": [
          "MASimple@tv-basicstudies",
          "MAExp@tv-basicstudies"
        ],
        "container_id": "tradingview_xauusd"
      }});
      </script>
    </div>
    """
    components.html(tv_html, height=570)
    st.caption("💡 Tip: Use the chart's ruler or crosshair to read your Entry & Stop Loss prices, then plug them into the calculator on the right.")

with right_col:
    st.subheader("🎯 Trade Setup & Re-Entry Check")
    t1, t2, t3 = st.columns(3)
    with t1:
        direction = st.selectbox("Direction", ["BUY", "SELL"])
    with t2:
        entry = st.number_input("Entry Price ($)", min_value=100.0, value=3655.00, step=0.50, format="%.2f")
    with t3:
        sl = st.number_input("Stop Loss ($)", min_value=100.0, value=3644.00, step=0.50, format="%.2f")

    sl_distance = abs(entry - sl)

    if sl_distance == 0:
        st.error("Entry Price and Stop Loss cannot be the same.")
        st.stop()

    # Automatic Break-Even (1:1) & Take Profit (1:2) Calculation
    if direction == "BUY":
        be = round(entry + sl_distance, 2)
        tp = round(entry + (2.0 * sl_distance), 2)
    else:
        be = round(entry - sl_distance, 2)
        tp = round(entry - (2.0 * sl_distance), 2)

    p1, p2, p3 = st.columns(3)
    p1.metric("SL Distance", f"${sl_distance:.2f}")
    p2.metric("Set BE At (1:1)", f"${be:,.2f}")
    p3.metric("Take Profit (1:2)", f"${tp:,.2f}")

    # Funded Account Risk & Lot Size Guard
    st.divider()
    st.subheader("🛡️ Funded Account Risk Guard")

    f1, f2, f3 = st.columns(3)
    with f1:
        balance = st.number_input("Funded Balance ($)", min_value=100.0, value=10000.0, step=1000.0)
    with f2:
        daily_dd_pct = st.number_input("Max Daily DD (%)", min_value=1.0, max_value=15.0, value=3.0, step=0.5)
    with f3:
        risk_pct = st.number_input("Risk Per Trade (%)", min_value=0.1, max_value=5.0, value=0.5, step=0.25)

    max_daily_loss = balance * (daily_dd_pct / 100.0)
    target_risk_dollars = balance * (risk_pct / 100.0)

    # Standard XAUUSD: 1.00 lot = 100 oz ($100 per $1 move)
    raw_lots = target_risk_dollars / (sl_distance * 100.0)
    lot_size = max(0.01, round(raw_lots, 2))

    actual_loss = round(lot_size * sl_distance * 100.0, 2)
    actual_profit = round(lot_size * (2.0 * sl_distance) * 100.0, 2)
    trades_to_breach = int(max_daily_loss // actual_loss) if actual_loss > 0 else 0
    pct_of_daily_dd = (actual_loss / max_daily_loss * 100.0) if max_daily_loss > 0 else 100.0

    m1, m2, m3 = st.columns(3)
    m1.metric("Safe Lot Size", f"{lot_size:.2f} lots")
    m2.metric("Trade Risk ($)", f"-${actual_loss:,.2f}", f"{pct_of_daily_dd:.0f}% of Daily Limit", delta_color="inverse")
    m3.metric("Full TP Profit ($)", f"+${actual_profit:,.2f}")

    if actual_loss >= max_daily_loss:
        st.error(f"🚨 DANGER: One loss breaches your ${max_daily_loss:,.2f} Daily Limit!")
    elif pct_of_daily_dd > 50:
        st.warning(f"⚠️ HIGH RISK: Uses {pct_of_daily_dd:.0f}% of your ${max_daily_loss:,.2f} daily limit.")
    else:
        st.success(f"✅ SAFE: {trades_to_breach} losses allowed before hitting ${max_daily_loss:,.2f} daily limit.")

    # Consistency Rule Meter
    st.divider()
    st.subheader("📏 Consistency Rule Meter")

    c1, c2 = st.columns(2)
    with c1:
        consistency_pct = st.number_input("Consistency Rule (%)", min_value=5.0, max_value=100.0, value=20.0, step=5.0)
    with c2:
        target_profit_pct = st.number_input("Profit Target (%)", min_value=1.0, max_value=50.0, value=5.0, step=1.0)

    total_target_dollars = balance * (target_profit_pct / 100.0)
    max_single_day_profit = total_target_dollars * (consistency_pct / 100.0)

    cap_usage = min(1.0, actual_profit / max_single_day_profit) if max_single_day_profit > 0 else 1.0
    st.progress(cap_usage, text=f"TP uses {(actual_profit / max_single_day_profit)*100:.0f}% of your ${max_single_day_profit:,.2f} daily profit cap")

    if actual_profit > max_single_day_profit:
        safe_move = max_single_day_profit / (lot_size * 100.0)
        capped_tp = round(entry + safe_move, 2) if direction == "BUY" else round(entry - safe_move, 2)
        capped_lots = max(0.01, round(max_single_day_profit / ((2.0 * sl_distance) * 100.0), 2))
        st.warning(
            f"⚠️ **CONSISTENCY CAP EXCEEDED:** Full TP (+${actual_profit:,.2f}) breaks your **${max_single_day_profit:,.2f}** single-day limit! "
            f"Either take profit early at **${capped_tp:,.2f}**, OR drop lot size to **{capped_lots:.2f} lots**."
        )
    else:
        st.success(
            f"✅ **CONSISTENCY SAFE:** Full TP (+${actual_profit:,.2f}) stays under your **${max_single_day_profit:,.2f}** cap. "
            f"Hold to TP, then stop trading for the day!"
        )
