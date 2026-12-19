import httpx
import json
import time
import uuid
import os
import subprocess
from dotenv import load_dotenv
from playwright.async_api import async_playwright

load_dotenv()

IRCTC_URL = "https://www.irctc.co.in/eticketing/protected/mapps1/allLapAvlEnq"
COOKIE_TTL = 18 * 60  # refresh every 18 min (Actions runs every 20)
COOKIE_SERVER_URL = os.getenv("COOKIE_SERVER_URL")  # ngrok URL
GIST_ID = os.getenv("GIST_ID")
GIST_TOKEN = os.getenv("GIST_TOKEN")

_playwright = None
_browser = None
_context = None
_cookies: dict = {}
_cookies_fetched_at: float = 0


def _start_xvfb():
    if not os.environ.get("DISPLAY"):
        subprocess.Popen(
            ["Xvfb", ":99", "-screen", "0", "1280x800x24", "-ac"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        os.environ["DISPLAY"] = ":99"
        time.sleep(2)


async def _init_browser():
    global _playwright, _browser, _context
    _start_xvfb()
    _playwright = await async_playwright().start()
    _browser = await _playwright.chromium.launch(
        headless=False,
        args=[
            "--disable-blink-features=AutomationControlled",
            "--no-sandbox", "--disable-setuid-sandbox",
            "--disable-dev-shm-usage", "--disable-extensions",
            "--disable-images", "--blink-settings=imagesEnabled=false",
        ]
    )
    _context = await _browser.new_context(
        user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36",
        viewport={"width": 1280, "height": 800}
    )


async def _refresh_cookies():
    global _cookies, _cookies_fetched_at
    if GIST_ID:
        # Read cookies from GitHub Gist (updated by GitHub Actions)
        async with httpx.AsyncClient() as client:
            r = await client.get(
                f"https://api.github.com/gists/{GIST_ID}",
                headers={"Authorization": f"Bearer {GIST_TOKEN}"},
                timeout=15
            )
            content = r.json()["files"]["irctc_cookies.json"]["content"]
            _cookies = json.loads(content)
    elif COOKIE_SERVER_URL:
        async with httpx.AsyncClient() as client:
            r = await client.get(f"{COOKIE_SERVER_URL}/cookies", timeout=30)
            _cookies = r.json()
    else:
        if _browser is None:
            await _init_browser()
        page = await _context.new_page()
        await page.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        await page.goto("https://www.irctc.co.in/eticket/booking/train-list", wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(4000)
        cookies = await _context.cookies()
        await page.close()
        _cookies = {c["name"]: c["value"] for c in cookies}
    _cookies_fetched_at = time.time()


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
        "referer": "https://www.irctc.co.in/eticket/booking/train-list",
        "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36",
    }

    async with httpx.AsyncClient() as client:
        response = await client.post(IRCTC_URL, headers=headers, cookies=await get_cookies(), json=payload, timeout=15)

    if not response.text.strip():
        await _refresh_cookies()
        async with httpx.AsyncClient() as client:
            response = await client.post(IRCTC_URL, headers=headers, cookies=_cookies, json=payload, timeout=15)

    if not response.text.strip():
        raise Exception("IRCTC returned empty response. Cookies may be expired or IP is blocked.")

    return response.json()
