import asyncio
import httpx
import os
from dotenv import load_dotenv

load_dotenv()

TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
BASE_URL = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}"

_offset = 0


async def send_message(chat_id: int, text: str):
    async with httpx.AsyncClient() as client:
        await client.post(f"{BASE_URL}/sendMessage", json={
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML"
        }, timeout=10)


async def get_updates():
    global _offset
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{BASE_URL}/getUpdates", params={
            "offset": _offset,
            "timeout": 10
        }, timeout=20)
    return response.json().get("result", [])


async def process_updates(add_watch_fn, remove_watch_fn, list_watches_fn):
    global _offset
    updates = await get_updates()

    for update in updates:
        _offset = update["update_id"] + 1
        message = update.get("message", {})
        chat_id = message.get("chat", {}).get("id")
        text = message.get("text", "").strip()

        if not chat_id or not text:
            continue

        if text.startswith("/watch"):
            parts = text.split()
            if len(parts) != 7:
                await send_message(chat_id,
                    "❌ Invalid format. Use:\n"
                    "<code>/watch train_no from to date classes freq_min</code>\n"
                    "Example:\n"
                    "<code>/watch 22387 HWH ASN 20261220 2S,CC 30</code>"
                )
                continue
            _, train_no, from_stn, to_stn, date, classes_str, freq = parts
            classes = [c.upper() for c in classes_str.split(",")]
            watch_id = add_watch_fn(train_no, from_stn.upper(), to_stn.upper(), date, classes, "GN", str(chat_id), int(freq))
            await send_message(chat_id,
                f"✅ Watch started!\n"
                f"Watch ID: <b>{watch_id}</b>\n"
                f"Train: {train_no} | {from_stn} → {to_stn}\n"
                f"Date: {date} | Classes: {classes_str}\n"
                f"Updates every {freq} minutes."
            )

        elif text.startswith("/stop"):
            parts = text.split()
            if len(parts) != 2:
                await send_message(chat_id, "❌ Usage: /stop <watch_id>")
                continue
            watch_id = parts[1]
            if remove_watch_fn(watch_id):
                await send_message(chat_id, f"🛑 Watch <b>{watch_id}</b> has been stopped. You will no longer receive updates for this watch.")
            else:
                await send_message(chat_id, f"❌ Watch ID <b>{watch_id}</b> not found. Use /list to see your active watches.")

        elif text.startswith("/list"):
            watches = list_watches_fn()
            user_watches = [w for w in watches if w["chat_id"] == str(chat_id)]
            if not user_watches:
                await send_message(chat_id, "You have no active watches.")
            else:
                lines = ["<b>Your active watches:</b>"]
                for w in user_watches:
                    lines.append(
                        f"• <b>{w['watch_id']}</b>: Train {w['train_no']} "
                        f"{w['from']} → {w['to']} | {w['journey_date']} | "
                        f"every {w['frequency_minutes']} min"
                    )
                await send_message(chat_id, "\n".join(lines))

        else:
            await send_message(chat_id,
                "❌ Unsupported command. Available commands:\n\n"
                "/watch — start watching a train\n"
                "/list — show your active watches\n"
                "/stop — stop a watch\n\n"
                "Example:\n"
                "<code>/watch 22387 HWH ASN 20261220 2S,CC 30</code>"
            )


async def poll_bot(add_watch_fn, remove_watch_fn, list_watches_fn):
    while True:
        try:
            await process_updates(add_watch_fn, remove_watch_fn, list_watches_fn)
        except Exception:
            pass
        await asyncio.sleep(2)
