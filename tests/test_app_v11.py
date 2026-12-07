import asyncio,json,time
from datetime import datetime,timedelta
import httpx,pytest
from fastapi.testclient import TestClient
from secretary import miniapp as a,core as s,appauth,appapi
from test_v10 import db

BOT='123:abc'
@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setattr(a,'TOKEN',BOT);monkeypatch.setattr(a,'PROVIDER','openrouter');monkeypatch.setattr(a,'KEY','k')
    monkeypatch.setattr(a,'MODEL','google/gemini-3.8-flash');monkeypatch.setattr(a,'COMPLEX_MODEL','google/gemini-4-hydrogen');monkeypatch.setattr(a,'FALLBACK_MODEL','')
    monkeypatch.delenv('FIREBASE_SERVICE_ACCOUNT',raising=False);monkeypatch.delenv('FIREBASE_ANDROID_JSON',raising=False)
H={'Authorization':'Bearer '+appauth.make_token(BOT,99,'telegram')}
def client():return TestClient(a.app)

def d(days=0):
    x=datetime.now(appapi.TZ).date()+timedelta(days=days);return appapi.day_start(x)
@pytest.mark.parametrize('text,days',[('Erteń',1),('ертең кешке',1),('завтра',1),('bugun',0),('Бүгин',0),('послезавтра',2),('3 kun',3),('5 күн ишинде',5)])
def test_parse_relative(text,days):assert appapi.parse_due(text)==d(days)
def test_parse_dates():
    y=datetime.now(appapi.TZ).year
    assert appapi.parse_due('25.12.2027')==appapi.day_start(datetime(2027,12,25).date())
    assert appapi.parse_due('20-dekabr',datetime(y,12,7,tzinfo=appapi.TZ).timestamp())==appapi.day_start(datetime(y,12,20).date())
    assert appapi.parse_due('5 января',datetime(y,12,7,tzinfo=appapi.TZ).timestamp())==appapi.day_start(datetime(y+1,1,5).date())
    assert appapi.parse_due('tez')==0 and appapi.parse_due('')==0

def test_order_gets_due_and_patch():
    with s.db() as c:
        c.execute("INSERT INTO chats(id,conn,peer,name,updated,stage,quote,quote_rev,rev) VALUES('abc:1','abc',1,'Ali',?, 'quoted',?,1,1)",(s.now(),json.dumps({'service_name':'Referat','topic':'T','quantity':10,'unit':'bet','language':'kk','deadline':'Erteń','total':10000})))
        ch=s.one(c,'SELECT * FROM chats');oid=s.accept(c,ch)
        assert s.one(c,'SELECT due FROM orders WHERE id=?',(oid,))['due']==d(1)
    r=client().patch(f'/api/orders/{oid}',headers=H,json={'due':'2027-01-15'});assert r.status_code==200
    with s.db() as c:assert s.one(c,'SELECT due FROM orders')['due']==appapi.day_start(datetime(2027,1,15).date())
    assert client().patch(f'/api/orders/{oid}',headers=H,json={'due':'garbage'}).status_code==422

def test_stats_and_debts():
    now=s.now()
    with s.db() as c:
        for total,paid,status in ((10000,1,'done'),(5000,0,'work'),(7000,0,'cancelled')):
            c.execute('INSERT INTO orders(chat,name,service,topic,quantity,unit,language,deadline,total,paid,status,created,quote_key) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',('abc:1','Ali','Referat','T',1,'bet','kk','',total,paid,status,now,str(total)))
    j=client().get('/api/app/stats',headers=H).json()
    assert j['today']=={'orders':2,'total':15000,'paid':10000} and j['debt_total']==5000 and len(j['debts'])==1 and j['paid_all_time']==10000
    assert j['services'][0]=={'service':'Referat','orders':2,'total':15000}

def test_usage_recorded_and_summarised(monkeypatch):
    with s.db() as c:
        appapi.record_usage(c,'google/gemini-3.8-flash',{'usage':{'prompt_tokens':1000,'completion_tokens':200,'completion_tokens_details':{'reasoning_tokens':50},'cost':0.0012}})
        appapi.record_usage(c,'google/gemini-3.8-flash',{'usage':{'prompt_tokens':500,'completion_tokens':100,'cost':0.0006}})
        appapi.record_usage(c,'x',{})
    async def bal():return {'total_credits':10,'total_usage':2.5}
    monkeypatch.setattr(a,'openrouter_balance',bal)
    j=client().get('/api/app/usage',headers=H).json()
    assert j['today']['calls']==2 and j['today']['tokens']==1800 and abs(j['today']['cost']-0.0018)<1e-9
    assert j['models'][0]['model']=='google/gemini-3.8-flash' and j['balance']['total_credits']==10

def test_ai_settings_override_routing():
    c=client()
    j=c.get('/api/app/ai',headers=H).json();assert j['model']=='google/gemini-3.8-flash' and j['routing_active']
    j=c.post('/api/app/ai',headers=H,json={'model':'google/gemini-4-hydrogen','routing':'off','effort':'medium'}).json()
    assert j['model']=='google/gemini-4-hydrogen' and not j['routing_active']
    assert [x[1] for x in a.model_candidates([{'role':'customer','text':'Referat hám slayd kerek','media':'','created':s.now()}])]==['google/gemini-4-hydrogen']
    assert a.ai_body('openrouter','m',[])['reasoning']=={'effort':'medium'}
    assert c.post('/api/app/ai',headers=H,json={'model':'bad model; rm'}).status_code==422
    c.post('/api/app/ai',headers=H,json={'model':'','routing':'on','effort':''})
    assert a.ai_conf()['model']=='google/gemini-3.8-flash'

def test_usage_recorded_during_analyze(monkeypatch):
    body={'choices':[{'finish_reason':'stop','message':{'content':json.dumps({'action':'reply','reply':'Salem','conversation_language':'kk','details':{}})}}],'usage':{'prompt_tokens':10,'completion_tokens':5,'cost':0.0001}}
    async def go():
        with s.db() as c:
            c.execute("INSERT INTO chats(id,conn,peer,name,updated,rev) VALUES('abc:1','abc',1,'Ali',?,1)",(s.now(),));ch=s.one(c,'SELECT * FROM chats')
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r:httpx.Response(200,json=body))) as cl:
            monkeypatch.setattr(a,'client',cl);return await a.analyze(ch,[{'role':'customer','text':'Salem','media':'','created':s.now()}],[],[],'','')
    assert asyncio.run(go())['reply']=='Salem'
    with s.db() as c:assert s.one(c,'SELECT calls,cost FROM ai_usage')=={'calls':1,'cost':0.0001}

def test_push_token_and_config(monkeypatch):
    c=client()
    assert c.post('/api/app/push-token',headers=H,json={'token':'x'*40}).json()['push_ready'] is False
    with s.db() as db_:assert s.one(db_,'SELECT count(*) AS n FROM push_tokens')['n']==1
    assert c.get('/api/app/config').json()['firebase'] is None
    gs={'project_info':{'project_id':'sk-1','project_number':'123'},'client':[{'client_info':{'mobilesdk_app_id':'1:123:android:abc','android_client_info':{'package_name':'uz.studentkerek.student_kerek'}},'api_key':[{'current_key':'AIza-public'}]}]}
    monkeypatch.setenv('FIREBASE_ANDROID_JSON',json.dumps(gs));monkeypatch.setenv('FIREBASE_SERVICE_ACCOUNT',json.dumps({'project_id':'sk-1'}))
    fb=c.get('/api/app/config').json()['firebase']
    assert fb=={'project_id':'sk-1','sender_id':'123','app_id':'1:123:android:abc','api_key':'AIza-public'}
    assert 'private_key' not in json.dumps(c.get('/api/app/config').json())

def test_send_push_removes_dead_tokens(monkeypatch):
    monkeypatch.setenv('FIREBASE_SERVICE_ACCOUNT',json.dumps({'project_id':'sk-1'}))
    monkeypatch.setattr(appapi,'_access_token',lambda info:'tok');appapi._token.update(value='',exp=0)
    with s.db() as c:c.executemany('INSERT INTO push_tokens VALUES(?,?)',[('good'*10,1),('dead'*10,1)])
    def fcm(req):
        tok=json.loads(req.content)['message']['token']
        return httpx.Response(200,json={}) if tok.startswith('good') else httpx.Response(404,text='{"error":{"status":"NOT_FOUND","details":[{"errorCode":"UNREGISTERED"}]}}')
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(fcm)) as cl:return await appapi.send_push(cl,s.db,'T','B')
    assert asyncio.run(go())==1
    with s.db() as c:assert [r['token'][:4] for r in s.rows(c,'SELECT token FROM push_tokens')]==['good']

def test_settings_push_switch():
    c=client();assert c.post('/api/settings',headers=H,json={'push':'off'}).status_code==200
    assert c.get('/api/state',headers=H).json()['settings']['push']=='off'
    assert c.post('/api/settings',headers=H,json={'push':'maybe'}).status_code==422

def test_migration_adds_due_to_old_db(tmp_path,monkeypatch):
    import sqlite3
    p=tmp_path/'student_kerek_v10.db'
    with sqlite3.connect(p) as o:
        o.execute("CREATE TABLE orders(id INTEGER PRIMARY KEY AUTOINCREMENT,chat TEXT,name TEXT,service TEXT,topic TEXT,quantity INTEGER,unit TEXT,language TEXT,deadline TEXT,notes TEXT,total INTEGER,paid INTEGER DEFAULT 0,status TEXT DEFAULT 'new',created INTEGER,quote_key TEXT UNIQUE,archived INTEGER DEFAULT 0)")
        o.execute("INSERT INTO orders(deadline,created,total) VALUES('завтра',?,1000)",(int(time.time()),))
    monkeypatch.setattr(s,'PATH',p);monkeypatch.setattr(s,'BASE',tmp_path);s.init()
    with s.db() as c:assert s.one(c,'SELECT due FROM orders')['due']==d(1)
