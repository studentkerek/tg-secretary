"""Karakalpak inline order wizard. No model decides prices or consent."""
import json, re, secrets, time, sqlite3
from . import order_flow as flow

NOTICE = 'Dıqqat! Buyırtpańızdı Berdimurat qadaǵalaydı hám tayar jumıstı tekseredi. Men jasalma intellekt járdemshisimen: buyırtpa túrin anıqlayman hám jumıstı tayarlawda Berdimuratqa járdem beremen.'
NAMES = {'referat':'Referat','referat_special':'Matematika / qaraqalpaq tili referatı','kurs':'Kurs jumısı','maqola':'Maqala','tezis':'Tezis','crossword':'Krossvord','ppt':'Prezentaciya','ppt_complex':'Quramalı dizaynlı prezentaciya','ppt_special':'Matematika / qaraqalpaq tili prezentaciyası','metod':'Metodlar toplamı','lesson':'Sabaq islenbesi','guide':'Metodikalıq qollanba','retrain':'Qayta tayarlaw'}
UNITS={'bet':'bet','slayd':'slayd','savol':'soraw','dona':'dana'}
LANGS=['Qaraqalpaq tilinde','Ózbek tilinde','Rus tilinde','Inglis tilinde']
DEADLINES=['Búgin','Erteń','3 kún ishinde','Kelisim boyınsha']
TTL=1800

def migrate(c):
    c.execute('''CREATE TABLE IF NOT EXISTS customer_menu(conn_id TEXT,chat_id TEXT,token TEXT NOT NULL UNIQUE,step TEXT NOT NULL,data TEXT NOT NULL,updated INTEGER NOT NULL,PRIMARY KEY(conn_id,chat_id))''')

def get(c,cid,chat):
    r=c.execute('SELECT * FROM customer_menu WHERE conn_id=? AND chat_id=?',(cid,str(chat))).fetchone()
    if not r or int(time.time())-r['updated']>TTL: return None
    d=dict(r); d['data']=json.loads(d['data']); return d

def save(c,cid,chat,step,data):
    token=secrets.token_urlsafe(12)
    c.execute('INSERT OR REPLACE INTO customer_menu VALUES(?,?,?,?,?,?)',(cid,str(chat),token,step,json.dumps(data,ensure_ascii=False),int(time.time())))
    return get(c,cid,chat)

def clear(c,cid,chat): c.execute('DELETE FROM customer_menu WHERE conn_id=? AND chat_id=?',(cid,str(chat)))

def name(r):
    # Custom tariff names are owner-provided; avoid displaying untranslated labels.
    if r.get('menu_label'): return r['menu_label']
    if r['code'] in NAMES: return NAMES[r['code']]
    v=flow.norm(r['name'])
    for pat,label in [(r'mustaqil|betinshe|бетинше|мустақил','Óz betinshe jumıs'),(r'diplom|диплом','Diplom jumısı'),(r'amaliy|ámeliy|амалий|әмелий','Ámeliy jumıs'),(r'labora|лаборатор','Laboratoriya jumısı'),(r'tarjima|awdarma|перевод','Awdarma'),(r'biznes|business','Biznes-reje'),(r'excel|xlsx','Excel kestesi'),(r'dastur|program|программ','Programmalastırıw'),(r'dizayn|design','Dizayn')]:
        if re.search(pat,v): return label
    return 'Qosımsha xızmet'

def offer(text):
    v=flow.norm(text).strip(' !.,?')
    return bool(re.fullmatch(r'(?:/menu|menu|menyu|меню|buyırtpa|buyurtpa|буйыртпа|xızmetler|хызметлер|assal[aá]wma\s+[aá]leykum|assalomu\s+alaykum|assalamu\s+aleykum|assalama\s+aleykum|ассал[ао]ум[ао]\s+ал[еий]+кум|ассалаўма\s+алейкум|salem|s[aá]lem|сәлем|салем|салам|salom|hello|привет|здравствуйте)',v))

def view(s,rates):
    """Return text and rows of (label, action). Callback data uses short indexes."""
    step=s['step']; d=s['data']; rows=[]
    if step=='service':
        text='Assalawma áleykum! Qanday xızmet kerek? Tómendegi túymelerden birin tańlań.'
        by_code={r['code']:r for r in rates}
        page=int(d.get('page',0)); start=page*20
        items=[(name(by_code[code]),f's{i}') for i,code in enumerate(d['rate_codes']) if code in by_code and start<=i<start+20]
        rows=[items[i:i+2] for i in range(0,len(items),2)]
        nav=[]
        if page>0: nav.append(('⬅ Aldınǵı','prev'))
        if start+20<len(d['rate_codes']): nav.append(('Keyingi ➡','next'))
        if nav: rows.append(nav)
        rows.append([('Basqa xızmet','other')]); rows.append([('Berdimurat penen baylanısıw','owner')])
    elif step=='quantity':
        u=UNITS.get(d['unit'],'dana'); text=f'Neshe {u} kerek? Sandı tańlań yamasa xabar etip jazıń.'
        vals=[1,2,3,5] if d['unit']=='dona' else [5,10,15,20,25,30]
        rows=[[(str(n)+' '+u,f'q{n}') for n in vals[i:i+3]] for i in range(0,len(vals),3)]
    elif step=='topic': text='Jumıstıń temasın jazıń. Tapsırma súwrette bolsa, súwretti jiberiwińiz múmkin.'
    elif step=='language':
        text='Jumıs qaysı tilde bolıwı kerek?'; rows=[[(x,f'l{i}')] for i,x in enumerate(LANGS)]
    elif step=='deadline':
        text='Jumıs qashanǵa kerek? Tańlań yamasa anıq kúnin, saatın jazıń.'; rows=[[(x,f'd{i}')] for i,x in enumerate(DEADLINES)]
    elif step=='notes':
        text='Qosımsha talaplarıńız bar ma? Bolsa jazıń. Joq bolsa, tómendegi túymeni basıń.'; rows=[[('Qosımsha talap joq','none')]]
    elif step=='confirm':
        text=d['quote']; rows=[[('✅ Awa, isley beriń','yes')],[('Ózgertiw','edit')]]
    else: raise ValueError('step')
    rows.append([('Erkin jazısıw','free'),('Buyırtpanı biykarlaw','cancel')])
    return text+'\n\n'+NOTICE,rows

def advance(s,action,rates,typed=False):
    """Validate only the current step; return (next_step,data)."""
    step=s['step']; d=dict(s['data']); x=str(action).strip()
    if not typed and x in ('cancel','owner','other'): return x,d
    if step=='service' and not typed and re.fullmatch(r's\d+',x):
        i=int(x[1:]); rs=d.get('rate_codes',[])
        if i>=len(rs): raise ValueError('invalid')
        r=next((r for r in rates if r['code']==rs[i]),None)
        if not r: raise ValueError('rate')
        d.update(service=r['code'],unit=r['unit'],label=name(r)); return 'quantity',d
    if step=='quantity':
        v=x if typed else x.removeprefix('q')
        m=re.fullmatch(r'(\d{1,3})(?:\s+(?:bet|бет|slayd|слайд|soraw|сораў|dana|дана))?',v,re.I)
        if not m or not 1<=int(m[1])<=999: raise ValueError('quantity')
        d['quantity']=int(m[1]); return 'topic',d
    if step=='topic' and typed and 2<=len(x)<=500 and re.search(r'[^\W\d_]',x) and not flow.exact_yes(x):
        d['topic']=x; return 'language',d
    if step=='language':
        if not typed and re.fullmatch(r'l[0-3]',x): d['language']=LANGS[int(x[1])]
        elif typed and 2<=len(x)<=100 and (flow.WORK_LANGUAGE.search(x) or re.fullmatch(r'(?i)(qaraqalpaq|қазақша|қарақалпақ|rus|рус|english|inglis|ózbek|özbek|узбек|өзбек)',x)): d['language']=x
        else: raise ValueError('language')
        return 'deadline',d
    if step=='deadline':
        if not typed and re.fullmatch(r'd[0-3]',x): d['deadline']=DEADLINES[int(x[1])]
        elif typed and 2<=len(x)<=150 and not flow.exact_yes(x): d['deadline']=x
        else: raise ValueError('deadline')
        return 'notes',d
    if step=='notes':
        if not typed and x=='none': d['notes']=''
        elif typed and 1<=len(x)<=2000: d['notes']='' if flow.no_extras(x) else x
        else: raise ValueError('notes')
        return 'complete',d
    raise ValueError('invalid')

def synthetic(d):
    return f"Jańa buyırtpa: {d['label']}, {d['quantity']} {UNITS.get(d['unit'],'dana')}\nTema: {d['topic']}\nTil: {d['language']}\nMúddet: {d['deadline']}\nTalaplar: {d.get('notes') or 'joq'}"

def fields(d):
    return {k:d[k] for k in ('service','quantity','topic','language','deadline','notes')} | {'_reply_lang':'qq'}

# Menu-specific order state: a button can authorize only its own, unchanged quote.
def menu_rates(c):
    return [dict(r) for r in c.execute("SELECT * FROM rates WHERE menu_visible=1 AND price>0 AND (menu_label<>'' OR code NOT LIKE 'custom_%') ORDER BY rowid")]

def configure(c):
    migrate(c)
    cols={r[1] for r in c.execute('PRAGMA table_info(rates)')}
    if 'menu_label' not in cols: c.execute("ALTER TABLE rates ADD COLUMN menu_label TEXT DEFAULT ''")
    if 'menu_visible' not in cols: c.execute('ALTER TABLE rates ADD COLUMN menu_visible INTEGER DEFAULT 1')

def active(s): return bool(s and s['step'] not in ('done','cancelled'))

def open_menu(c,cid,chat):
    return save(c,cid,chat,'service',{'rate_codes':[r['code'] for r in menu_rates(c)]})

def create_quote(c,s,d,customer):
    from . import ai_studio as studio
    r=c.execute('SELECT * FROM rates WHERE code=? AND menu_visible=1 AND price>0',(d['service'],)).fetchone()
    if not r: raise ValueError('rate')
    if c.execute("SELECT 1 FROM orders WHERE conn_id=? AND chat_id=? AND status='negotiating' AND COALESCE(archived,0)=0 AND COALESCE(studio_closed,0)=0",(s['conn_id'],s['chat_id'])).fetchone(): raise ValueError('active order')
    now=int(time.time()); r=dict(r); qty=d['quantity']; keys={k for k,v in flow.requirement_changes(d.get('notes','')).items() if v}
    base,charges=flow.price_extras({'quantity':qty,'unit_price':r['price'],'rate_code':r['code']},keys,flow.policy(c))
    total=base+sum(charges.values())
    oid=c.execute("INSERT INTO orders(conn_id,chat_id,customer,service,topic,quantity,unit,unit_price,total,language,deadline,notes,evidence,status,paid,created,notified,rate_code,updated,customer_lang,extra_keys,extra_breakdown,base_total,extra_total) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'negotiating',0,?,1,?,?,?,?,?,?,?)",(s['conn_id'],s['chat_id'],customer[:180],name(r),d['topic'],qty,r['unit'],r['price'],total,d['language'],d['deadline'],d.get('notes',''),' ',now,r['code'],now,'qq',json.dumps(sorted(keys)),json.dumps(charges),base,sum(charges.values()))).lastrowid
    o=dict(c.execute('SELECT * FROM orders WHERE id=?',(oid,)).fetchone())
    lines=flow.quote(o,'qq').split('\n')[:-2]
    lines[0]=name(r)+': '+lines[0].split(': ',1)[1]
    d.update(order_id=oid,quote_hash=studio.fingerprint(o),quote_delivered=False,quote='\n'.join(lines)+'\nMúddeti: '+d['deadline']+'\nQosımsha talaplar: '+(d.get('notes') or 'Joq')+'\nIsley bereyin be?')
    c.execute('UPDATE orders SET quote_text=? WHERE id=?',(d['quote'],oid))
    return save(c,s['conn_id'],s['chat_id'],'confirm',d)

def cancel_quote(c,s):
    oid=s['data'].get('order_id')
    if oid: c.execute("UPDATE orders SET status='cancelled' WHERE id=? AND status='negotiating' AND conn_id=? AND chat_id=?",(oid,s['conn_id'],s['chat_id']))
    return save(c,s['conn_id'],s['chat_id'],'cancelled',{})

def accept(c,s,model,auto,configured,require_paid):
    from . import ai_studio as studio
    d=s['data']; oid=d.get('order_id')
    if s['step']!='confirm' or not d.get('quote_delivered') or not oid: raise ValueError('no quote')
    row=c.execute('SELECT * FROM orders WHERE id=? AND conn_id=? AND chat_id=?',(oid,s['conn_id'],s['chat_id'])).fetchone()
    if not row: raise ValueError('missing')
    o=dict(row)
    if o['status']!='negotiating' or o.get('archived') or o.get('studio_closed') or o.get('studio_hold') or studio.fingerprint(o)!=d['quote_hash']: raise ValueError('changed')
    evidence='Awa, isley beriń (Telegram tastıyıǵı)'
    c.execute("UPDATE orders SET status='new',evidence=?,studio_consent=?,studio_hash=?,notified=0,updated=? WHERE id=?",(evidence,'menu:'+s['token'],d['quote_hash'],int(time.time()),oid))
    o=dict(c.execute('SELECT * FROM orders WHERE id=?',(oid,)).fetchone()); queued=False
    if auto and configured:
        try: studio.enqueue(c,o,model,require_paid); queued=True
        except ValueError as e: c.execute('UPDATE orders SET studio_reason=? WHERE id=?',(str(e),oid))
    save(c,s['conn_id'],s['chat_id'],'done',{'order_id':oid})
    return oid,queued
