import asyncio,json,time
import pytest
from secretary import miniapp as a,core as s
from test_v10 import db,make_chat,sample

def h(t,role='customer',media=''):
    return {'text':t,'role':role,'media':media,'created':s.now()}

def setup_quote(c):
    q=s.make_quote(c,sample()); ch=make_chat(c,'quoted',q)
    return ch,q

@pytest.mark.parametrize('text',['Ауа ислей бериң','Аўа ислей бериң','Ауа ислей берын','Awa isley beriń','👍','Ауа'])
def test_consent_variants(text):
    with s.db() as c:
        ch,q=setup_quote(c)
        assert a.local_quote_confirmation(ch,[h(s.quote_text(q,'kk-cyrl'),'assistant'),h(text)])['action']=='accept'

@pytest.mark.parametrize('text,media',[('Ауа, бағасын түсириң',''),('Ауа?',''),('Ауа, кейин',''),('Ауа','{"kind":"photo"}'),('18 бет болсын',''),('Рахмет','')])
def test_no_unsafe_confirm(text,media):
    with s.db() as c:
        ch,q=setup_quote(c)
        assert a.local_quote_confirmation(ch,[h(s.quote_text(q,'kk-cyrl'),'assistant'),h(text,media=media)]) is None

def test_not_last_delivered_quote():
    with s.db() as c:
        ch,q=setup_quote(c)
        assert a.local_quote_confirmation(ch,[h(s.quote_text(q,'kk'),'assistant'),h('Qaraqalpaqsha ma?','assistant'),h('Awa')]) is None
        assert a.local_quote_confirmation(ch,[h(s.quote_text(q,'kk'),'owner'),h('Awa')]) is None
        assert a.local_quote_confirmation(ch,[h(s.quote_text(q,'kk'),'assistant'),h('18 bet'),h('Awa')]) is None

def test_saved_without_api_even_at_limit(monkeypatch):
    sent=[]
    async def never(*args):pytest.fail('No AI call expected for delivered quote confirmation')
    async def tg(method,body):sent.append(body);return {'message_id':999}
    monkeypatch.setattr(a,'analyze',never);monkeypatch.setattr(a,'tg',tg);a.locks.clear()
    with s.db() as c:
        ch,q=setup_quote(c);s.put(c,'mode','auto');s.put(c,'max_daily',1)
        c.execute('INSERT INTO calls VALUES(?,1)',(time.strftime('%Y-%m-%d',time.gmtime()),))
        c.execute('UPDATE chats SET due=?',(s.now()-1,))
        for mid,role,text in [(1,'assistant',s.quote_text(q,'kk-cyrl')),(2,'customer','Ауа ислей бериң')]:
            c.execute('INSERT INTO messages(chat,mid,role,text,created) VALUES(?,?,?,?,?)',(ch['id'],mid,role,text,s.now()))
    asyncio.run(a.process('abc:1'));asyncio.run(a.process('abc:1'))
    with s.db() as c:
        assert s.one(c,'SELECT count(*) n FROM orders')['n']==1
        assert s.one(c,'SELECT total FROM orders')['total']==15000
        assert s.one(c,'SELECT n FROM calls')['n']==1
    replies=[x['text'] for x in sent if x.get('business_connection_id')]
    assert replies==['Буйыртпаңыз қабыл етилди.']

def test_exact_screenshot_quote():
    with s.db() as c:
        d=sample();d.update(service='referat_special',quantity=180,extra_codes=['formula'],deadline='Erteń azanǵa')
        q=s.make_quote(c,d);ch=make_chat(c,'quoted',q)
        c.execute('UPDATE chats SET details=? WHERE id=?',(json.dumps(d),ch['id']))
        ch=s.one(c,'SELECT * FROM chats WHERE id=?',(ch['id'],))
        assert q['total']==218000
        assert a.local_quote_confirmation(ch,[h(s.quote_text(q,'kk-cyrl'),'assistant'),h('Ауа ислей бериң')])['action']=='accept'
        assert a.local_quote_confirmation({**ch,'details':json.dumps({**d,'quantity':18})},[h(s.quote_text(q,'kk-cyrl'),'assistant'),h('Ауа ислей бериң')]) is None
