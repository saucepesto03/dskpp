import json
import re
import os
import asyncio
from urllib.parse import urlparse
from pathlib import Path

from CloudflareBypasser import CloudflareBypasser
from DrissionPage import ChromiumPage, ChromiumOptions
from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel
from typing import Dict

import argparse
import uvicorn
import atexit
import time
from asyncio import to_thread

# Windows-specific configuration
DOCKER_MODE = os.getenv("DOCKERMODE", "false").lower() == "true"
SERVER_PORT = int(os.getenv("SERVER_PORT", 8021))

# Путь к локальному Chromium в папке проекта
PROJECT_ROOT = Path(__file__).parent
CHROME_PATH = PROJECT_ROOT / "chrome" / "chrome-win64" / "chrome.exe"

# Если не нашли, пробуем альтернативные пути
if not CHROME_PATH.exists():
    alt_paths = [
        PROJECT_ROOT / "chrome" / "chrome.exe",
        PROJECT_ROOT / "chromium" / "chrome.exe",
    ]
    for path in alt_paths:
        if path.exists():
            CHROME_PATH = path
            break

print(f"Using Chrome from: {CHROME_PATH}")

app = FastAPI()


class CookieResponse(BaseModel):
    cookies: Dict[str, str]
    user_agent: str


def is_safe_url(url: str) -> bool:
    parsed_url = urlparse(url)
    ip_pattern = re.compile(
        r"^(127\.0\.0\.1|localhost|0\.0\.0\.0|::1|10\.\d+\.\d+\.\d+|"
        r"172\.1[6-9]\.\d+\.\d+|172\.2[0-9]\.\d+\.\d+|"
        r"172\.3[0-1]\.\d+\.\d+|192\.168\.\d+\.\d+)$"
    )
    hostname = parsed_url.hostname

    if (hostname and ip_pattern.match(hostname)) or parsed_url.scheme == "file":
        return False
    return True


def verify_page_loaded(driver: ChromiumPage) -> bool:
    try:
        body = driver.ele('tag:body', timeout=10)
        return len(body.html) > 100
    except:
        return False


def bypass_cloudflare(url: str, retries: int, log: bool, proxy: str = None) -> ChromiumPage:
    max_load_retries = 3

    for load_attempt in range(max_load_retries):
        options = ChromiumOptions().auto_port()
        
        # Указываем путь к нашему Chromium
        if CHROME_PATH.exists():
            options.set_paths(browser_path=str(CHROME_PATH))
        
        # Windows-specific options
        options.set_argument("--no-sandbox")
        options.set_argument("--disable-gpu")
        options.set_argument("--disable-dev-shm-usage")
        
        # Headless mode для Windows (можно отключить для отладки)
        options.headless(False)
        
        if proxy:
            options.set_proxy(proxy)

        driver = ChromiumPage(addr_or_opts=options)

        try:
            driver.get(url)
            time.sleep(5)

            if not verify_page_loaded(driver):
                driver.quit()
                if load_attempt < max_load_retries - 1:
                    time.sleep(3)
                    continue
                raise Exception("Page load failed")

            cf_bypasser = CloudflareBypasser(driver, retries, log)
            # Используем同步 версию для Windows
            cf_bypasser.bypass()

            return driver

        except Exception as e:
            driver.quit()
            if load_attempt < max_load_retries - 1:
                time.sleep(3)
                continue
            raise e


@app.get("/cookies", response_model=CookieResponse)
async def get_cookies(url: str, retries: int = 5, proxy: str = None):
    if not is_safe_url(url):
        raise HTTPException(status_code=400, detail="Invalid URL")

    try:
        driver = await to_thread(bypass_cloudflare, url, retries, True, proxy)

        cookies = {
            c.get("name", ""): c.get("value", "")
            for c in driver.cookies()
        }

        user_agent = driver.user_agent
        driver.quit()

        return CookieResponse(cookies=cookies, user_agent=user_agent)

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/html")
async def get_html(url: str, retries: int = 5, proxy: str = None):
    if not is_safe_url(url):
        raise HTTPException(status_code=400, detail="Invalid URL")

    try:
        driver = await to_thread(bypass_cloudflare, url, retries, True, proxy)

        html = driver.html

        cookies_json = {
            c.get("name", ""): c.get("value", "")
            for c in driver.cookies()
        }

        response = Response(content=html, media_type="text/html")
        response.headers["cookies"] = json.dumps(cookies_json)
        response.headers["user_agent"] = driver.user_agent

        driver.quit()

        return response

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Cloudflare bypass api")
    parser.add_argument("--nolog", action="store_true")
    parser.add_argument("--headless", action="store_true")
    args = parser.parse_args()

    log = not args.nolog

    print(f"Starting server on port {SERVER_PORT}")
    print(f"Using Chrome at: {CHROME_PATH}")
    
    uvicorn.run(app, host="127.0.0.1", port=SERVER_PORT)