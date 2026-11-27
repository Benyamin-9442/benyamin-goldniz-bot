import os
import time
import threading
import requests
import numpy as np
import pandas as pd
import yfinance as yf
from flask import Flask

app = Flask(__name__)

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
CHAT_ID = os.environ.get("CHAT_ID", "")
SYMBOL = "GC=F"  # Gold Futures proxy for XAUUSD
INTERVALS = ["5m", "15m"]
CHECK_INTERVAL_SECONDS = 300  # هر ۵ دقیقه یک بار بررسی می‌کند

last_signals = {}


def send_telegram_message(text: str) -> None:
    if not BOT_TOKEN or not CHAT_ID:
        print("BOT_TOKEN or CHAT_ID is missing.")
        return
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": text,
        "parse_mode": "HTML"
    }
    try:
        resp = requests.post(url, json=payload, timeout=15)
        if not resp.ok:
            print("Telegram error:", resp.text)
    except Exception as e:
        print("Failed to send Telegram message:", e)


def calculate_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = -delta.where(delta < 0, 0.0)
    avg_gain = gain.rolling(window=period, min_periods=period).mean()
    avg_loss = loss.rolling(window=period, min_periods=period).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    return rsi


def analyze_timeframe(interval: str):
    df = yf.download(tickers=SYMBOL, period="2d", interval=interval, progress=False)
    if df is None or df.empty or len(df) < 30:
        return None

    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    close = df["Close"].dropna()
    high = df["High"].dropna()
    low = df["Low"].dropna()
    if len(close) < 25:
        return None

    rsi_series = calculate_rsi(close, 14)
    current_price = float(close.iloc[-1])
    current_rsi = float(rsi_series.iloc[-1]) if pd.notna(rsi_series.iloc[-1]) else 50.0

    recent_high = float(high.tail(20).max())
    recent_low = float(low.tail(20).min())

    signal = None
    if current_rsi < 32 or current_price <= recent_low * 1.0005:
        signal = "BUY"
        sl = round(min(current_price - 4.0, recent_low), 2)
        tp1 = round(current_price + 5.0, 2)
        tp2 = round(current_price + 10.0, 2)
    elif current_rsi > 68 or current_price >= recent_high * 0.9995:
        signal = "SELL"
        sl = round(max(current_price + 4.0, recent_high), 2)
        tp1 = round(current_price - 5.0, 2)
        tp2 = round(current_price - 10.0, 2)

    if not signal:
        return None

    candle_time = str(df.index[-1])
    signal_key = f"{interval}_{signal}_{candle_time}"
    if last_signals.get(interval) == signal_key:
        return None

    last_signals[interval] = signal_key
    return {
        "interval": interval,
        "signal": signal,
        "price": round(current_price, 2),
        "rsi": round(current_rsi, 2),
        "support": round(recent_low, 2),
        "resistance": round(recent_high, 2),
        "sl": sl,
        "tp1": tp1,
        "tp2": tp2,
    }


def bot_loop():
    send_telegram_message("<b>Benyamin Goldniz</b> فعال شد و تحلیل XAUUSD را آغاز کرد.")
    while True:
        try:
            for interval in INTERVALS:
                res = analyze_timeframe(interval)
                if res:
                    direction_fa = "خرید (BUY)" if res["signal"] == "BUY" else "فروش (SELL)"
                    msg = (
                        f"<b>Benyamin Goldniz | سیگنال {direction_fa}</b>\n"
                        f"نماد: XAUUSD ({SYMBOL})\n"
                        f"تایم‌فریم: <code>{res['interval']}</code>\n"
                        f"قیمت فعلی: <code>{res['price']}</code>\n"
                        f"RSI(14): <code>{res['rsi']}</code>\n"
                        f"حمایت / مقاومت: <code>{res['support']}</code> / <code>{res['resistance']}</code>\n"
                        f"حد ضرر (SL): <code>{res['sl']}</code>\n"
                        f"حد سود ۱ (TP1): <code>{res['tp1']}</code>\n"
                        f"حد سود ۲ (TP2): <code>{res['tp2']}</code>"
                    )
                    send_telegram_message(msg)
        except Exception as e:
            print("Error in bot loop:", e)
        time.sleep(CHECK_INTERVAL_SECONDS)


@app.route("/")
def home():
    return "Benyamin Goldniz Bot is running!"


if __name__ == "__main__":
    t = threading.Thread(target=bot_loop, daemon=True)
    t.start()
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
