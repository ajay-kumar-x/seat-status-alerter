import asyncio
import json
import os
import httpx
from playwright.async_api import async_playwright


GIST_ID = os.getenv("GIST_ID")
GIST_TOKEN = os.getenv("GIST_TOKEN")


async def fetch_and_save():
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-dev-shm-usage",
            ]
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

    cookie_dict = {c["name"]: c["value"] for c in cookies}
    print(f"Fetched {len(cookie_dict)} cookies: {list(cookie_dict.keys())}")

    # Save to GitHub Gist
    async with httpx.AsyncClient() as client:
        r = await client.patch(
            f"https://api.github.com/gists/{GIST_ID}",
            headers={
                "Authorization": f"Bearer {GITHUB_TOKEN}",
                "Accept": "application/vnd.github+json"
            },
            json={"files": {"irctc_cookies.json": {"content": json.dumps(cookie_dict)}}}
        )
        print(f"Gist update status: {r.status_code}")


asyncio.run(fetch_and_save())
