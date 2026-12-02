import asyncio, hashlib,hmac,json,time
from urllib.parse import urlencode
import pytest
from secretary import core as s
from secretary import miniapp as a
@pytest.fixture(autouse=True)
def db(tmp_path,monkeypatch):
    monkeypatch.setattr(s,'PATH',tmp_path/'new.db');monkeypatch.setattr(s,'BASE',tmp_path);s.init()
    monkeypatch.setattr(a,'OWNER',99);monkeypatch.setattr(a,'bot_id',777)
    async def yes(cid):return True
    monkeypatch.setattr(a,'connection',yes)

def sample():return {'service':'referat','topic':'Adam organizmi','quantity':15,'language':'Qaraqalpaq','deadline':'Erteń','notes':'','extra_codes':[]}
def make_chat(c,stage='idle',q=None):
    c.execute('INSERT INTO chats(id,conn,peer,name,updated,stage,details,quote,quote_rev,rev) VALUES(?,?,?,?,?,?,?,?,?,?)',('abc:1','abc',1,'Test',s.now(),stage,json.dumps(sample()),json.dumps(q) if q else '',1,1))
    return s.one(c,'SELECT * FROM chats WHERE id=?',('abc:1',))
def hist(t):return [{'role':'assistant','text':'15 000 sum. Isley bereyin be?','media':''},{'role':'customer','text':t,'media':''}]
@pytest.mark.parametrize('t',['Аўа','Ислей берин','Ислейберын','Awa isley beriń','Bo‘ldi ishlay bering','Да, начинайте','👍','Ha'])
def test_yes(t):assert s.consent(t)
@pytest.mark.parametrize('t',['Аўа бирақ кейин','Ислей бермең','Не начинайте','Аўа?','Канша?','Кешеги рефератты туўырла','Нет','Аўа, бағасын түсириң'])
def test_no(t):assert not s.consent(t)
@pytest.mark.parametrize('t',['Рахмет','Thanks','Яхшы','rahmet','Спасибо'])
def test_closing(t):assert s.closing(t)
def test_quote_and_cap():
    with s.db() as c:
        d=sample();d['extra_codes']=['screens','formula','design'];q=s.make_quote(c,d);assert q['total']==18000
        assert s.quote_text(q,'kk-cyrl').startswith('18 000 сум')
        d['quantity']=5;assert s.make_quote(c,d)['extra']==1000
        del d['deadline'];assert s.make_quote(c,d) is None

def test_unknown_no_quote():
    with s.db() as c:
        d=sample();d['service']='unknown';assert s.make_quote(c,d) is None

def test_accept_once():
    with s.db() as c:
        q=s.make_quote(c,sample());ch=make_chat(c,'quoted',q)
        assert a.decide(c,ch,hist('Ислейберын'),{'action':'accept','details':{}})[2]=='accept'
        assert s.accept(c,ch);assert s.accept(c,ch) is None
        assert s.one(c,'SELECT count(*) n FROM orders')['n']==1
        assert s.one(c,'SELECT paid FROM orders')['paid']==0

def test_no_price_no_order():
    with s.db() as c:
        ch=make_chat(c);assert a.decide(c,ch,hist('Аўа'),{'action':'accept','details':{}})[2]=='handoff';assert not s.accept(c,ch)

def test_changes_require_requote():
    with s.db() as c:
        ch=make_chat(c,'quoted',s.make_quote(c,sample()));assert a.decide(c,ch,hist('Аўа'),{'action':'accept','details':{'quantity':20}})[2]=='handoff'

def test_receipt_not_accept():
    with s.db() as c:
        ch=make_chat(c,'quoted',s.make_quote(c,sample()));h=hist('Аўа');h[-1]['media']='{"kind":"photo"}';assert a.decide(c,ch,h,{'action':'accept','details':{}})[2]=='handoff'

def test_unrelated_reply():
    with s.db() as c:
        ch=make_chat(c);assert a.decide(c,ch,hist('Бул ким?'),{'action':'reply','reply':'Мен AI жәрдемшимен.','details':{}})[0]=='Мен AI жәрдемшимен.'

def test_unknown_price_handoff():
    with s.db() as c:
        ch=make_chat(c);assert a.decide(c,ch,hist('new'),{'action':'quote','details':{'service':'unknown'}})[2]=='handoff'

def test_manual_override():
    with s.db() as c:
        ch=make_chat(c);s.put(c,'mode','off');ch['mode']='auto';assert a.mode(c,ch)=='off'

def test_old_work_handoff():
    with s.db() as c:
        ch=make_chat(c,'accepted');assert a.decide(c,ch,hist('Кешеги жумысымды туўырла'),{'action':'handoff','reply':'Қарап шығамыз','details':{}})[2]=='handoff'

def test_auth():
    t='fake';d={'auth_date':str(int(time.time())),'user':json.dumps({'id':99})};key=hmac.new(b'WebAppData',t.encode(),hashlib.sha256).digest();d['hash']=hmac.new(key,'\n'.join(f'{k}={v}' for k,v in sorted(d.items())).encode(),hashlib.sha256).hexdigest();assert a.verify(urlencode(d),t,99);assert not a.verify(urlencode(d),t,100)

def msg(mid=1,owner=False,date=None,text='15 bet referat'):
    return {'business_message':{'chat':{'type':'private','id':1,'first_name':'Mijoz'},'from':{'id':99 if owner else 1},'message_id':mid,'business_connection_id':'abc','date':date or s.now(),'text':text}}

def test_incoming_and_owner_cancel():
    asyncio.run(a.handle(msg()));asyncio.run(a.handle(msg()))
    with s.db() as c:
        assert s.one(c,'SELECT count(*) n FROM messages')['n']==1;assert s.one(c,'SELECT due FROM chats')['due']>=s.now()+14
    asyncio.run(a.handle(msg(2,True,text='Awa boladi')))
    with s.db() as c:assert s.one(c,'SELECT due FROM chats')['due']==0

def test_stale_not_replied():
    asyncio.run(a.handle(msg(date=s.now()-500)))
    with s.db() as c:assert s.one(c,'SELECT due FROM chats')['due']==0

def test_photo_capture():
    u=msg(text='');u['business_message']['photo']=[{'file_id':'x','file_size':123}];asyncio.run(a.handle(u))
    with s.db() as c:assert json.loads(s.one(c,'SELECT media FROM messages')['media'])['kind']=='photo'

def test_bot_echo_ignored():
    u=msg();u['business_message']['sender_business_bot']={'id':777};asyncio.run(a.handle(u))
    with s.db() as c:assert s.one(c,'SELECT count(*) n FROM messages')['n']==0

def test_review_draft(monkeypatch):
    asyncio.run(a.handle(msg()))
    with s.db() as c:c.execute('UPDATE chats SET due=?',(s.now()-1,))
    async def fake(*args):return {'action':'reply','reply':'Teması qanday?','details':{},'conversation_language':'kk'}
    monkeypatch.setattr(a,'analyze',fake)
    asyncio.run(a.process('abc:1'))
    with s.db() as c:assert s.one(c,'SELECT text FROM drafts')['text']=='Teması qanday?'

def test_auto_send(monkeypatch):
    asyncio.run(a.handle(msg()))
    with s.db() as c:s.put(c,'mode','auto');c.execute('UPDATE chats SET due=?',(s.now()-1,))
    async def fake(*args):return {'action':'quote','reply':'','details':sample(),'conversation_language':'kk'}
    sent=[]
    async def fake_tg(method,body):sent.append(body);return {'message_id':2}
    monkeypatch.setattr(a,'analyze',fake);monkeypatch.setattr(a,'tg',fake_tg)
    a.locks.clear();asyncio.run(a.process('abc:1'))
    assert len(sent)==1 and '15 000' in sent[0]['text']
    with s.db() as c:assert s.one(c,'SELECT stage FROM chats')['stage']=='quoted'

def test_import_legacy(tmp_path,monkeypatch):
    import sqlite3
    monkeypatch.setattr(s,'PATH',tmp_path/'another.db')
    with sqlite3.connect(tmp_path/'student_kerek.db') as c:
        c.execute('CREATE TABLE rates(code,name,unit,price)');c.execute("INSERT INTO rates VALUES('kurs','Kurs','bet',3200)")
        c.execute('CREATE TABLE orders(id INTEGER,topic TEXT)');c.execute("INSERT INTO orders VALUES(7,'Old work')")
    s.init()
    with s.db() as c:
        assert s.one(c,"SELECT price FROM rates WHERE code='kurs'")['price']==3200
        assert s.one(c,'SELECT count(*) n FROM legacy_orders')['n']==1
        assert s.one(c,'SELECT count(*) n FROM orders')['n']==0

def test_handoff_keeps_details():
    with s.db() as c:
        ch=make_chat(c);a.decide(c,ch,hist('Menga maxsus ish kerak'),{'action':'handoff','details':{'topic':'Maxsus ish'}})
        assert json.loads(s.one(c,'SELECT details FROM chats')['details'])['topic']=='Maxsus ish'

def test_mock_api_image(monkeypatch):
    import httpx
    monkeypatch.setattr(a,'KEY','fake');monkeypatch.setattr(a,'MODEL','fake-vision')
    async def photo(m):return {'type':'image_url','image_url':{'url':'data:image/jpeg;base64,abc'}}
    monkeypatch.setattr(a,'photo_part',photo)
    def handler(request):
        payload=json.loads(request.content);assert payload['messages'][1]['content'][1]['type']=='image_url'
        return httpx.Response(200,json={'choices':[{'message':{'content':json.dumps({'action':'reply','reply':'Neshe bet?','details':{'topic':'Task'}})}}]})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as cl:
            monkeypatch.setattr(a,'client',cl)
            with s.db() as c:ch=make_chat(c)
            result=await a.analyze(ch,[{'role':'customer','text':'','media':json.dumps({'kind':'photo','file_id':'x'})}],[],[],'','');assert result['reply']=='Neshe bet?'
    asyncio.run(run())
