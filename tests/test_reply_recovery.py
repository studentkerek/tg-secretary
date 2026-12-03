import asyncio,json
import httpx,pytest
from secretary import miniapp as a,core as s
from test_v10 import db,make_chat,msg

@pytest.mark.parametrize('raw',[
    '```json\n{"action":"reply","reply":"Awa"}\n```',
    'Here is the decision: {"action":"REPLY","reply":"Awa","details":{}}',
    [{'type':'text','text':'{"action":"reply","reply":"Awa"}'}],
])
def test_parse_wrappers(raw):assert a.parse_decision(raw)['reply']=='Awa'

@pytest.mark.parametrize('raw',['plain reply','{"action":"approve"}','{"action":"reply","reply":""}','{"action":"accept","details":[]}','{"action":"reply","reply":2}','{"action":"accept"}{"action":"silent"}',None,'{"bad": {"action":"accept"}'])
def test_reject_invalid(raw):
    with pytest.raises(a.InvalidDecision):a.parse_decision(raw)

def h(text,media=''):return {'role':'customer','text':text,'media':media}
@pytest.mark.parametrize('text,expected',[('Сүйтип сиз методика билесизба, 2 топарға бөлинип ойнайтуғын','kk-cyrl'),('15 bet referat kerek','kk'),('Здравствуйте, сколько стоит?','ru'),('Salom, 15 bet kerak','uz'),('15 бет иш керак','uz-cyrl'),('Hello, I need help','en')])
def test_language(text,expected):assert a.language_hint([h(text)])==expected

def test_batch():assert not a.closing_batch([h('Методика керек'),h('Яхшы')]);assert a.closing_batch([h('Рахмет'),h('Ок')])
def test_receipt_fallback():assert 'тексериў' in a.fallback_reply([h('','{"kind":"photo"}')],'kk-cyrl')

def test_retry(monkeypatch):
    monkeypatch.setattr(a,'KEY','fake');monkeypatch.setattr(a,'MODEL','fake');calls=[]
    def responder(req):
        calls.append(req);raw='not json' if len(calls)==1 else '{"action":"reply","reply":"Awa"}'
        return httpx.Response(200,json={'choices':[{'message':{'content':raw}}]})
    async def run():
        with s.db() as c:ch=make_chat(c)
        async with httpx.AsyncClient(transport=httpx.MockTransport(responder)) as cl:
            monkeypatch.setattr(a,'client',cl);assert (await a.analyze(ch,[h('Referat kerek')],[],[],'',''))['reply']=='Awa'
    asyncio.run(run());assert len(calls)==2
    with s.db() as c:assert s.one(c,'SELECT n FROM calls')['n']==1

@pytest.mark.parametrize('mode',['auto','review','off'])
def test_api_failure_response(monkeypatch,mode):
    sent=[]
    async def fake(*args):raise a.InvalidDecision('AI returned invalid decision')
    async def tg(method,body):sent.append(body);return {'message_id':999}
    monkeypatch.setattr(a,'analyze',fake);monkeypatch.setattr(a,'tg',tg)
    a.locks.clear()
    async def run():
        await a.handle(msg(text='Гречиха деген егин туралы методика керек'))
        with s.db() as c:s.put(c,'mode',mode);c.execute('UPDATE chats SET due=?',(s.now()-1,))
        await a.process('abc:1')
    asyncio.run(run())
    customer=[x for x in sent if x.get('business_connection_id')]
    with s.db() as c:
        assert s.one(c,'SELECT count(*) n FROM orders')['n']==0
        drafts=s.rows(c,'SELECT * FROM drafts')
        if mode=='auto':assert len(customer)==1 and 'Методика' in customer[0]['text']
        elif mode=='review':assert len(drafts)==1 and not customer
        else:assert not customer and not drafts

def test_group_notices(monkeypatch):
    notices=[]
    async def notify(text):notices.append(text)
    monkeypatch.setattr(a,'notify',notify)
    async def run():
        await a.notify_issue('1','AI returned invalid decision','one');await a.notify_issue('2','AI returned invalid decision','two');await a.notify_issue('2','AI HTTP 401','two')
    asyncio.run(run());assert len(notices)==2

def test_no_duplicate_send_after_network_error(monkeypatch):
    sent=[]
    async def fake(*args):return {'action':'reply','reply':'Awa, boladı','details':{}}
    async def tg(method,body):
        if body.get('business_connection_id'):sent.append(body);raise httpx.ReadTimeout('unknown send status')
        return {'message_id':999}
    monkeypatch.setattr(a,'analyze',fake);monkeypatch.setattr(a,'tg',tg);a.locks.clear()
    async def run():
        await a.handle(msg(text='Referat kerek'))
        with s.db() as c:s.put(c,'mode','auto');c.execute('UPDATE chats SET due=?',(s.now()-1,))
        await a.process('abc:1')
    asyncio.run(run());assert len(sent)==1

def test_daily_cap_no_loop(monkeypatch):
    import time
    sent=[]
    async def never(*args):pytest.fail('API called despite cap')
    async def tg(method,body):sent.append(body);return {'message_id':998}
    monkeypatch.setattr(a,'analyze',never);monkeypatch.setattr(a,'tg',tg);a.locks.clear()
    async def run():
        await a.handle(msg(text='Referat kerek'))
        with s.db() as c:
            s.put(c,'mode','auto');s.put(c,'max_daily',1);c.execute('INSERT INTO calls VALUES(?,1)',(time.strftime('%Y-%m-%d',time.gmtime()),));c.execute('UPDATE chats SET due=?',(s.now()-1,))
        await a.process('abc:1');await a.process('abc:1')
    asyncio.run(run())
    assert len([x for x in sent if x.get('business_connection_id')])==1
    with s.db() as c:assert s.one(c,'SELECT due FROM chats')['due']==0
