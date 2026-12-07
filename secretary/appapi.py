"""Data helpers for the Student Kerek phone app (V11).

* deadline text -> calendar date (orders.due)
* AI usage + cost per day/model (ai_usage)
* statistics, finance and debts
* AI model overrides set from the app (settings table)
* Firebase Cloud Messaging push to the owner's phone(s)
Everything here is best-effort: a failure must never break replies to customers.
"""
import asyncio,json,logging,os,re,time
from datetime import datetime,timedelta,timezone

log=logging.getLogger('student_kerek')
TZ=timezone(timedelta(hours=int(os.getenv('APP_TZ_OFFSET','5') or 5)))
MODEL_RE=re.compile(r'^[A-Za-z0-9._~-]+/[A-Za-z0-9._:~-]+$')
EFFORTS=('none','minimal','low','medium','high')

# ---------- dates ----------
def day_of(ts):return datetime.fromtimestamp(int(ts),TZ).strftime('%Y-%m-%d')
def today():return day_of(time.time())
def day_start(d):return int(datetime(d.year,d.month,d.day,tzinfo=TZ).timestamp())

_MONTHS={1:('yan','янв','январ','yanvar'),2:('fev','февр','fevral'),3:('mart','март'),4:('apr','апр','aprel'),5:('may','мая','май','мay'),6:('iyun','июн'),
         7:('iyul','июл'),8:('avg','август','августа'),9:('sent','сент'),10:('okt','октя','октябр','oktyabr'),11:('noy','нояб','noyabr'),12:('dek','декаб','dekabr')}
_TODAY=r'bugun|búgin|bugin|бүгин|бугун|сегодня|today'
_DAY_AFTER=r'indinga|ertennen\s*keyin|ertenen\s*keyin|ертеңнен\s*кейин|послезавтра'
_TOMORROW=r'ertaga|erte[ńn]|ерте[ңн]|завтра|tomorrow'

def parse_due(text,created=None):
    """Best-effort date from a free-text deadline. Returns local midnight (unix) or 0."""
    t=(text or '').strip().lower()
    if not t:return 0
    base=datetime.fromtimestamp(created or time.time(),TZ).date()
    def at(d):return day_start(d)
    if re.search(_DAY_AFTER,t):return at(base+timedelta(days=2))
    if re.search(_TOMORROW,t):return at(base+timedelta(days=1))
    if re.search(_TODAY,t):return at(base)
    m=re.search(r'\b(\d{1,2})[./-](\d{1,2})(?:[./-](\d{2,4}))?\b',t)
    if m:
        d,mo=int(m.group(1)),int(m.group(2));y=int(m.group(3)) if m.group(3) else base.year
        if y<100:y+=2000
        try:
            r=datetime(y,mo,d).date()
            if not m.group(3) and r<base-timedelta(days=30):r=r.replace(year=y+1)
            return at(r)
        except ValueError:pass
    m=re.search(r'\b(\d{1,2})\s*-?\s*([a-zа-яёўқғҳңөүә]+)',t)
    if m:
        word=m.group(2)
        for mo,keys in _MONTHS.items():
            if any(word.startswith(k) for k in keys):
                try:
                    r=datetime(base.year,mo,int(m.group(1))).date()
                    if r<base-timedelta(days=30):r=r.replace(year=base.year+1)
                    return at(r)
                except ValueError:return 0
    m=re.search(r'\b(\d{1,2})\s*(kun|күн|кун|день|дня|дней|day)',t)
    if m and 0<int(m.group(1))<=60:return at(base+timedelta(days=int(m.group(1))))
    if re.search(r'hafta|hápte|хәпте|неделю|week',t):return at(base+timedelta(days=7))
    return 0

def due_value(v):
    """App input: 0/None clears, unix seconds or 'YYYY-MM-DD'."""
    if v in (0,None,''):return 0
    if isinstance(v,bool):raise ValueError
    if isinstance(v,int):
        if not 1_600_000_000<=v<=4_100_000_000:raise ValueError
        return v
    d=datetime.strptime(str(v)[:10],'%Y-%m-%d').date()
    return day_start(d)

# ---------- schema ----------
def migrate(c):
    c.executescript('''
    CREATE TABLE IF NOT EXISTS ai_usage(day TEXT,model TEXT,calls INTEGER DEFAULT 0,prompt_tokens INTEGER DEFAULT 0,completion_tokens INTEGER DEFAULT 0,reasoning_tokens INTEGER DEFAULT 0,cost REAL DEFAULT 0,PRIMARY KEY(day,model));
    CREATE TABLE IF NOT EXISTS push_tokens(token TEXT PRIMARY KEY,created INTEGER);
    ''')
    cols={r[1] for r in c.execute('PRAGMA table_info(orders)')}
    if 'due' not in cols:
        c.execute('ALTER TABLE orders ADD COLUMN due INTEGER DEFAULT 0')
        for r in c.execute("SELECT id,deadline,created FROM orders WHERE coalesce(due,0)=0 AND deadline!=''").fetchall():
            c.execute('UPDATE orders SET due=? WHERE id=?',(parse_due(r[1],r[2]),r[0]))

# ---------- settings stored from the app ----------
def setting(c,k,default=''):
    r=c.execute('SELECT value FROM settings WHERE key=?',(k,)).fetchone()
    return r[0] if r else default
def put(c,k,v):c.execute('INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(k,str(v)))

# ---------- AI usage ----------
def record_usage(c,model,data):
    try:
        u=(data or {}).get('usage') or {}
        if not u:return
        det=u.get('completion_tokens_details') or {}
        cost=u.get('cost');cost=float(cost) if isinstance(cost,(int,float)) else 0.0
        c.execute('''INSERT INTO ai_usage(day,model,calls,prompt_tokens,completion_tokens,reasoning_tokens,cost) VALUES(?,?,1,?,?,?,?)
            ON CONFLICT(day,model) DO UPDATE SET calls=calls+1,prompt_tokens=prompt_tokens+excluded.prompt_tokens,completion_tokens=completion_tokens+excluded.completion_tokens,
            reasoning_tokens=reasoning_tokens+excluded.reasoning_tokens,cost=cost+excluded.cost''',
            (today(),str(model)[:120],int(u.get('prompt_tokens') or 0),int(u.get('completion_tokens') or 0),int(det.get('reasoning_tokens') or 0),cost))
    except Exception as e:log.warning('Usage record failed: %s',type(e).__name__)

def usage_summary(c,days=30):
    days=max(1,min(int(days),180))
    since=(datetime.now(TZ).date()-timedelta(days=days-1)).strftime('%Y-%m-%d')
    rows=[dict(zip(('day','calls','prompt_tokens','completion_tokens','reasoning_tokens','cost'),r)) for r in c.execute(
        'SELECT day,sum(calls),sum(prompt_tokens),sum(completion_tokens),sum(reasoning_tokens),sum(cost) FROM ai_usage WHERE day>=? GROUP BY day ORDER BY day',(since,))]
    models=[dict(zip(('model','calls','tokens','cost'),r)) for r in c.execute(
        'SELECT model,sum(calls),sum(prompt_tokens+completion_tokens),sum(cost) FROM ai_usage WHERE day>=? GROUP BY model ORDER BY sum(cost) DESC,sum(calls) DESC',(since,))]
    def total(n):
        d=(datetime.now(TZ).date()-timedelta(days=n-1)).strftime('%Y-%m-%d')
        r=c.execute('SELECT coalesce(sum(calls),0),coalesce(sum(prompt_tokens+completion_tokens),0),coalesce(sum(cost),0) FROM ai_usage WHERE day>=?',(d,)).fetchone()
        return {'calls':r[0],'tokens':r[1],'cost':round(r[2],6)}
    return {'days':rows,'models':models,'today':total(1),'week':total(7),'month':total(30)}

# ---------- statistics & finance ----------
def stats_summary(c,days=90):
    days=max(7,min(int(days),366))
    start=day_start(datetime.now(TZ).date()-timedelta(days=days-1))
    orders=[dict(zip(('id','name','chat','service','total','paid','status','created','archived'),r)) for r in c.execute(
        "SELECT id,name,chat,service,total,paid,status,created,archived FROM orders WHERE created>=? ORDER BY created",(start,))]
    per={}
    for o in orders:
        if o['status']=='cancelled':continue
        d=per.setdefault(day_of(o['created']),{'day':day_of(o['created']),'orders':0,'total':0,'paid':0})
        d['orders']+=1;d['total']+=o['total'] or 0
        if o['paid']:d['paid']+=o['total'] or 0
    def period(n):
        s=day_start(datetime.now(TZ).date()-timedelta(days=n-1))
        xs=[o for o in orders if o['created']>=s and o['status']!='cancelled']
        return {'orders':len(xs),'total':sum(o['total'] or 0 for o in xs),'paid':sum(o['total'] or 0 for o in xs if o['paid'])}
    services={}
    for o in orders:
        if o['status']=='cancelled':continue
        x=services.setdefault(o['service'] or '—',{'service':o['service'] or '—','orders':0,'total':0});x['orders']+=1;x['total']+=o['total'] or 0
    debts=[dict(zip(('id','name','chat','service','topic','total','status','created','due'),r)) for r in c.execute(
        "SELECT id,name,chat,service,topic,total,status,created,coalesce(due,0) FROM orders WHERE paid=0 AND status!='cancelled' AND coalesce(total,0)>0 ORDER BY created DESC LIMIT 300")]
    payments=[dict(zip(('id','name','service','total','created'),r)) for r in c.execute(
        "SELECT id,name,service,total,created FROM orders WHERE paid=1 AND status!='cancelled' ORDER BY id DESC LIMIT 50")]
    all_paid=c.execute("SELECT coalesce(sum(total),0) FROM orders WHERE paid=1 AND status!='cancelled'").fetchone()[0]
    return {'days':sorted(per.values(),key=lambda x:x['day']),'today':period(1),'week':period(7),'month':period(30),
            'services':sorted(services.values(),key=lambda x:-x['total'])[:8],'debts':debts,'debt_total':sum(d['total'] or 0 for d in debts),
            'payments':payments,'paid_all_time':all_paid}

# ---------- Firebase (push) ----------
def firebase_app_config():
    """Public Android app config from google-services.json (FIREBASE_ANDROID_JSON). Not secret."""
    raw=os.getenv('FIREBASE_ANDROID_JSON','').strip()
    if not raw:return None
    try:
        g=json.loads(raw);p=g['project_info'];client=next(x for x in g['client'] if x['client_info'].get('android_client_info',{}).get('package_name')==os.getenv('APP_PACKAGE','uz.studentkerek.student_kerek'))
        return {'project_id':p['project_id'],'sender_id':p['project_number'],'app_id':client['client_info']['mobilesdk_app_id'],'api_key':client['api_key'][0]['current_key']}
    except Exception as e:
        log.warning('FIREBASE_ANDROID_JSON invalid: %s',type(e).__name__);return None

_token={'value':'','exp':0}
def _service_account():
    raw=os.getenv('FIREBASE_SERVICE_ACCOUNT','').strip()
    return json.loads(raw) if raw else None

def _access_token(info):
    from google.oauth2 import service_account
    import google.auth.transport.requests
    creds=service_account.Credentials.from_service_account_info(info,scopes=['https://www.googleapis.com/auth/firebase.messaging'])
    creds.refresh(google.auth.transport.requests.Request())
    return creds.token

def push_ready():
    try:return bool(_service_account())
    except Exception:return False

async def send_push(client,db,title,body,data=None):
    """Send to every registered phone. Removes tokens Google reports as gone."""
    try:
        info=_service_account()
        if not info:return 0
        with db() as c:tokens=[r[0] for r in c.execute('SELECT token FROM push_tokens')]
        if not tokens:return 0
        if _token['exp']<time.time()+60:
            _token['value']=await asyncio.to_thread(_access_token,info);_token['exp']=time.time()+3000
        url=f"https://fcm.googleapis.com/v1/projects/{info['project_id']}/messages:send";sent=0
        for t in tokens:
            msg={'message':{'token':t,'notification':{'title':title[:120],'body':body[:500]},'android':{'priority':'high','notification':{'sound':'default'}},
                            'data':{k:str(v) for k,v in (data or {}).items()}}}
            r=await client.post(url,headers={'Authorization':'Bearer '+_token['value']},json=msg,timeout=15)
            if r.status_code==200:sent+=1
            elif r.status_code in (400,404) and ('UNREGISTERED' in r.text or 'registration-token-not-registered' in r.text or 'INVALID_ARGUMENT' in r.text):
                with db() as c:c.execute('DELETE FROM push_tokens WHERE token=?',(t,))
            else:log.warning('Push failed | status=%s',r.status_code)
        return sent
    except Exception as e:
        log.warning('Push error: %s',type(e).__name__);return 0
