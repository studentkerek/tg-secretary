import asyncio,json
import httpx
import pytest
from secretary import miniapp as a,core as s
from test_v10 import db,make_chat,sample,hist

def test_estimate_no_order():
    with s.db() as c:
        ch=make_chat(c);c.execute("UPDATE chats SET details='{}' WHERE id=?",(ch['id'],));ch=s.one(c,'SELECT * FROM chats')
        text,q,action=a.decide(c,ch,hist('Neshe sum?'),{'action':'estimate','conversation_language':'kk','details':{'service':'referat','quantity':15}})
        assert '15 000 sum' in text and q is None and action is None
        assert s.one(c,'SELECT count(*) n FROM orders')['n']==0

def test_estimate_cap():
    with s.db() as c:assert s.estimate(c,{'service':'referat','quantity':5,'extra_codes':['screens','formula']})['total']==6000

def test_unknown_custom_project():
    with s.db() as c:
        ch=make_chat(c);text,q,action=a.decide(c,ch,hist('Mobile app kerek'),{'action':'handoff','new_order':True,'details':{'topic':'Mobile app','service':'mobile_app','notes':'Android app'},'reply':'Qanday funkciyalar kerek?'})
        assert action=='handoff' and 'funkciyalar' in text
        assert json.loads(s.one(c,'SELECT details FROM chats')['details'])['topic']=='Mobile app'

def test_handoff_price_guard():
    with s.db() as c:
        ch=make_chat(c);assert a.decide(c,ch,hist('price'),{'action':'handoff','reply':'50000 sum','details':{}})[0]==''

def test_ambiguous_yes_after_other_question():
    with s.db() as c:
        ch=make_chat(c,'quoted',s.make_quote(c,sample()));h=hist('Awa');h[0]['text']='Word formatında ma?'
        assert a.decide(c,ch,h,{'action':'accept','details':{}})[2]=='handoff'

def test_changed_accept_invalidates_quote():
    with s.db() as c:
        ch=make_chat(c,'quoted',s.make_quote(c,sample()));a.decide(c,ch,hist('Isley beriń'),{'action':'accept','details':{'quantity':30}})
        assert s.one(c,'SELECT quote FROM chats')['quote']==''

def test_real_metrics_and_custom_manual():
    with s.db() as c:make_chat(c)
    oid=a.manual_order({'chat':'abc:1','name':'Test','service':'custom','service_name':'Android app','topic':'New app','quantity':1,'language':'kk','deadline':'tomorrow','total':100000})['id']
    a.order(oid,{'paid':True});a.order(oid,{'archive':True})
    x=a.state();assert x['analytics']['paid_total']==100000 and x['analytics']['active_orders']==0 and x['analytics']['clients']==1

def test_fallback_provider(monkeypatch):
    monkeypatch.setattr(a,'KEY','fake-primary');monkeypatch.setattr(a,'MODEL','fake-primary');monkeypatch.setattr(a,'PROVIDER','openrouter');monkeypatch.setattr(a,'BASE','https://openrouter.ai/api/v1')
    monkeypatch.setattr(a,'FALLBACK_KEY','fake-secondary');monkeypatch.setattr(a,'FALLBACK_MODEL','fake-secondary');monkeypatch.setattr(a,'FALLBACK_PROVIDER','openai');seen=[]
    def respond(req):
        seen.append(req.url.host)
        if len(seen)==1:return httpx.Response(503,json={'error':{'code':'unavailable'}})
        return httpx.Response(200,json={'choices':[{'message':{'content':'{"action":"reply","reply":"Awa, qanday jumıs?","conversation_language":"kk"}'}}]})
    async def run():
        with s.db() as c:ch=make_chat(c)
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            monkeypatch.setattr(a,'client',client);d=await a.analyze(ch,[{'role':'customer','text':'Jumıs kerek','media':''}],[],[],'','');assert d['action']=='reply'
    asyncio.run(run());assert seen==['openrouter.ai','api.openai.com']
    with s.db() as c:assert s.one(c,'SELECT n FROM calls')['n']==1
