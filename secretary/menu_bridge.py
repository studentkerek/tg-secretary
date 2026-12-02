"""Telegram Business inline wizard. The Mini App injects its owner-only storage."""
import asyncio, logging, time, re
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from . import customer_menu as menu, db, handlers, order_flow as flow, ai_studio as studio, customer_media, revision_guard as guard, customer_inbox as inbox, llm
from .config import settings
log=logging.getLogger(__name__)

class Bridge:
    def __init__(self,app): self.a=app; self.locks={}
    def lock(self,cid,chat): return self.locks.setdefault((cid,str(chat)),asyncio.Lock())
    async def allowed(self,cid,chat,ctx):
        if self.a.meta('menu_enabled')=='off' or self.a.meta('auto_orders')=='off' or await db.get_state_bool('approval_mode'): return False
        conn=await handlers._connection(ctx,cid)
        if not conn or not conn['is_enabled'] or not conn['can_reply'] or await handlers._reply_blocked(cid,chat,int(time.time())): return False
        override=await db.get_override(conn_id=cid,chat_id=chat)
        return (override or {}).get('relationship') not in inbox.PRIVATE_RELATIONSHIPS and not self.a.rows("SELECT 1 FROM customer_inbox WHERE chat_id=? AND status='excluded'",(str(chat),))
    def mark(self,cid,chat):
        # Worker may already have marked these messages. No replay as free-form orders.
        events=self.a.rows("SELECT id FROM messages WHERE conn_id=? AND chat_id=? AND id>?",(cid,chat,self.a.baseline()),settings.db_path)
        with self.a.connect() as c: c.executemany('INSERT OR IGNORE INTO order_events VALUES(?,?)',[(x['id'],int(time.time())) for x in events])
    def current(self,cid,chat):
        with self.a.connect() as c: return menu.get(c,cid,chat)
    def has_open(self,cid,chat):
        return bool(self.a.rows("SELECT 1 FROM orders WHERE conn_id=? AND chat_id=? AND status='negotiating' AND COALESCE(archived,0)=0 AND COALESCE(studio_closed,0)=0",(cid,str(chat))))
    async def send(self,ctx,cid,chat,text,s=None):
        markup=None
        if s:
            with self.a.connect() as c: text,rows=menu.view(s,menu.menu_rates(c))
            markup=InlineKeyboardMarkup([[InlineKeyboardButton(label,callback_data='sk9:'+s['token']+':'+act) for label,act in row] for row in rows])
        sent=await ctx.bot.send_message(chat_id=chat,business_connection_id=cid,text=text,reply_markup=markup)
        if s and s['step']=='confirm':
            with self.a.connect() as c:
                cur=menu.get(c,cid,chat)
                if cur and cur['token']==s['token']:
                    cur['data']['quote_delivered']=True
                    c.execute('UPDATE customer_menu SET data=? WHERE token=?',(__import__('json').dumps(cur['data'],ensure_ascii=False),s['token']))
        await db.append_message(conn_id=cid,chat_id=chat,role='assistant',content=text,tg_message_id=sent.message_id,via_bot=True)
    def remember_customer(self,c,cid,chat,name,text):
        now=int(time.time())
        c.execute("INSERT INTO customer_inbox(chat_id,conn_id,name,first_seen,last_seen,sample) VALUES(?,?,?,?,?,?) ON CONFLICT(chat_id) DO UPDATE SET last_seen=excluded.last_seen,sample=excluded.sample",(str(chat),cid,name[:180],now,now,text[:500]))
    async def start(self,ctx,cid,chat):
        if self.has_open(cid,chat): raise ValueError('open order')
        with self.a.connect() as c: s=menu.open_menu(c,cid,chat)
        await self.send(ctx,cid,chat,'',s)
    async def advance(self,ctx,cid,chat,s,action,name,typed=False):
        message=None; nxt=None
        with self.a.connect() as c:
            if not typed and s['step']=='service' and action in ('prev','next'):
                d=dict(s['data']); d['page']=max(0,min((len(d['rate_codes'])-1)//20,int(d.get('page',0))+(1 if action=='next' else -1))); nxt=menu.save(c,cid,chat,'service',d)
            elif s['step']=='confirm' and ((not typed and action=='yes') or (typed and studio.exact_yes(action))):
                oid,queued=menu.accept(c,s,studio.model_name(),self.a.meta('studio_auto')=='on',studio.configured(),self.a.meta('studio_require_paid')=='on')
                message=f'Buyırtpańız #{oid} qabıl etildi. '+('Tayarlaw ushın náwbetke qoyıldı.' if queued else 'Berdimurat buyırtpańızdı kórip shıǵadı.')
            elif (not typed and action in ('cancel','edit','owner','other','free')) or (typed and re.search(flow.REFUSAL,flow.norm(action)) and s['step']=='confirm'):
                if typed: action='cancel'
                menu.cancel_quote(c,s)
                if action=='edit': nxt=menu.open_menu(c,cid,chat)
                elif action=='cancel': message='Buyırtpa biykarlandı. Jańa buyırtpa ushın /menu dep jazıń.'
                elif action=='owner': message='Berdimurat penen usı chatte baylanısıń.'
                elif action=='free': message='Tapsırmańızdı usı chatta jazıń yamasa súwret jiberiń.'
                else:
                    self.remember_customer(c,cid,chat,name,'Basqa xızmet')
                    message='Qanday xızmet kerek ekenin jazıń yamasa tapsırmanıń súwretin jiberiń.'
            else:
                # Never read an attachment as consent; retain readable task as topic + notes.
                media=customer_media.decode(action) if typed else None
                if media:
                    if media.get('category')=='receipt': message='Tólemdi Berdimurat tekseredi. Buyırtpa maǵlıwmatların kiritiwdi dawam etiń.'
                    elif media.get('category')=='task' and s['step'] in ('topic','notes'):
                        d=dict(s['data']); excerpt='\n'.join(filter(None,[media.get('visible_text'),media.get('notes')]))[:1800]
                        if s['step']=='topic':
                            d['topic']=(media.get('topic') or excerpt)[:500]; d['notes']=excerpt; nxt=menu.save(c,cid,chat,'language',d)
                        else:
                            d['notes']='\n'.join(filter(None,[d.get('notes'),excerpt]))[:2000]; nxt=menu.create_quote(c,s,d,name)
                    else: message='Súwretti aldım. Házir soralǵan maǵlıwmattı jazıń, yamasa anıǵıraq súwret jiberiń.'
                else:
                    step,d=menu.advance(s,action,menu.menu_rates(c),typed=typed)
                    if step=='notes' and s['data'].get('notes'): d['notes']=s['data']['notes']
                    if step=='complete':
                        if s['data'].get('notes'): d['notes']='\n'.join(filter(None,[s['data']['notes'],d.get('notes')]))[:2000]
                        nxt=menu.create_quote(c,s,d,name)
                    else: nxt=menu.save(c,cid,chat,step,d)
                    if s['step']=='service': self.remember_customer(c,cid,chat,name,d.get('label','Buyırtpa'))
        await self.send(ctx,cid,chat,message or '',nxt)
    async def text(self,ctx,msg,cid,chat,text):
        if not await self.allowed(cid,chat,ctx): return False
        async with self.lock(cid,chat):
            s=self.current(cid,chat)
            if not menu.active(s):
                if not menu.offer(text) or self.has_open(cid,chat): return False
                if not re.fullmatch(r'(?i)\s*(?:/menu|menu|menyu|меню|buyırtpa|buyurtpa|буйыртпа|xızmetler|хызметлер)\s*',text) and self.a.meta('menu_auto')=='off': return False
                self.mark(cid,chat); await self.start(ctx,cid,chat); return True
            if guard.is_revision(text) or guard.is_status_question(text) or (s['step']=='service' and not menu.offer(text)):
                # Free-form requests continue through the original V8.5 pipeline.
                with self.a.connect() as c: menu.cancel_quote(c,s)
                # The worker may already have advanced its cursor during the menu.
                # Reprocess the latest actual user event through the regular order path.
                async with self.a.FLOW_LOCK:
                    pending=self.a.rows(self.a.EVENT_SELECT+' WHERE m.conn_id=? AND m.chat_id=? AND m.role="user" AND m.content=? ORDER BY m.id DESC LIMIT 1',(cid,chat,text),settings.db_path)
                    if pending: await self.a.process_event(pending[0])
                return False
            if s['step']=='service' and menu.offer(text): self.mark(cid,chat); await self.send(ctx,cid,chat,'',s); return True
            if not customer_media.decode(text) and llm._pay_customer_claim(text):
                self.mark(cid,chat); await self.send(ctx,cid,chat,'Tólemdi Berdimurat tekseredi.'); return True
            if s['step']=='confirm' and not studio.exact_yes(text) and not re.search(flow.REFUSAL,flow.norm(text)):
                # Ambiguous messages cannot authorize the quote; let owner or customer revise.
                self.mark(cid,chat); await self.send(ctx,cid,chat,'',s); return True
            self.mark(cid,chat)
            try: await self.advance(ctx,cid,chat,s,text,handlers._contact_name(msg),typed=True)
            except ValueError: await self.send(ctx,cid,chat,'',s)
            return True
    async def callback(self,update,ctx):
        q=update.callback_query
        if not q: return
        m=q.message; cid=getattr(m,'business_connection_id',None); chat=getattr(getattr(m,'chat',None),'id',None)
        # Fail closed if Telegram does not identify the business message/chat.
        if not cid or not chat or q.from_user.id!=chat or q.from_user.id==settings.owner_user_id:
            await q.answer('Bul túyme bul chat ushın emes.',show_alert=True); return
        if not await self.allowed(cid,chat,ctx): await q.answer('Házir buyırtpa qabıllaw toqtatılǵan.',show_alert=True); return
        async with self.lock(cid,chat):
            s=self.current(cid,chat)
            _,token,action=q.data.split(':',2)
            if not menu.active(s) or s['token']!=token:
                await q.answer('Bul túyme eskirgen. /menu dep jazıń.',show_alert=True); return
            await q.answer()
            try: await self.advance(ctx,cid,chat,s,action,q.from_user.full_name)
            except ValueError:
                await self.send(ctx,cid,chat,'Maǵlıwmat ózgergen. /menu dep jazıp, qaytadan baslań.')
                with self.a.connect() as c: menu.cancel_quote(c,s)
            except Exception: log.exception('MENU_CALLBACK_FAILED')
