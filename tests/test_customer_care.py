import asyncio,json
import httpx,pytest
from secretary import miniapp as a,core as s
from test_v10 import db,make_chat,msg,sample

def h(text,role='customer',created=None):
    return {'role':role,'text':text,'media':'','created':created or s.now()}

@pytest.mark.parametrize('text', ['Chatgpt suniy intelektten paydalanbay islep beresizbe. Jumisinız garantiyama','Жасалма интеллекттен пайдаланбай ислеп бересизбе?','Можно без ИИ, сами делаете?'])
def test_owner_work_question(text):
    assert a.ownership_question([h(text)])
    reply=a.owner_work_reply([h(text)])
    assert 'Berdimurat' in reply or 'Бердимурат' in reply
    assert '100%' not in reply

def test_ai_topic_not_ownership():
    assert not a.ownership_question([h('ChatGPT haqqında referat islep beriń')])

def test_context_dates_and_order():
    with s.db() as c:ch=make_chat(c)
    old=s.now()-90000
    context=a.customer_context(ch,[h('15 bet referat',created=old),h('Buginge kerek')],[],[],'','',[{'status':'ready','paid':0}])
    assert context['history'][0]['sent_at']==a.local_stamp(old)
    assert context['local_now'].endswith('+05:00')
    assert context['current_details']['quantity']==15
    assert context['past_orders'][0]['status']=='ready'

def test_day_later_schedules_and_retains_history(monkeypatch):
    t=s.now();monkeypatch.setattr(s,'now',lambda:t)
    asyncio.run(a.handle(msg(text='15 bet referat kerek')))
    with s.db() as c:c.execute('UPDATE chats SET details=?',(json.dumps(sample()),))
    monkeypatch.setattr(s,'now',lambda:t+90000)
    asyncio.run(a.handle(msg(2,text='Buginge tayarlap bere alasizba',date=t+90000)))
    with s.db() as c:
        ch=s.one(c,'SELECT * FROM chats');assert ch['due']>=s.now()+14
        assert json.loads(ch['details'])['quantity']==15
        assert len(a.rows_history(c,'abc:1'))==2

def test_same_reply_next_day_allowed(monkeypatch):
    sent=[]
    async def tg(method,body):sent.append(body);return {'message_id':3}
    monkeypatch.setattr(a,'tg',tg);a.locks.clear()
    with s.db() as c:
        ch=make_chat(c);s.put(c,'mode','auto');c.execute('INSERT INTO messages(chat,mid,role,text,created) VALUES(?,?,?,?,?)',('abc:1',1,'assistant','Awa, boladı.',s.now()-90000))
    assert asyncio.run(a.send_reply('abc:1',1,'Awa, boladı.'))
    assert len(sent)==1

def test_recent_duplicate_still_blocked(monkeypatch):
    async def tg(*args):pytest.fail('duplicate send')
    monkeypatch.setattr(a,'tg',tg);a.locks.clear()
    with s.db() as c:
        make_chat(c);s.put(c,'mode','auto');c.execute('INSERT INTO messages(chat,mid,role,text,created) VALUES(?,?,?,?,?)',('abc:1',1,'assistant','Awa, boladı.',s.now()-5))
    assert not asyncio.run(a.send_reply('abc:1',1,'Awa, boladı.'))

@pytest.mark.parametrize('question,expected',[('Buginge tayarlap bere alasizba','Saat'),('Chatgpt suniy intelektten paydalanbay islep beresizbe','Berdimurat ózi')])
def test_evasive_reply_recovery(monkeypatch,question,expected):
    monkeypatch.setattr(a,'KEY','fake');monkeypatch.setattr(a,'MODEL','fake');monkeypatch.setattr(a,'FALLBACK_MODEL','');seen=[]
    def responder(req):
        body=json.loads(req.content);seen.append(body)
        raw='{"action":"handoff","reply":"Berdimurattan anıqlaw kerek."}' if len(seen)==1 else 'Berdimurattan anıqlaw kerek.'
        return httpx.Response(200,json={'choices':[{'message':{'content':raw}}]})
    async def run():
        with s.db() as c:ch=make_chat(c)
        async with httpx.AsyncClient(transport=httpx.MockTransport(responder)) as cl:
            monkeypatch.setattr(a,'client',cl);d=await a.analyze(ch,[h(question)],[],[],'','');assert expected in d['reply']
    asyncio.run(run());assert len(seen)==2

def test_deadline_not_guaranteed():
    assert a.timing_question([h('Buginge tayarlap bere alasizba')])
    assert 'Saat' in a.timing_reply([h('Buginge tayarlap bere alasizba')])
    assert '?' not in a.timing_reply([h('Búgin saat 14:00 tayarlap bere alasızba?')])

def test_manual_requirement_saved_with_pending_order():
    with s.db() as c:
        ch=make_chat(c,'collecting')
        a.decide(c,ch,[h('Chatgpt suniy intelektten paydalanbay islep beresizbe')],{'action':'reply','reply':'Jumıstı Berdimurat ózi tayarlaydı.','details':{}})
        details=json.loads(s.one(c,'SELECT details FROM chats')['details'])
        assert 'AI qollanbaw talabi' in details['notes'] and details['quantity']==15

def test_known_deadline_not_asked_again():
    assert '?' not in a.timing_reply([h('Buginge tayarlap bere alasizba')],{'deadline':'Búgin 14:00'})
