"""Login for the Student Kerek phone app (Flutter).

Only the owner may sign in:
* Telegram Login Widget -> Telegram user id must equal OWNER_USER_ID;
* Google -> verified e-mail must be listed in APP_GOOGLE_EMAILS.
A successful login returns a signed session token (Bearer) valid for 30 days.
Changing APP_SECRET on Railway logs every device out.
"""
import base64,hashlib,hmac,json,os,time

TOKEN_DAYS=30
CALLBACK='studentkerek://auth'

def _b64(b):return base64.urlsafe_b64encode(b).rstrip(b'=').decode()
def _unb64(s):return base64.urlsafe_b64decode(s+'='*(-len(s)%4))

def _key(bot_token):
    secret=os.getenv('APP_SECRET','').strip() or bot_token
    return hashlib.sha256((secret+'|student-kerek-app-v1').encode()).digest()

def make_token(bot_token,sub,via,days=TOKEN_DAYS):
    body=_b64(json.dumps({'sub':str(sub),'via':via,'exp':int(time.time())+days*86400},separators=(',',':')).encode())
    return body+'.'+_b64(hmac.new(_key(bot_token),body.encode(),hashlib.sha256).digest())

def check_token(bot_token,token):
    """Session dict for a valid, unexpired token, else None."""
    try:
        body,sig=token.split('.')
        good=_b64(hmac.new(_key(bot_token),body.encode(),hashlib.sha256).digest())
        if not bot_token or not hmac.compare_digest(sig,good):return None
        data=json.loads(_unb64(body))
        return data if int(data['exp'])>time.time() else None
    except Exception:return None

def telegram_login_valid(params,bot_token,owner,max_age=86400):
    """Telegram Login Widget check: https://core.telegram.org/widgets/login#checking-authorization"""
    try:
        d={k:str(v) for k,v in params.items()};sig=d.pop('hash')
        check='\n'.join(f'{k}={d[k]}' for k in sorted(d))
        good=hmac.new(hashlib.sha256(bot_token.encode()).digest(),check.encode(),hashlib.sha256).hexdigest()
        return bool(bot_token and owner) and hmac.compare_digest(sig,good) and -60<=time.time()-int(d['auth_date'])<=max_age and int(d['id'])==int(owner)
    except Exception:return False

def google_client_id():return os.getenv('APP_GOOGLE_CLIENT_ID','').strip()
def google_emails():return {x.strip().lower() for x in os.getenv('APP_GOOGLE_EMAILS','').split(',') if x.strip()}

async def google_email(client,id_token):
    """Verified, allowed e-mail for a Google ID token, else None. Google checks the signature."""
    aud=google_client_id();allowed=google_emails()
    if not (aud and allowed and id_token) or len(id_token)>4096:return None
    r=await client.get('https://oauth2.googleapis.com/tokeninfo',params={'id_token':id_token},timeout=15)
    if r.status_code!=200:return None
    t=r.json();email=str(t.get('email','')).lower()
    ok=(t.get('aud')==aud and t.get('iss') in ('accounts.google.com','https://accounts.google.com')
        and str(t.get('email_verified')).lower()=='true' and int(t.get('exp',0))>time.time() and email in allowed)
    return email if ok else None

def login_page(bot_username,auth_url):
    u=json.dumps(bot_username)[1:-1].replace('"','');a=json.dumps(auth_url)[1:-1].replace('"','')
    return f"""<!doctype html><html lang="uz"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Student Kerek — kirish</title><style>body{{font-family:system-ui,sans-serif;background:#0f172a;color:#e2e8f0;display:flex;min-height:100vh;align-items:center;justify-content:center;margin:0}}
.c{{text-align:center;padding:24px}}h1{{font-size:22px;margin:0 0 8px}}p{{color:#94a3b8;margin:0 0 24px}}</style></head>
<body><div class="c"><h1>Student Kerek</h1><p>Telegram orqali kirish: telefon raqamingizni kiriting va Telegram'da tasdiqlang.</p>
<script async src="https://telegram.org/js/telegram-widget.js?22" data-telegram-login="{u}" data-size="large" data-radius="10" data-auth-url="{a}"></script>
</div></body></html>"""

def message_page(text):
    t=text.replace('&','&amp;').replace('<','&lt;').replace('>','&gt;')
    return f'<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head><body style="font-family:system-ui;background:#0f172a;color:#e2e8f0;padding:32px;text-align:center"><p>{t}</p></body></html>'
