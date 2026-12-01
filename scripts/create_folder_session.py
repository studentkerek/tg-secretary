"""Run only on your own computer. Never share the generated session or login code."""
import asyncio, getpass
from telethon import TelegramClient
from telethon.sessions import StringSession
async def main():
    api_id=int(input('Telegram API ID: ')); api_hash=getpass.getpass('API hash: ')
    async with TelegramClient(StringSession(),api_id,api_hash) as client:
        me=await client.get_me()
        print('Telegram owner ID:',me.id)
        print('Private session for TG_FOLDER_SESSION (keep secret):')
        print(client.session.save())
if __name__=='__main__': asyncio.run(main())
