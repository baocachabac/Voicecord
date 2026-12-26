import asyncio
import json
import os
import re

import requests
import websockets

TOKEN = re.sub(r"\s+", "", os.environ.get("TOKEN", ""))
TOKEN = re.sub(r"^(Bot|Bearer)", "", TOKEN, flags=re.IGNORECASE)

GUILD_ID = int((os.environ.get("GUILD_ID") or "0").strip() or 0)
CHANNEL_ID = int((os.environ.get("CHANNEL_ID") or "0").strip() or 0)

STATUS = (os.environ.get("STATUS") or "online").strip().lower()
SELF_MUTE = (os.environ.get("SELF_MUTE") or "true").lower() == "true"
SELF_DEAF = (os.environ.get("SELF_DEAF") or "false").lower() == "true"

API = "https://discord.com/api/v10"
GATEWAY = "wss://gateway.discord.gg/?v=10&encoding=json"

VALID_STATUS = {"online", "dnd", "idle", "invisible"}


def log(*args):
    print(*args, flush=True)


def check_token():
    if not TOKEN:
        log("Missing TOKEN")
        raise SystemExit(1)

    res = requests.get(
        f"{API}/users/@me",
        headers={"Authorization": TOKEN},
        timeout=15,
    )
    log(f"Token check status={res.status_code}")
    if res.status_code != 200:
        log("Invalid token!")
        raise SystemExit(1)

    user = res.json()
    log(f"Logged in as {user['username']} ({user['id']})!")


async def heartbeat(ws, interval):
    try:
        while not ws.closed:
            await asyncio.sleep(interval / 1000)
            if ws.closed:
                break
            await ws.send(json.dumps({"op": 1, "d": None}))
    except Exception:
        return


async def main():
    async with websockets.connect(GATEWAY, max_size=10 * 1024 * 1024) as ws:
        hello = json.loads(await ws.recv())
        hb_interval = hello["d"]["heartbeat_interval"]

        hb_task = asyncio.create_task(heartbeat(ws, hb_interval))
        try:
            await ws.send(json.dumps({
                "op": 2,
                "d": {
                    "token": TOKEN,
                    "properties": {
                        "$os": "windows",
                        "$browser": "chrome",
                        "$device": "pc",
                    },
                    "presence": {
                        "status": STATUS if STATUS in VALID_STATUS else "online",
                        "afk": False,
                    },
                },
            }))

            while True:
                event = json.loads(await ws.recv())
                if event.get("t") == "READY":
                    log("Gateway READY")
                    break

            if GUILD_ID and CHANNEL_ID:
                await ws.send(json.dumps({
                    "op": 4,
                    "d": {
                        "guild_id": GUILD_ID,
                        "channel_id": CHANNEL_ID,
                        "self_mute": SELF_MUTE,
                        "self_deaf": SELF_DEAF,
                    },
                }))
                log(f"Sent voice state to {GUILD_ID}/{CHANNEL_ID}")
            else:
                log("Không có GUILD_ID/CHANNEL_ID, chỉ giữ online.")

            while True:
                try:
                    await ws.recv()
                except websockets.exceptions.ConnectionClosed:
                    log("Disconnected (ConnectionClosed), reconnecting...")
                    break

        finally:
            hb_task.cancel()
            try:
                await hb_task
            except asyncio.CancelledError:
                pass


async def run():
    check_token()
    while True:
        try:
            await main()
        except Exception as e:
            log("Error:", repr(e))
            await asyncio.sleep(5)


asyncio.run(run())
