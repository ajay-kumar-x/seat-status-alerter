from fastapi import FastAPI
from playwright.async_api import async_playwright
from contextlib import asynccontextmanager
import asyncio
import time
import uvicorn

app = FastAPI()

_cookies: dict = {}
_fetched_at: float = 0
COOKIE_TTL = 25 * 60


async def _fetch_cookies():
    global _cookies, _fetched_at
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            args=["--disable-blink-features=AutomationControlled"]
        )
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 800}
        )
        page = await context.new_page()
        await page.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        await page.goto("https://www.irctc.co.in/eticket/booking/train-list", wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(4000)
        cookies = await context.cookies()
        await browser.close()
        _cookies = {c["name"]: c["value"] for c in cookies}
        _fetched_at = time.time()
        print(f"Cookies refreshed: {list(_cookies.keys())}")


async def _refresh_loop():
    while True:
        await _fetch_cookies()
        await asyncio.sleep(COOKIE_TTL)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await _fetch_cookies()
    asyncio.create_task(_refresh_loop())
    yield

app = FastAPI(lifespan=lifespan)


@app.get("/cookies")
async def get_cookies():
    if not _cookies or (time.time() - _fetched_at) > COOKIE_TTL:
        await _fetch_cookies()
    return _cookies


if __name__ == "__main__":
    uvicorn.run("cookie_server:app", host="0.0.0.0", port=7000, reload=False)
