import os
import requests
import pandas as pd

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

SYMBOL = "BTC_USDT"
INTERVAL = "15m"
LIMIT = 100


def send_telegram(message: str) -> None:
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("Hata: Telegram token veya Chat ID eksik.")
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "HTML",
    }
    response = requests.post(url, json=payload, timeout=15)
    print("Telegram yaniti:", response.status_code, response.text)


def fetch_gateio_futures_candles(contract: str = SYMBOL, interval: str = INTERVAL, limit: int = LIMIT) -> pd.DataFrame:
    url = "https://api.gateio.ws/api/v4/futures/usdt/candlesticks"
    params = {"contract": contract, "interval": interval, "limit": limit}
    response = requests.get(url, params=params, timeout=15)
    response.raise_for_status()
    data = response.json()

    df = pd.DataFrame(data)
    df["close"] = df["c"].astype(float)
    df["high"] = df["h"].astype(float)
    df["low"] = df["l"].astype(float)
    df["open"] = df["o"].astype(float)
    return df


def calculate_indicators(df: pd.DataFrame) -> pd.DataFrame:
    df["ema_9"] = df["close"].ewm(span=9, adjust=False).mean()
    df["ema_21"] = df["close"].ewm(span=21, adjust=False).mean()

    delta = df["close"].diff()
    gain = delta.clip(lower=0).rolling(window=14).mean()
    loss = (-delta.clip(upper=0)).rolling(window=14).mean()
    rs = gain / loss.replace(0, float("nan"))
    df["rsi"] = 100 - (100 / (1 + rs))

    prev_close = df["close"].shift(1)
    tr = pd.concat(
        [
            df["high"] - df["low"],
            (df["high"] - prev_close).abs(),
            (df["low"] - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    df["atr"] = tr.rolling(window=14).mean()
    return df


def analyze_and_notify() -> None:
    df = calculate_indicators(fetch_gateio_futures_candles())
    last = df.iloc[-1]
    prev = df.iloc[-2]

    price = last["close"]
    ema9 = last["ema_9"]
    ema21 = last["ema_21"]
    rsi = last["rsi"]
    atr = last["atr"]

    signal = "BEKLE"
    stop_loss = None
    take_profit = None

    if prev["ema_9"] <= prev["ema_21"] and ema9 > ema21 and rsi < 70:
        signal = "LONG"
        stop_loss = price - (1.5 * atr)
        take_profit = price + (3.0 * atr)
    elif prev["ema_9"] >= prev["ema_21"] and ema9 < ema21 and rsi > 30:
        signal = "SHORT"
        stop_loss = price + (1.5 * atr)
        take_profit = price - (3.0 * atr)

    lines = [
        f"<b>Gate.io Bot Durum ({SYMBOL} - {INTERVAL})</b>",
        f"Fiyat: <code>{price:.2f} USDT</code>",
        f"EMA 9 / 21: <code>{ema9:.2f} / {ema21:.2f}</code>",
        f"RSI (14): <code>{rsi:.1f}</code>",
        f"ATR (14): <code>{atr:.2f}</code>",
        f"Sinyal: <b>{signal}</b>",
    ]
    if stop_loss is not None and take_profit is not None:
        lines.append(f"Onerilen SL: <code>{stop_loss:.2f}</code> | TP: <code>{take_profit:.2f}</code>")

    send_telegram("\n".join(lines))


if __name__ == "__main__":
    analyze_and_notify()
    
