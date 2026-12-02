"""Conservative owner-only review for corrections and historical orders."""
import re, time
from . import order_flow as flow

# Deliberately broad: false positives are reviewed by the owner, not charged.
REVISION = re.compile(r"xato|hato|qate|qáte|қәте|кате|хато|ҳато|ошиб|опечат|исправ|передел|доработ|коррек|поправ|редакт|t[uú]zet|t[uú]w[ıi]?r[ıi]?la|t[uú]wr[ıi]la|t[uú]wrla|t[oó]g['‘]?r[il]+a|to'g'ril|togirla|to'g'irla|tog'rila|tahrirla|түзет|тузет|туўырла|туўрыла|тууырла|туырла|дурысла|дұрысла|тўғ[ир]+ла|туг[ир]+ла|қайта\s+исле|qayta\s+is(h)?la|qayta\s+isle|qayta\s+qil|переработ|avvalgi|oldingi|ald[ıi]n[ǵg]ı|алдынғы|алдынги|кешеги|kechagi|keshegi|keşegi|предыдущ|прошл[ыо]|ранее|стар[ыо]|аввалги|олдинги|кечаги",re.I)
NEW = re.compile(r"\b(?:yangi|yana\s+bitta|yana\s+bir|boshqa|ja[ńn]a|taza|таза|жаңа|жа[нң]а|жа[ңн]а|янги|бошқа|нов\w+|ещ[её]\s+один|друг\w+)\b",re.I)

def is_revision(text):
    v=flow.norm(text)
    # "Like yesterday, for another student" is a new order, not a correction.
    likeness=r"кешеги(?:дей|дегидей)|keshegi(?:dey|degi)|kechagi(?:dek|day)|как\s+вчера|алдынғыдай|aldınǵıday"
    if re.search(likeness,v):
        v=re.sub(likeness,'',v)
    return bool(REVISION.search(v))
def explicit_new(text,fields): return bool(NEW.search(flow.norm(text)) and fields.get('service') and fields.get('quantity') and not is_revision(text))

def migrate(c):
    c.execute('''CREATE TABLE IF NOT EXISTS studio_manual_requests(id INTEGER PRIMARY KEY AUTOINCREMENT,conn_id TEXT NOT NULL,chat_id TEXT NOT NULL,order_id INTEGER,customer TEXT NOT NULL,reason TEXT NOT NULL,sample TEXT NOT NULL,last_message_id INTEGER NOT NULL,created INTEGER NOT NULL,updated INTEGER NOT NULL,notified INTEGER DEFAULT 0,state TEXT DEFAULT 'open')''')
    c.execute("DROP INDEX IF EXISTS studio_manual_open")
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS studio_manual_open_order ON studio_manual_requests(conn_id,chat_id,COALESCE(order_id,0)) WHERE state='open'")

def pending(c,cid,chat):
    return c.execute("SELECT 1 FROM studio_manual_requests WHERE conn_id=? AND chat_id=? AND state='open'",(cid,str(chat))).fetchone() is not None

def record(c,event,name,reason,order_id=None):
    now=int(time.time()); cid=event['conn_id']; chat=str(event['chat_id']); mid=event['id']
    c.execute("""INSERT INTO studio_manual_requests(conn_id,chat_id,order_id,customer,reason,sample,last_message_id,created,updated) VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(conn_id,chat_id,COALESCE(order_id,0)) WHERE state='open' DO UPDATE SET order_id=excluded.order_id,reason=excluded.reason,sample=excluded.sample,last_message_id=excluded.last_message_id,updated=excluded.updated,notified=0 WHERE excluded.last_message_id>studio_manual_requests.last_message_id""",(cid,chat,order_id,name,reason,event['content'][:2000],mid,now,now))
    c.execute('INSERT OR IGNORE INTO order_events VALUES(?,?)',(mid,now))

def decision(text,fields,current=None,previous=None,historical=False):
    if is_revision(text): return 'Tuzatish yoki eski ish bo‘yicha so‘rov; faqat egasi ko‘rib chiqadi.'
    return ''


def pending_order(c,order_id):
    return c.execute("SELECT 1 FROM studio_manual_requests WHERE order_id=? AND state='open'",(order_id,)).fetchone() is not None


def is_status_question(text):
    return bool(re.search(r"\b(?:tayyormi|tayyormı|tayyarmi|tayınba|tayarma|taýarma|tayarma|tayyor\s+bo['‘]?ldimi|tayyor\s+boldimi|tayyor\s+bo['‘]?ldingizmi|тай[её]рми|таярма|таяр\s+болдыма|готов[оаы]?\s*\?|когда\s+будет\s+готов|qashan\s+tay[ay]r|qachon\s+tayyor)\b",flow.norm(text)))
