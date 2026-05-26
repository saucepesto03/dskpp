import asyncio
import os
import sys
import json
import aiohttp
from pathlib import Path

async def get_and_save_cookies(server_url, cookie_file_path):
    for attempt in range(5):
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(server_url) as response:
                    response.raise_for_status()
                    cookies_data = await response.json()

            cookies_to_save = {
                'cookies': cookies_data.get('cookies', {}),
                'user_agent': cookies_data.get('user_agent', '')
            }

            # Создаем директорию для cookies
            cookie_path = Path(cookie_file_path)
            cookie_path.parent.mkdir(parents=True, exist_ok=True)
            
            with open(cookie_file_path, 'w', encoding='utf-8') as f:
                json.dump(cookies_to_save, f, indent=4, ensure_ascii=False)

            print(f"✅ Cookies saved to {cookie_file_path}")
            return True

        except aiohttp.ClientConnectionError:
            if attempt < 4:
                print(f"⚠️ Connection attempt {attempt + 1} failed, retrying...")
                await asyncio.sleep(5)
            else:
                print("❌ Failed to connect to server")
                raise
        except Exception as e:
            print(f"❌ Error: {e}")
            return False
    return False


async def run_server_background():
    """Запускаем server_.py в фоне"""
    script_dir = Path(__file__).parent
    server_script = script_dir / "server.py"
    
    if not server_script.exists():
        print(f"❌ Server script not found: {server_script}")
        return None
    
    try:
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            str(server_script),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(script_dir),
        )
        return process
    except Exception as e:
        print(f"❌ Failed to start server: {e}")
        return None


async def main():
    print("🚀 Starting cookie acquisition...")
    print("=" * 50)
    
    # Запускаем сервер
    server_process = await run_server_background()
    
    if not server_process:
        print("❌ Failed to start server")
        sys.exit(1)
    
    # Ждем запуска сервера
    print("⏳ Waiting for server to start...")
    await asyncio.sleep(8)
    
    # Получаем cookies
    server_url = "http://127.0.0.1:8021/cookies?url=https://chat.deepseek.com"
    cookie_file = "dsk/dsk/cookies.json"
    
    success = await get_and_save_cookies(server_url, cookie_file)
    
    # Останавливаем сервер
    server_process.terminate()
    try:
        await asyncio.wait_for(server_process.wait(), timeout=5)
    except asyncio.TimeoutError:
        server_process.kill()
    
    if success:
        print("\n✅ Successfully obtained cookies!")
        print(f"📁 Cookies saved to: {cookie_file}")
    else:
        print("\n❌ Failed to obtain cookies")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())