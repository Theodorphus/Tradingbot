#!/usr/bin/env python
"""Print your Telegram chat id so you can put it in .env.

Steps:
  1. Create a bot: message @BotFather, send /newbot, copy the token.
  2. Put the token in .env as TELEGRAM_BOT_TOKEN=...
  3. Open your new bot in Telegram and send it any message (e.g. "hi").
  4. Run:  python get_telegram_chat_id.py
  5. Paste the printed id into .env as TELEGRAM_CHAT_ID=...
"""

import os
import sys

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

import requests


def main():
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        print("TELEGRAM_BOT_TOKEN is not set in .env. Add it first (from @BotFather).")
        sys.exit(1)

    url = f"https://api.telegram.org/bot{token}/getUpdates"
    try:
        resp = requests.get(url, timeout=10)
        data = resp.json()
    except Exception as e:
        print(f"Failed to reach Telegram: {e}")
        sys.exit(1)

    if not data.get("ok"):
        print(f"Telegram error: {data}")
        print("Is the bot token correct?")
        sys.exit(1)

    updates = data.get("result", [])
    if not updates:
        print(
            "No messages found. Open your bot in Telegram and send it a message "
            "(any text), then run this again."
        )
        sys.exit(0)

    # Collect distinct chats that have messaged the bot.
    chats = {}
    for upd in updates:
        msg = upd.get("message") or upd.get("edited_message") or {}
        chat = msg.get("chat")
        if chat:
            chats[chat["id"]] = chat.get("username") or chat.get("first_name") or "(unknown)"

    if not chats:
        print("Got updates but no chat messages. Send your bot a plain text message and retry.")
        sys.exit(0)

    print("Found chat id(s):")
    for cid, name in chats.items():
        print(f"  {cid}   ({name})")
    print("\nPaste the id into .env as:  TELEGRAM_CHAT_ID=<id>")


if __name__ == "__main__":
    main()
