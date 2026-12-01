"""Customer inbox, independent of whether a price has been agreed."""
import re, time
from .order_flow import norm

PRIVATE_RELATIONSHIPS={'family','partner','close','innercircle','friend','bff','gf','work','close_friend'}
INTENT=r'kerak|kerek|керек|керак|исле|isle|ishla|tayyor|таяр|тайёр|нуж|сдела|подготов|narx|qancha|qansha|қанша|канша|цена|сколько|buyurt|буйырт|заказ|yozib|jazıp|жазып|напиш'

def migrate(c):
    c.execute('''CREATE TABLE IF NOT EXISTS customer_inbox(chat_id TEXT PRIMARY KEY, conn_id TEXT NOT NULL, name TEXT NOT NULL, username TEXT DEFAULT '', first_seen INTEGER NOT NULL,last_seen INTEGER NOT NULL, sample TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'new', notified INTEGER DEFAULT 0, folder_state TEXT DEFAULT 'pending')''')

def qualifies(event, fields):
    if event.get('role')!='user' or event.get('deleted_at') or event.get('relationship') in PRIVATE_RELATIONSHIPS or event.get('paused') or fields.get('payment_claim'): return False
    if not str(event.get('chat_id','')).isdigit() or int(event['chat_id'])<=0: return False
    return bool((fields.get('service') or fields.get('unknown_service')) and (fields.get('quantity') or re.search(INTENT,norm(event.get('content','')))))

def record(c,event,fields,name,username=''):
    if not qualifies(event,fields): return False
    now=int(time.time()); chat=str(event['chat_id'])
    c.execute('''INSERT INTO customer_inbox(chat_id,conn_id,name,username,first_seen,last_seen,sample) VALUES(?,?,?,?,?,?,?) ON CONFLICT(chat_id) DO UPDATE SET name=excluded.name, username=excluded.username,last_seen=excluded.last_seen,sample=excluded.sample''',(chat,event['conn_id'],name[:180],username[:100],now,now,event['content'][:500]))
    return True
