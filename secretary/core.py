import re, json, sqlite3, time, unicodedata, os
from pathlib import Path
from contextlib import contextmanager
from dotenv import load_dotenv
load_dotenv()
BASE = Path(os.getenv('DB_PATH','./secretary.db')).resolve().parent
PATH = BASE / 'student_kerek_v10.db'
RATES = [('referat','Referat','bet',1000),('referat_special','Matematika / qoraqalpoq tili referati','bet',1200),('kurs','Kurs ishi','bet',3000),('ppt','Prezentatsiya','slayd',1000),('ppt_complex','Murakkab prezentatsiya','slayd',1500),('maqola','Maqola','bet',10000),('tezis','Tezis','bet',7000),('crossword','Krossvord','savol',1000),('metod','Metodlar to‘plami','dona',20000),('lesson','Dars ishlanmasi','dona',25000),('guide','Metodik qo‘llanma','dona',250000),('retrain','Qayta tayyorlash','dona',45000)]
DEFAULTS={'mode':'review','delay':'15','cooldown':'15','notifications':'on','style':'','examples':'','offset':'0','migration':'','max_daily':'150','push':'on'}
FIELDS=('service','topic','quantity','language','deadline','notes','extra_codes')
@contextmanager
def db():
    PATH.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(PATH,timeout=10);c.row_factory=sqlite3.Row
    try:
        with c: yield c
    finally:c.close()
def now():return int(time.time())
def rows(c,q,p=()):return [dict(x) for x in c.execute(q,p)]
def one(c,q,p=()):
    r=c.execute(q,p).fetchone();return dict(r) if r else None
def get(c,k):
    r=one(c,'SELECT value FROM settings WHERE key=?',(k,));return r['value'] if r else DEFAULTS.get(k,'')
def put(c,k,v):c.execute('INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(k,str(v)))
def init():
    with db() as c:
        c.executescript('''PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
        CREATE TABLE IF NOT EXISTS rates(code TEXT PRIMARY KEY,name TEXT,unit TEXT,price INTEGER,active INTEGER DEFAULT 1);
        CREATE TABLE IF NOT EXISTS extras(code TEXT PRIMARY KEY,name TEXT,price INTEGER,active INTEGER DEFAULT 1);
        CREATE TABLE IF NOT EXISTS chats(id TEXT PRIMARY KEY,conn TEXT,peer INTEGER,name TEXT,username TEXT,updated INTEGER,owner_at INTEGER DEFAULT 0,rev INTEGER DEFAULT 0,mode TEXT DEFAULT 'inherit',stage TEXT DEFAULT 'idle',details TEXT DEFAULT '{}',quote TEXT DEFAULT '',quote_rev INTEGER DEFAULT 0,reason TEXT DEFAULT '',due INTEGER DEFAULT 0,unseen INTEGER DEFAULT 1);
        CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT,chat TEXT,mid INTEGER,role TEXT,text TEXT,media TEXT DEFAULT '',created INTEGER,UNIQUE(chat,mid,role));
        CREATE TABLE IF NOT EXISTS drafts(id INTEGER PRIMARY KEY AUTOINCREMENT,chat TEXT,rev INTEGER,text TEXT,quote TEXT DEFAULT '',state TEXT DEFAULT 'pending',created INTEGER);
        CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY AUTOINCREMENT,chat TEXT,name TEXT,service TEXT,topic TEXT,quantity INTEGER,unit TEXT,language TEXT,deadline TEXT,notes TEXT,total INTEGER,paid INTEGER DEFAULT 0,status TEXT DEFAULT 'new',created INTEGER,quote_key TEXT UNIQUE,archived INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT,chat TEXT,detail TEXT,created INTEGER);
        CREATE TABLE IF NOT EXISTS calls(day TEXT PRIMARY KEY,n INTEGER);
        CREATE TABLE IF NOT EXISTS legacy_orders(id INTEGER PRIMARY KEY,payload TEXT);
        ''')
        from . import appapi
        appapi.migrate(c)
        c.executemany('INSERT OR IGNORE INTO settings VALUES(?,?)',DEFAULTS.items())
        c.executemany('INSERT OR IGNORE INTO rates(code,name,unit,price) VALUES(?,?,?,?)',RATES)
        c.executemany('INSERT OR IGNORE INTO extras(code,name,price) VALUES(?,?,?)',[('screens','Skrinshotlar',2000),('formula','Murakkab formulalar',2000),('footnote','Maxsus snoskalar',1500),('design','Maxsus dizayn',1500)])
        if not get(c,'migration'):
            old=BASE/'student_kerek.db'
            if old.exists():
                try:
                    with sqlite3.connect(f'file:{old}?mode=ro',uri=True) as o:
                        o.row_factory=sqlite3.Row
                        for r in o.execute('SELECT code,name,unit,price FROM rates'):
                            if isinstance(r['price'],int) and 0<=r['price']<=100000000: c.execute('INSERT INTO rates(code,name,unit,price) VALUES(?,?,?,?) ON CONFLICT(code) DO UPDATE SET name=excluded.name,unit=excluded.unit,price=excluded.price',tuple(r))
                        for r in o.execute('SELECT * FROM orders'):
                            c.execute('INSERT OR IGNORE INTO legacy_orders VALUES(?,?)',(r['id'],json.dumps(dict(r),ensure_ascii=False,default=str)))
                    put(c,'migration','imported')
                except Exception as e: put(c,'migration','error:'+type(e).__name__)
            else:put(c,'migration','no old database')
def event(c,kind,chat='',detail=''):
    c.execute('INSERT INTO events(kind,chat,detail,created) VALUES(?,?,?,?)',(kind,chat,str(detail)[:400],now()))
def norm(s):return re.sub(r'[^\w]+',' ',unicodedata.normalize('NFKC',s or '').casefold()).strip()
def consent(text):
    n=norm(text).replace('ʼ','').replace('’','')
    if re.search(r'\b(no|not|нет|не|жоқ|жок|және|кейин|keyin|biraq|бирақ|lekin|лекин|потом|later|но|қанша|неше|qansha)\b',n) or '?' in text:return False
    compact=n.replace(' ','')
    return text.strip() in ('👍','✅') or compact in {'awa','aŭa','aua','аўа','ауа','да','yes','ha','xa','ҳа','ха','ok','ок','ислейберин','ислейбериң','ислейберын','ислепберин','ислепбериң','аўаислейбериң','ауаислейберин','ауаислейбериң','ауаислейберын','аўаислейберын','аўаислейберин','аўаислепбериң','ауаислепбериң','ауаислепберин','ислейверин','ислейберинг','isleyberin','isleyberiń','awaisleyberiń','awaisleyberin','islepberin','islepberiń','bóldiisleyberiń','boldiisleyberin','bоldiishlaybering','boldiishlaybering','bo ldiishlaybering'.replace(' ',''),'ishlaybering','haishlaybering','даделайте','даначинайте','начинайте','делайте','согласен','согласна','келистик','келістик','келистим','kelistik','kelishdik','roziman','согласовано'}
def closing(text):
    return norm(text).replace(' ','') in {'рахмет','рақмет','рахмат','спасибо','благодарю','thanks','thankyou','rahmet','raxmet','raqmet','rahmat','яхшы','жақсы','жаксы','jaqsı','jaqsi','yaxshi','хорошо','понятно','тушунарли','tushunarli','түсиникли','тусиникли','түсінікли','túsinikli'} or text.strip() in ('🙏','👌')

def clean_details(old,patch):
    d={k:v for k,v in old.items() if k in FIELDS}
    if not isinstance(patch,dict):return d
    for k in FIELDS:
        v=patch.get(k)
        if k=='quantity':
            if type(v) is int and 1<=v<=1000:d[k]=v
        elif k=='extra_codes':
            if isinstance(v,list):d[k]=[x[:80] for x in v[:8] if isinstance(x,str)]
        elif isinstance(v,str) and v.strip():d[k]=v.strip()[:1500 if k=='notes' else 250]
    return d
def make_quote(c,d):
    if not all(d.get(k) for k in ('service','topic','quantity','language','deadline')):return None
    if type(d['quantity']) is not int or not 1<=d['quantity']<=1000:return None
    rate=one(c,'SELECT * FROM rates WHERE code=? AND active=1',(d['service'],))
    if not rate or not rate['price']:return None
    base=rate['price']*d['quantity']; ids=set(d.get('extra_codes',[])); ex=rows(c,'SELECT * FROM extras WHERE active=1'); add=min(sum(x['price'] for x in ex if x['code'] in ids),base//5,5000)
    return {**d,'service_name':rate['name'],'unit':rate['unit'],'unit_price':rate['price'],'base':base,'extra':add,'total':base+add}
def quote_text(q,lang):
    n=f"{q['total']:,}".replace(',',' '); a=f"{q['extra']:,}".replace(',',' ')
    if lang=='kk-cyrl':return f'{n} сум болады'+(f' (қосымша талаплар ушын {a} сум қосылды)' if q['extra'] else '')+'. Ислей берейин бе?'
    if lang=='kk':return f'{n} sum boladı'+(f' (qosımsha talaplar ushın {a} sum qosıldı)' if q['extra'] else '')+'. Isley bereyin be?'
    if lang=='ru':return f'{n} сум'+(f', включая {a} за дополнительные требования' if q['extra'] else '')+'. Оформляем заказ?'
    if lang=='uz':return f'{n} so‘m bo‘ladi'+(f' (qo‘shimcha talablar uchun {a} so‘m)' if q['extra'] else '')+'. Ishlayveraymi?'
    if lang=='en':return f'{n} UZS'+(f', including {a} for extras' if q['extra'] else '')+'. Shall we confirm the order?'
    return ''
def accept(c,ch):
    if ch['stage']!='quoted' or not ch['quote']:return None
    q=json.loads(ch['quote']); key=f"{ch['id']}:{ch['quote_rev']}"
    from .appapi import parse_due
    t=now()
    cur=c.execute('INSERT OR IGNORE INTO orders(chat,name,service,topic,quantity,unit,language,deadline,notes,total,created,quote_key,due) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(ch['id'],ch['name'],q['service_name'],q['topic'],q['quantity'],q['unit'],q['language'],q['deadline'],q.get('notes',''),q['total'],t,key,parse_due(q['deadline'],t)))
    c.execute("UPDATE chats SET stage='accepted',quote='',details='{}',reason='' WHERE id=?",(ch['id'],));return cur.lastrowid if cur.rowcount else None


def explicit_consent(text):
    # A plain 'yes' is not enough after an unrelated question.
    return consent(text) and norm(text).replace(' ','') not in {'awa','aŭa','aua','аўа','ауа','да','yes','ha','xa','ҳа','ха','ok','ок'} and text.strip() not in ('👍','✅')

def estimate(c,d):
    if type(d.get('quantity')) is not int or not 1<=d['quantity']<=1000:return None
    r=one(c,'SELECT * FROM rates WHERE code=? AND active=1',(d.get('service',''),))
    if not r or not r['price']:return None
    base=r['price']*d['quantity'];ids=set(d.get('extra_codes',[]));extra=min(sum(x['price'] for x in rows(c,'SELECT * FROM extras WHERE active=1') if x['code'] in ids),base//5,5000)
    return {'total':base+extra,'base':base,'extra':extra}

def estimate_text(q,lang):
    n=f"{q['total']:,}".replace(',',' ')
    return {'kk':f'Aldın ala {n} sum boladı. Tolıq talaplarına qarap bahanı anıqlaymız.','kk-cyrl':f'Алдын ала {n} сум болады. Толық талапларына қарап баҳасын анықлаймыз.','uz':f'Dastlabki narx {n} so‘m. To‘liq talablar asosida aniqlaymiz.','ru':f'Предварительно {n} сум. Уточним цену по полным требованиям.','en':f'Estimated price: {n} UZS, subject to the full requirements.'}.get(lang,'')
