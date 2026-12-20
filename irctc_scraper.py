import asyncio
import httpx
import time
import uuid
import os
from dotenv import load_dotenv

load_dotenv()

IRCTC_URL = "https://www.irctc.co.in/eticketing/protected/mapps1/allLapAvlEnq"
IRCTC_HOME = "https://www.irctc.co.in/eticket/booking/train-list"
IRCTC_TRAIN_SEARCH = "https://www.irctc.co.in/eticketing/protected/mapps1/altAvlEnq"
COOKIE_TTL = 20 * 60
BLOCK_COOLDOWN = 15 * 60

_cookie_jar: httpx.Cookies = httpx.Cookies()
_cookies_fetched_at: float = 0
_blocked_until: float = 0

# Android Chrome UA — matches what Termux residential IP would look like
ANDROID_UA = "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36"

HEADERS_BASE = {
    "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "accept-language": "en-IN,en;q=0.9,hi;q=0.8",
    "accept-encoding": "gzip, deflate, br",
    "user-agent": ANDROID_UA,
    "sec-ch-ua": '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
    "sec-ch-ua-mobile": "?1",
    "sec-ch-ua-platform": '"Android"',
    "sec-fetch-dest": "document",
    "sec-fetch-mode": "navigate",
    "sec-fetch-site": "none",
    "sec-fetch-user": "?1",
    "upgrade-insecure-requests": "1",
    "connection": "keep-alive",
}


def _is_blocked(text: str) -> bool:
    t = text.strip().lower()
    return t.startswith("<") and ("access denied" in t or "you don't have permission" in t)


async def _refresh_cookies() -> bool:
    global _cookie_jar, _cookies_fetched_at, _blocked_until
    try:
        async with httpx.AsyncClient(
            follow_redirects=True, timeout=30,
            headers=HEADERS_BASE
        ) as client:
            # Step 1: hit homepage to get initial Akamai cookies
            r1 = await client.get("https://www.irctc.co.in/nget/train-search")
            if _is_blocked(r1.text):
                _blocked_until = time.time() + BLOCK_COOLDOWN
                print(f"[IRCTC] Homepage blocked. Cooling down {BLOCK_COOLDOWN//60} min.")
                return False

            await asyncio.sleep(2)

            # Step 2: visit train-list page like a real user navigating
            r2 = await client.get(IRCTC_HOME, headers={
                **HEADERS_BASE,
                "referer": "https://www.irctc.co.in/nget/train-search",
                "sec-fetch-site": "same-origin",
            })
            if _is_blocked(r2.text):
                _blocked_until = time.time() + BLOCK_COOLDOWN
                print(f"[IRCTC] Train-list page blocked. Cooling down {BLOCK_COOLDOWN//60} min.")
                return False

            _cookie_jar = client.cookies
            _cookies_fetched_at = time.time()
            print(f"Cookies refreshed: {list(dict(_cookie_jar).keys())}")
            return True
    except Exception as e:
        print(f"[IRCTC] Cookie refresh error: {e}")
        return False


async def get_cookies() -> httpx.Cookies:
    if time.time() < _blocked_until:
        remaining = int((_blocked_until - time.time()) / 60) + 1
        raise Exception(f"⏳ IP cooling down after Akamai block. Auto-retry in ~{remaining} min.")
    if not dict(_cookie_jar) or (time.time() - _cookies_fetched_at) > COOKIE_TTL:
        await _refresh_cookies()
    return _cookie_jar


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

    API_HEADERS = {
        "accept": "application/json, text/plain, */*",
        "accept-language": "en-IN,en;q=0.9,hi;q=0.8",
        "accept-encoding": "gzip, deflate, br",
        "bmirak": "webmb",
        "content-language": "en",
        "content-type": "application/json; charset=UTF-8",
        "greq": f"{int(time.time() * 1000)}:{uuid.uuid4()}",
        "origin": "https://www.irctc.co.in",
        "referer": IRCTC_HOME,
        "user-agent": ANDROID_UA,
        "sec-ch-ua": '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
        "sec-ch-ua-mobile": "?1",
        "sec-ch-ua-platform": '"Android"',
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "same-origin",
        "connection": "keep-alive",
    }

    cookie_jar = await get_cookies()

    async with httpx.AsyncClient(timeout=15, cookies=cookie_jar) as client:
        response = await client.post(IRCTC_URL, headers=API_HEADERS, json=payload)

    body = response.text
    print(f"[IRCTC] status={response.status_code} len={len(body)}")

    if _is_blocked(body):
        _blocked_until = time.time() + BLOCK_COOLDOWN
        raise Exception(f"Akamai hard-block. Cooling down {BLOCK_COOLDOWN//60} min, will auto-resume.")

    if not body.strip():
        print("[IRCTC] Empty response, refreshing cookies and retrying...")
        refreshed = await _refresh_cookies()
        if not refreshed:
            raise Exception(f"⏳ IP blocked on homepage too. Cooling down {BLOCK_COOLDOWN//60} min.")
        await asyncio.sleep(3)
        API_HEADERS["greq"] = f"{int(time.time() * 1000)}:{uuid.uuid4()}"
        async with httpx.AsyncClient(timeout=15, cookies=_cookie_jar) as client:
            response = await client.post(IRCTC_URL, headers=API_HEADERS, json=payload)
        body = response.text
        print(f"[IRCTC] retry status={response.status_code} len={len(body)} body={body[:200]}")

    if _is_blocked(body):
        _blocked_until = time.time() + BLOCK_COOLDOWN
        raise Exception(f"Akamai hard-block on retry. Cooling down {BLOCK_COOLDOWN//60} min, will auto-resume.")

    if not body.strip():
        raise Exception("Empty response after retry. IP may be blocked.")

    data = response.json()
    if not data.get("trainBtwnStnsList"):
        print(f"[IRCTC] Empty trainBtwnStnsList — soft-block or invalid query. Response: {body[:300]}")
    return data
