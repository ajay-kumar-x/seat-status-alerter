import asyncio
import httpx
import time
import uuid
import os
from dotenv import load_dotenv

load_dotenv()

IRCTC_URL = "https://www.irctc.co.in/eticketing/protected/mapps1/allLapAvlEnq"
IRCTC_HOME = "https://www.irctc.co.in/eticket/booking/train-list"
COOKIE_TTL = 25 * 60
BLOCK_COOLDOWN = 15 * 60  # stop retrying for 15 min after a hard block

_cookies: dict = {}
_cookies_fetched_at: float = 0
_blocked_until: float = 0

HEADERS_BASE = {
    "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "accept-language": "en-US,en;q=0.9",
    "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36",
    "sec-ch-ua": '"Google Chrome";v="159", "Not/A)Brand";v="8"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"macOS"',
    "sec-fetch-dest": "document",
    "sec-fetch-mode": "navigate",
    "sec-fetch-site": "none",
    "upgrade-insecure-requests": "1",
}


def _is_blocked(text: str) -> bool:
    t = text.strip().lower()
    return t.startswith("<") and ("access denied" in t or "you don't have permission" in t)


async def _refresh_cookies() -> bool:
    global _cookies, _cookies_fetched_at, _blocked_until
    async with httpx.AsyncClient(follow_redirects=True, timeout=30) as client:
        r = await client.get(IRCTC_HOME, headers=HEADERS_BASE)
    if _is_blocked(r.text):
        _blocked_until = time.time() + BLOCK_COOLDOWN
        print(f"[IRCTC] Cookie refresh blocked. Cooling down for {BLOCK_COOLDOWN//60} min.")
        return False
    _cookies = dict(r.cookies)
    _cookies_fetched_at = time.time()
    print(f"Cookies refreshed: {list(_cookies.keys())}")
    return True


async def get_cookies():
    if time.time() < _blocked_until:
        remaining = int(_blocked_until - time.time()) // 60
        raise Exception(f"IP is cooling down after Akamai block. Try again in ~{remaining} min.")
    if not _cookies or (time.time() - _cookies_fetched_at) > COOKIE_TTL:
        await _refresh_cookies()
    return _cookies


async def fetch_availability(train_no: str, from_stn: str, to_stn: str, journey_date: str, classes: list, quota: str = "GN"):
    payload = {
        "clusterFlag": "N",
        "onwardFlag": "N",
        "cod": "false",
        "reservationMode": "WS_TA_B2C",
        "autoUpgradationSelected": False,
        "gnToCkOpted": False,
        "paymentType": 1,
        "twoPhaseAuthRequired": False,
        "captureAddress": 0,
        "ticketConcessionType": 0,
        "alternateAvlInputDTO": [{
            "trainNo": train_no,
            "srcStn": from_stn,
            "destStn": to_stn,
            "jrnyDate": journey_date,
            "quotaCode": quota,
            "ftBooking": False,
            "avlClasses": classes,
            "concessionPassengers": False
        }],
        "ticketType": "E"
    }

    headers = {
        "accept": "application/json, text/plain, */*",
        "accept-language": "en-US,en;q=0.9",
        "bmirak": "webmb",
        "content-language": "en",
        "content-type": "application/json; charset=UTF-8",
        "greq": f"{int(time.time() * 1000)}:{uuid.uuid4()}",
        "origin": "https://www.irctc.co.in",
        "referer": IRCTC_HOME,
        "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36",
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "same-origin",
    }

    cookies = await get_cookies()

    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.post(IRCTC_URL, headers=headers, cookies=cookies, json=payload)

    body = response.text
    print(f"[IRCTC] status={response.status_code} len={len(body)} body={body[:200]}")

    if _is_blocked(body):
        _blocked_until = time.time() + BLOCK_COOLDOWN
        raise Exception(f"Akamai hard-block. Cooling down for {BLOCK_COOLDOWN//60} min, will auto-resume.")

    if not body.strip():
        print("[IRCTC] Empty response, refreshing cookies and retrying...")
        refreshed = await _refresh_cookies()
        if not refreshed:
            raise Exception(f"IP blocked even on homepage. Cooling down for {BLOCK_COOLDOWN//60} min.")
        await asyncio.sleep(3)
        headers["greq"] = f"{int(time.time() * 1000)}:{uuid.uuid4()}"
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(IRCTC_URL, headers=headers, cookies=_cookies, json=payload)
        body = response.text
        print(f"[IRCTC] retry status={response.status_code} len={len(body)} body={body[:200]}")

    if _is_blocked(body):
        _blocked_until = time.time() + BLOCK_COOLDOWN
        raise Exception(f"Akamai hard-block on retry. Cooling down for {BLOCK_COOLDOWN//60} min, will auto-resume.")

    if not body.strip():
        raise Exception("Empty response after retry. IP may be blocked.")

    data = response.json()
    if not data.get("trainBtwnStnsList"):
        print(f"[IRCTC] Empty trainBtwnStnsList — soft-block or invalid query. Response: {body[:300]}")
    return data
