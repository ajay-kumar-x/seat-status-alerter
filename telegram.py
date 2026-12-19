import httpx
import os
from dotenv import load_dotenv

load_dotenv()
TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_URL = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"

BOOKABLE_KEYWORDS = ["AVBL", "CURR_AVBL", "RAC"]


def is_bookable(status: str) -> bool:
    return any(k in status.upper() for k in BOOKABLE_KEYWORDS)


def has_any_bookable(results: list, target_date: str) -> bool:
    """target_date in DD-MM-YYYY format"""
    for item in results:
        for day in item.get("availability", []):
            if day["date"] == target_date and is_bookable(day["status"]):
                return True
    return False


def to_display_date(yyyymmdd: str) -> str:
    """Convert YYYYMMDD to DD-MM-YYYY to match API response format"""
    return f"{yyyymmdd[6:8]}-{yyyymmdd[4:6]}-{yyyymmdd[:4]}"


def format_first_response(results: list, target_date: str) -> str:
    """target_date in DD-MM-YYYY format — shows all dates but highlights the target"""
    if not results:
        return "No availability data found."
    lines = [f"<b>Current Availability Status:</b>\n<i>Watching date: {target_date}</i>\n"]
    for item in results:
        lines.append(f"🚂 <b>Train {item['train_no']}</b> | {item['from']} → {item['to']} | {item['class']} | Fare: ₹{item['total_fare']}")
        for day in item["availability"]:
            status = day["status"]
            prefix = "👉 " if day["date"] == target_date else "   "
            if is_bookable(status):
                emoji = "✅"
            elif "NOT" in status or "CANCEL" in status:
                emoji = "❌"
            else:
                emoji = "⚠️"
            lines.append(f"{prefix}{emoji} {day['date']}: {status}")
        lines.append("")
    return "\n".join(lines)


def format_alert_message(results: list, watch_id: str, target_date: str) -> str:
    """Only show bookable slots for the target date"""
    lines = [f"🔔 <b>Seats Available for {target_date}! (Watch: {watch_id})</b>\n"]
    for item in results:
        bookable_days = [
            d for d in item["availability"]
            if d["date"] == target_date and is_bookable(d["status"])
        ]
        if not bookable_days:
            continue
        lines.append(f"🚂 <b>Train {item['train_no']}</b> | {item['from']} → {item['to']} | {item['class']} | Fare: ₹{item['total_fare']}")
        for day in bookable_days:
            lines.append(f"  ✅ {day['date']}: {day['status']}")
        lines.append("")
    lines.append("⚡ Book now before seats fill up!")
    return "\n".join(lines)


async def send_telegram_message(chat_id: str, text: str):
    async with httpx.AsyncClient() as client:
        await client.post(TELEGRAM_URL, json={
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML"
        }, timeout=10)
