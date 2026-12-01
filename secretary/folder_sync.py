"""Opt-in Telegram user-session folder sync. Never sends messages or changes other folders."""
import asyncio, os, logging
log=logging.getLogger(__name__)

async def sync(client, name, leads, functions, types, mark):
    result=await client(functions.messages.GetDialogFiltersRequest())
    filters=getattr(result,'filters',result)
    def title(f):
        t=getattr(f,'title',''); return getattr(t,'text',t)
    matches=[f for f in filters if title(f)==name]
    if len(matches)>1: raise ValueError('Duplicate folder name')
    folder=matches[0] if matches else None
    if folder is not None and not isinstance(folder,types.DialogFilter): raise ValueError('Use a private, non-shared folder')
    existing=list(folder.include_peers) if folder else []
    ids={getattr(p,'user_id',None) for p in existing}
    excluded={getattr(p,'user_id',None) for p in folder.exclude_peers} if folder else set()
    new=[]; added=[]
    # Refresh the owner's dialog entity cache once for unknown peers.
    await client.get_dialogs(limit=None)
    for lead in leads:
        chat=int(lead['chat_id'])
        if chat in excluded: mark(lead['chat_id'],'excluded'); continue
        if chat in ids: mark(lead['chat_id'],'synced'); continue
        try: peer=await client.get_input_entity(types.PeerUser(chat))
        except (ValueError,TypeError): continue
        if not isinstance(peer,types.InputPeerUser) or peer.user_id!=chat: continue
        new.append(peer); added.append(lead['chat_id']); ids.add(chat)
    if not new: return
    if folder is None:
        used={getattr(f,'id',0) for f in filters}; fid=next(i for i in range(2,256) if i not in used)
        folder=types.DialogFilter(id=fid,title=types.TextWithEntities(text=name,entities=[]),pinned_peers=[],include_peers=new,exclude_peers=[])
    else: folder.include_peers=existing+new
    if not await client(functions.messages.UpdateDialogFilterRequest(id=folder.id,filter=folder)):
        raise RuntimeError('Telegram did not confirm folder update')
    for chat in added: mark(chat,'synced')

async def worker(meta, rows, write, setmeta, owner_id):
    while True:
        client=None
        try:
            if meta('folder_sync')=='on':
                env=[os.environ.get(k) for k in ('TG_FOLDER_API_ID','TG_FOLDER_API_HASH','TG_FOLDER_SESSION')]
                if not all(env): setmeta('folder_health','Telegram akkaunt ulanishi sozlanmagan')
                else:
                    leads=rows("SELECT chat_id FROM customer_inbox WHERE status='new' AND folder_state='pending' ORDER BY first_seen LIMIT 20")
                    if leads:
                        from telethon import TelegramClient, functions, types
                        from telethon.sessions import StringSession
                        client=TelegramClient(StringSession(env[2]),int(env[0]),env[1],request_retries=1,connection_retries=1)
                        await client.connect()
                        me=await client.get_me()
                        if not me or me.bot or me.id!=owner_id: raise ValueError('Wrong Telegram owner account')
                        def mark(chat,state): write('UPDATE customer_inbox SET folder_state=? WHERE chat_id=?',(state,chat))
                        await sync(client,meta('folder_name') or 'Mijozlar',leads,functions,types,mark)
                        setmeta('folder_health','Sinxronlash tekshirildi; topilmagan chatlar qayta uriniladi')
                    else: setmeta('folder_health','Kutilayotgan yangi chat yo‘q')
        except asyncio.CancelledError: raise
        except Exception as e:
            setmeta('folder_health','Sinxronlash xatosi: '+type(e).__name__+'; qayta uriniladi')
            log.warning('Folder synchronization failed: %s',type(e).__name__)
        finally:
            if client:
                try: await client.disconnect()
                except Exception: pass
        await asyncio.sleep(30)
