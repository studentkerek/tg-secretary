import hashlib,hmac,time
import httpx,pytest
from fastapi.testclient import TestClient
from secretary import miniapp as a,appauth
from test_v10 import db

BOT='123:abc';OWNER=99
@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setattr(a,'TOKEN',BOT);monkeypatch.setattr(a,'OWNER',OWNER);monkeypatch.setattr(a,'bot_username','student_kerek_bot')
    monkeypatch.setattr(a,'URL','https://kerek.up.railway.app')
    monkeypatch.setenv('APP_GOOGLE_CLIENT_ID','web-id.apps.googleusercontent.com');monkeypatch.setenv('APP_GOOGLE_EMAILS','Owner@Gmail.com, second@gmail.com')
    monkeypatch.delenv('APP_SECRET',raising=False)

def tg_params(uid=OWNER,age=10):
    d={'id':str(uid),'first_name':'Ndepy','username':'ndepy','auth_date':str(int(time.time())-age)}
    check='\n'.join(f'{k}={d[k]}' for k in sorted(d))
    d['hash']=hmac.new(hashlib.sha256(BOT.encode()).digest(),check.encode(),hashlib.sha256).hexdigest();return d

def test_token_roundtrip_and_tamper():
    t=appauth.make_token(BOT,OWNER,'telegram')
    assert appauth.check_token(BOT,t)['sub']==str(OWNER)
    assert appauth.check_token('other:bot',t) is None
    body,sig=t.split('.');assert appauth.check_token(BOT,body+'.'+sig[:-2]+'xx') is None
    assert appauth.check_token(BOT,appauth.make_token(BOT,OWNER,'telegram',days=-1)) is None
    assert appauth.check_token(BOT,'garbage') is None

def test_app_secret_rotation_logs_out(monkeypatch):
    t=appauth.make_token(BOT,OWNER,'google');monkeypatch.setenv('APP_SECRET','new-secret')
    assert appauth.check_token(BOT,t) is None

def test_telegram_widget_check():
    assert appauth.telegram_login_valid(tg_params(),BOT,OWNER)
    assert not appauth.telegram_login_valid(tg_params(uid=5),BOT,OWNER)
    assert not appauth.telegram_login_valid(tg_params(age=200000),BOT,OWNER)
    p=tg_params();p['first_name']='Hacker';assert not appauth.telegram_login_valid(p,BOT,OWNER)
    assert not appauth.telegram_login_valid({'id':'99'},BOT,OWNER)

def test_bearer_opens_api_and_bad_token_is_401():
    c=TestClient(a.app)
    assert c.get('/api/state').status_code==403
    assert c.get('/api/state',headers={'Authorization':'Bearer nope'}).status_code==401
    t=appauth.make_token(BOT,OWNER,'telegram')
    r=c.get('/api/state',headers={'Authorization':'Bearer '+t});assert r.status_code==200 and 'chats' in r.json()
    assert c.get('/api/app/me',headers={'Authorization':'Bearer '+t}).json()['ok']

def test_telegram_login_page_and_callback():
    c=TestClient(a.app)
    page=c.get('/app/telegram-login').text
    assert 'data-telegram-login="student_kerek_bot"' in page and 'https://kerek.up.railway.app/app/telegram-callback' in page
    r=c.get('/app/telegram-callback',params=tg_params(),follow_redirects=False)
    assert r.status_code==302 and r.headers['location'].startswith('studentkerek://auth?token=')
    from urllib.parse import urlparse,parse_qs
    q=parse_qs(urlparse(r.headers['location']).query)
    assert appauth.check_token(BOT,q['token'][0])['via']=='telegram' and q['name']==['Ndepy']
    assert c.get('/app/telegram-callback',params=tg_params(uid=5),follow_redirects=False).status_code==403

def google_mock(payload,status=200):
    async def go(token):
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda req:httpx.Response(status,json=payload))) as cl:
            a.client=cl;return TestClient(a.app).post('/api/app/google',json={'id_token':token})
    return go

def good(**kw):
    d={'aud':'web-id.apps.googleusercontent.com','iss':'https://accounts.google.com','email':'owner@gmail.com','email_verified':'true','exp':str(int(time.time())+3000)};d.update(kw);return d

@pytest.mark.parametrize('payload,status,ok',[
    (good(),200,True),
    (good(email='stranger@gmail.com'),200,False),
    (good(aud='someone-else'),200,False),
    (good(email_verified='false'),200,False),
    (good(exp=str(int(time.time())-5)),200,False),
    ({'error':'invalid_token'},400,False)])
def test_google_login(payload,status,ok):
    import asyncio
    r=asyncio.run(google_mock(payload,status)('x.y.z'))
    assert (r.status_code==200)==ok
    if ok:assert appauth.check_token(BOT,r.json()['token'])['sub']=='owner@gmail.com'

def test_google_disabled_without_config(monkeypatch):
    monkeypatch.delenv('APP_GOOGLE_EMAILS')
    import asyncio
    assert asyncio.run(google_mock(good())('x.y.z')).status_code==403

def test_public_config_has_no_secrets():
    j=TestClient(a.app).get('/api/app/config').json()
    assert j['google_client_id']=='web-id.apps.googleusercontent.com' and j['google_enabled'] and j['telegram_bot']=='student_kerek_bot'
    assert BOT not in str(j) and 'owner@gmail.com' not in str(j).lower()
