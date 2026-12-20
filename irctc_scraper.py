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

_cookies: dict = {}
_cookies_fetched_at: float = 0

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


async def _refresh_cookies():
    global _cookies, _cookies_fetched_at
    async with httpx.AsyncClient(follow_redirects=True, timeout=30) as client:
        r = await client.get(IRCTC_HOME, headers=HEADERS_BASE)
        _cookies = dict(r.cookies)
    _cookies_fetched_at = time.time()
    print(f"Cookies refreshed: {list(_cookies.keys())}")


async def get_cookies():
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

    print(f"[IRCTC] status={response.status_code} len={len(response.text)} body={response.text[:200]}")

    if not response.text.strip():
        print("[IRCTC] Empty response, refreshing cookies and retrying...")
        await _refresh_cookies()
        await asyncio.sleep(2)
        headers["greq"] = f"{int(time.time() * 1000)}:{uuid.uuid4()}"
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(IRCTC_URL, headers=headers, cookies=_cookies, json=payload)
        print(f"[IRCTC] retry status={response.status_code} len={len(response.text)} body={response.text[:200]}")

    if not response.text.strip():
        raise Exception("IRCTC returned empty response. IP may be blocked.")

    data = response.json()
    trains = data.get("trainBtwnStnsList", [])
    if not trains:
        print(f"[IRCTC] Empty trainBtwnStnsList — possible Akamai soft-block. Full response: {response.text[:500]}")
    return data
