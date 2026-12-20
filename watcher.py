import asyncio
import uuid
from irctc_scraper import fetch_availability
from telegram import (
    send_telegram_message,
    format_first_response,
    format_alert_message,
    has_any_bookable,
    to_display_date
)

_watches: dict = {}


def _parse_result(data: dict) -> list:
    result = []
    for train in data.get("trainBtwnStnsList", []):
        for cls in train.get("classAvlDTO", []):
            result.append({
                "train_no": train["trainNumber"],
                "from": train["fromStnCode"],
                "to": train["toStnCode"],
                "class": cls["enqClass"],
                "total_fare": cls["totalFare"],
                "availability": [
                    {"date": d["availablityDate"], "status": d["availablityStatus"]}
                    for d in cls.get("avlDayList", [])
                ]
            })
    return result


async def _watch_loop(watch_id: str, train_no: str, from_stn: str, to_stn: str,
                      journey_date: str, classes: list, quota: str, chat_id: str, freq: int):
    first = True
    target_date = to_display_date(journey_date)  # convert YYYYMMDD → DD-MM-YYYY
    while True:
        try:
            data = await asyncio.wait_for(
                fetch_availability(train_no, from_stn, to_stn, journey_date, classes, quota),
                timeout=60
            )
            result = _parse_result(data)

            if first:
                await send_telegram_message(chat_id, format_first_response(result, target_date))
                first = False
                if has_any_bookable(result, target_date):
                    await send_telegram_message(chat_id, format_alert_message(result, watch_id, target_date))
            else:
                if has_any_bookable(result, target_date):
                    await send_telegram_message(chat_id, format_alert_message(result, watch_id, target_date))

        except asyncio.CancelledError:
            raise
        except Exception as e:
            err = str(e)
            from irctc_scraper import _blocked_until
            import time
            if time.time() < _blocked_until:
                # silently sleep until cooldown ends, then resume
                remaining = _blocked_until - time.time()
                print(f"[watcher] Cooldown active, sleeping {int(remaining)}s")
                try:
                    await asyncio.sleep(remaining)
                except asyncio.CancelledError:
                    raise
                continue
            await send_telegram_message(chat_id, f"⚠️ Watch error: {err}")

        try:
            await asyncio.sleep(freq * 60)
        except asyncio.CancelledError:
            raise


def remove_all_watches_for(chat_id: str):
    ids = [wid for wid, w in _watches.items() if w["chat_id"] == chat_id]
    for wid in ids:
        _watches[wid]["task"].cancel()
        del _watches[wid]


def add_watch(train_no: str, from_stn: str, to_stn: str, journey_date: str,
              classes: list, quota: str, chat_id: str, freq: int) -> str:
    remove_all_watches_for(chat_id)
    watch_id = str(uuid.uuid4())[:8]
    task = asyncio.create_task(
        _watch_loop(watch_id, train_no, from_stn, to_stn, journey_date, classes, quota, chat_id, freq)
    )
    _watches[watch_id] = {
        "task": task,
        "train_no": train_no, "from": from_stn, "to": to_stn,
        "journey_date": journey_date, "classes": classes,
        "frequency_minutes": freq, "chat_id": chat_id
    }
    return watch_id


def remove_watch(watch_id: str) -> bool:
    if watch_id not in _watches:
        return False
    _watches[watch_id]["task"].cancel()
    del _watches[watch_id]
    return True


def list_watches() -> list:
    return [
        {k: v for k, v in w.items() if k != "task"} | {"watch_id": wid}
        for wid, w in _watches.items()
    ]
