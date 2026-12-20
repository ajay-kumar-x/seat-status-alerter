import asyncio
import json
import os
import httpx
from playwright.async_api import async_playwright

GIST_ID = os.getenv("GIST_ID")
GIST_TOKEN = os.getenv("GITHUB_TOKEN")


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
            viewport={"width": 1280, "height": 800},
            locale="en-US",
            timezone_id="Asia/Kolkata"
        )
        page = await context.new_page()

        # Stealth patches
        await page.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
            Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3]});
            Object.defineProperty(navigator, 'languages', {get: () => ['en-US', 'en']});
            window.chrome = {runtime: {}};
        """)

        await page.goto("https://www.irctc.co.in/eticket/booking/train-list", wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(5000)
        cookies = await context.cookies()

        # Debug: print page title and URL to see what IRCTC returned
        print(f"Page URL: {page.url}")
        print(f"Page title: {await page.title()}")
        content = await page.content()
        print(f"Page content snippet: {content[:500]}")

        await browser.close()

    cookie_dict = {c["name"]: c["value"] for c in cookies}
    print(f"Fetched {len(cookie_dict)} cookies: {list(cookie_dict.keys())}")

    if not cookie_dict:
        raise Exception("No cookies fetched — IRCTC may have blocked the request")

    async with httpx.AsyncClient() as client:
        r = await client.patch(
            f"https://api.github.com/gists/{GIST_ID}",
            headers={
                "Authorization": f"Bearer {GIST_TOKEN}",
                "Accept": "application/vnd.github+json"
            },
            json={"files": {"irctc_cookies.json": {"content": json.dumps(cookie_dict)}}}
        )
        print(f"Gist update status: {r.status_code}")
        if r.status_code != 200:
            raise Exception(f"Gist update failed: {r.text}")


asyncio.run(fetch_and_save())
