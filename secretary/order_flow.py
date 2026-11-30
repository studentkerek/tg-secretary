"""Durable order state machine. No payment confirmation or deadline promises."""
import re, sqlite3, time, unicodedata


def norm(s):
    s=unicodedata.normalize('NFKC', str(s or '')).casefold()
    for ch in '’‘ʻʼ`´': s=s.replace(ch,"'")
    return ' '.join(s.replace('\ufe0f','').split())

SERVICES=[('guide',r'metodik\s+qo.llanma|metodikalıq\s+qollanba|методик\w*\s+қолланба|методическ\w*\s+пособие'),('lesson',r'dars\s+ishlanma|sabaq\s+islenbe|сабақ\s+исленбе|дарс\s+ишланма|план\s+урока'),('retrain',r'qayta\s+tayyor|qayta\s+tayarla|қайта\s+таяр|переподготов'),('kurs',r'kurs|курс'),('referat',r'referat|реферат'),('ppt',r'prezent|presentation|slayd|слайд|презент'),('maqola',r'maqala|maqola|мақала|макала|статья|статью'),('tezis',r'tezis|тезис'),('crossword',r'kross|crossword|кросс'),('metod',r'metod|метод')]
NEG=r"\b(?:yo'q|joq|жоқ|жок|йўқ|нет|не\s+(?:надо|начинайте|делайте)|bekor|бийкар|отмен\w*|qimmat|qımbat|қымбат|кымбат|дорого|arzon|arzan|арзан|скидк\w*|chegirma|biraq|biroq|lekin|бирақ|бирак|бірақ|но|однако|кут\w*|kuti\w*|подожд\w*|кейин|keyin)\b"
YES=r"^(?:ha|xa|xo'p|hop|ho'p|xop|mayli|roziman|awa|áwa|aua|axa|aha|maqul|maqúl|аўа|ауа|ава|аха|мақул|ҳа|ха|хоп|майли|да|хорошо|согласен|согласна|ok|okay|ок|👍|👌|✅|ishlay\s*bering|ishlayvering|boshlayvering|isley\s+beri[nń]|ислей\s+бери[нң]|начинайте|делайте)(?=$|[\s,.!;:👍👌✅])"

def affirmative(s):
    v=norm(s).strip(' .,!;:')
    if '?' in v or re.search(NEG,v) or re.search(r'\b(?:narx|baha|баҳа|баха|цена|стоимость|qancha|qansha|қанша|канша|сколько)\b',v) or re.search(r'\d[\d ,.]*(?:so\'m|sum|сум|сўм|ming|miń|мын|мың|руб)',v): return False
    if re.search(r'\b(?:emas|emes|емес|не\s+соглас\w*|не\s+могу|ойлан\w*|o.ylab|oylap|подумаю)\b',v): return False
    return bool(re.match(YES,v))

def language(s):
    v=norm(s)
    if re.search(r'\b(?:да|здравствуйте|нужно|нужен|сделайте|реферат\s+на|страниц\w*|согласен|завтра|оплатил|перевод)\b',v): return 'ru'
    if re.search('[а-яёқғўҳүңөә]',v):
        return 'uzc' if re.search(r'\b(?:керак|ишлай|пул|тўлов|эртага|ҳа|хоп)\b',v) else 'qqc'
    if re.search(r'[áǵńúıó]|\b(?:isley|awa|kerek|erteń|qaraqalpaq|sabaq|jumıs)\b',v): return 'qq'
    return 'uz'

def details(text):
    v=norm(text)
    codes=[code for code,pat in SERVICES if re.search(pat,v)]
    # Prefer specific services above generic metod, and avoid multiple unrelated services.
    if 'guide' in codes or 'lesson' in codes: codes=[c for c in codes if c!='metod']
    code=codes[0] if len(codes)==1 else None
    special=bool(re.search(r'matematik|математик|qaraqalpaq\s+til|qoraqalpoq\s+til|қарақалпақ\s+тил|каракалпак\s+тил',v))
    if code=='ppt':
        if re.search(r'murakkab|qıyın|qiyin|сложн\w*|күрдели',v): code='ppt_complex'
        elif special: code='ppt_special'
    if code=='referat' and special: code='referat_special'
    quantities=re.findall(r'(?<!\d)(\d{1,4})\s*(?:bet\w*|бет\w*|страниц\w*|стр\.?|slayd\w*|слайд\w*|savol\w*|soraw\w*|сораў\w*|савол\w*|вопрос\w*|dona|дана|шт\b)',v)
    if not quantities and code:
        quantities=re.findall(r'(?:referat|реферат|kurs|курс|slayd|слайд)\w*\s+(\d{1,4})\b',v)
    qty=int(quantities[0]) if len(set(quantities))==1 and 0<int(quantities[0])<=10000 else None
    if not qty and code in ('lesson','guide','retrain','metod'): qty=1
    fields={}
    if code: fields['service']=code
    if qty: fields['quantity']=qty
    for key,pattern in [('topic',r'(?:mavzu|tema|тема|мавзу|темасы|тематика)\s*[:=]\s*([^\n]+)'),('notes',r'(?:talablar|талаплар|требования|izoh)\s*[:=]\s*([^\n]+)')]:
        m=re.search(pattern,text,re.I)
        if m: fields[key]=m.group(1).strip()[:500 if key=='topic' else 1200]
    m=re.search(r'\b(?:ertaga|erteńge|erteń|erten|ertenge|bugun|búgin|бүгин|бугин|бугун|ертен|ертең|эртага|завтра|сегодня|послезавтра|\d{1,2}(?:[-–]\d{1,2})?\s*(?:kun|kún|күн|кун|дн[яей]+))\b[^\n.!?]*',text,re.I)
    if m: fields['deadline']=m.group(0).strip()[:150]
    m=re.search(r'(?:o.zbekcha|uzbekcha|qaraqalpaqsha|qoraqalpoqcha|ruscha|русском|русский|қарақалпақша|каракалпакша|ўзбекча|узбекча|латын|latin|кирилл)',v)
    if m: fields['language']=m.group(0)[:100]
    return fields

LABELS={
'uz':('Jami','Ishlayveraymi? Ha yoki 👍 yuboring.','Buyurtma qoralamaga saqlandi. Egasi tekshiradi.','so‘m','bet','slayd','savol','dona'),
'qq':('Jámi','Isley bereyin be? Awa yamasa 👍 jiberiń.','Buyırtpa qoralamaǵa saqlandı. Iyesi tekseredi.','sum','bet','slayd','soraw','dana'),
'qqc':('Жәми','Ислей берейин бе? Аўа ямаса 👍 жибериң.','Буйыртпа қораламаға сақланды. Ийеси тексереди.','сум','бет','слайд','сораў','дана'),
'uzc':('Жами','Ишлайверайми? Ҳа ёки 👍 юборинг.','Буюртма қораламага сақланди. Эгаси текширади.','сўм','бет','слайд','савол','дона'),
'ru':('Итого','Начинать работу? Ответьте Да или 👍.','Заявка сохранена. Владелец проверит заказ.','сум','стр.','слайд','вопрос','шт.')}
NAMES={'referat':('Referat','Referat','Реферат','Реферат','Реферат'),'kurs':('Kurs ishi','Kurs jumısı','Курс жумысы','Курс иши','Курсовая работа'),'ppt':('Prezentatsiya','Prezentaciya','Презентация','Презентация','Презентация'),'maqola':('Maqola','Maqala','Мақала','Мақола','Статья'),'tezis':('Tezis','Tezis','Тезис','Тезис','Тезисы'),'crossword':('Krossvord','Krossvord','Кроссворд','Кроссворд','Кроссворд'),'lesson':('Dars ishlanmasi','Sabaq islenbesi','Сабақ исленбеси','Дарс ишланмаси','План урока'),'guide':('Metodik qo‘llanma','Metodikalıq qollanba','Методикалық қолланба','Методик қўлланма','Методическое пособие'),'metod':('Metodlar','Metodlar','Методлар','Методлар','Методы'),'retrain':('Qayta tayyorlash','Qayta tayarlaw','Қайта таярлаў','Қайта тайёрлаш','Переподготовка')}

def quote(o,lang):
    total,question,_,currency,*units=LABELS[lang]
    idx=list(LABELS).index(lang); base=o['rate_code'].split('_')[0]
    name=NAMES.get(base,(o['service'],)*5)[idx]
    unit=units[['bet','slayd','savol','dona'].index(o['unit'])] if o['unit'] in ('bet','slayd','savol','dona') else o['unit']
    fmt=lambda n:f'{n:,}'.replace(',',' ')
    return f"{name}: {o['quantity']} {unit} × {fmt(o['unit_price'])} {currency}\n{total}: {fmt(o['total'])} {currency}\n{question}"


def migrate(c):
    cols={r[1] for r in c.execute('PRAGMA table_info(orders)')}
    for name,typ in [('rate_code','TEXT'),('quote_text','TEXT'),('quote_id','INTEGER'),('confirmed_id','INTEGER'),('updated','INTEGER'),('customer_lang','TEXT')]:
        if name not in cols: c.execute(f'ALTER TABLE orders ADD COLUMN {name} {typ}')
    c.execute('CREATE TABLE IF NOT EXISTS order_events(message_id INTEGER PRIMARY KEY, processed INTEGER NOT NULL)')
    c.execute('CREATE INDEX IF NOT EXISTS idx_orders_chat_status ON orders(conn_id,chat_id,status,id)')


def process(c,event,fields,customer):
    """One atomic event, replay-safe. Returns order ID or None. Never changes paid."""
    mid=event['id']; cid=event['conn_id']; chat=str(event['chat_id']); text=event['content']
    if c.execute('SELECT 1 FROM order_events WHERE message_id=?',(mid,)).fetchone(): return None
    current=c.execute("SELECT * FROM orders WHERE conn_id=? AND chat_id=? AND status IN ('negotiating','new') ORDER BY id DESC LIMIT 1",(cid,chat)).fetchone()
    o=dict(current) if current else None; oid=o['id'] if o else None
    now=int(time.time()); f=fields or {}
    if event['role']=='assistant':
        if o and o['status']=='negotiating' and o['quote_text'] and norm(text)==norm(o['quote_text']):
            c.execute('UPDATE orders SET quote_id=?,updated=? WHERE id=?',(mid,now,oid))
        elif o and o['status']=='negotiating' and o['quote_id']:
            c.execute('UPDATE orders SET quote_id=NULL,updated=? WHERE id=?',(now,oid))
    elif event['role']=='user':
        if f.get('payment_claim'):
            c.execute('INSERT INTO order_events VALUES(?,?)',(mid,now)); return None
        service=f.get('service'); qty=f.get('quantity'); explicit=bool(service and (qty is None or (type(qty) is int and 1<=qty<=10000)))
        # Do not interpret payment, attachments, or rejection as consent.
        if o and o['status']=='negotiating' and o['quote_id'] and mid>o['quote_id'] and affirmative(text) and not (f.get('payment_claim')) and not (service and service!=o['rate_code']) and not (qty and qty!=o['quantity']):
            c.execute("UPDATE orders SET status='new',confirmed_id=?,evidence=?,notified=0,updated=? WHERE id=? AND status='negotiating'",(mid,text[:500],now,oid))
            o['status']='new'
        elif explicit and (not o or (o['status']=='new' and (service!=o['rate_code'] or (qty and qty!=o['quantity']) or (f.get('topic') and o['topic']!='Mavzu aniqlashtirilmoqda' and f['topic']!=o['topic'])))) and not f.get('payment_claim') and not re.search(NEG,norm(text)):
            rate=c.execute('SELECT * FROM rates WHERE code=?',(service,)).fetchone()
            if rate:
                r=dict(rate); qty=qty or 0; oid=c.execute("INSERT INTO orders(conn_id,chat_id,source_id,customer,service,topic,quantity,unit,unit_price,total,language,deadline,notes,evidence,status,paid,created,notified,rate_code,updated,customer_lang) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'negotiating',0,?,1,?,?,?)",(cid,chat,mid,customer[:180],r['name'],f.get('topic') or 'Mavzu aniqlashtirilmoqda',qty,r['unit'],r['price'],qty*r['price'],f.get('language',''),f.get('deadline',''),f.get('notes',''),'',now,service,now,language(text))).lastrowid
                o=dict(c.execute('SELECT * FROM orders WHERE id=?',(oid,)).fetchone())
        elif o and o['status']=='negotiating':
            # Revised quantity/service => invalidate previous quote and require fresh confirmation.
            if re.search(NEG,norm(text)):
                c.execute("UPDATE orders SET quote_id=NULL,quote_text=NULL,updated=? WHERE id=?",(now,oid)); o['quote_id']=None; o['quote_text']=None
                if re.search(r"\b(?:bekor|бийкар|отмен\w*)\b",norm(text)):
                    c.execute("UPDATE orders SET status='cancelled' WHERE id=?",(oid,)); o['status']='cancelled'
            if o['status']=='negotiating' and ((service and service!=o['rate_code']) or (qty and qty!=o['quantity'])):
                r=c.execute('SELECT * FROM rates WHERE code=?',(service or o['rate_code'],)).fetchone(); n=qty or o['quantity']
                if r and type(n) is int and 1<=n<=10000:
                    c.execute('UPDATE orders SET rate_code=?,service=?,quantity=?,unit=?,unit_price=?,total=?,quote_id=NULL,quote_text=NULL,updated=? WHERE id=?',(r['code'],r['name'],n,r['unit'],r['price'],n*r['price'],now,oid))
                    o=dict(c.execute('SELECT * FROM orders WHERE id=?',(oid,)).fetchone())
        if o:
            for key in ('topic','language','deadline','notes'):
                val=f.get(key)
                if isinstance(val,str) and val.strip(): c.execute(f'UPDATE orders SET {key}=?,updated=? WHERE id=? AND status IN (\'new\',\'negotiating\')',(val.strip()[:{'topic':500,'language':100,'deadline':150,'notes':2000}[key]],now,oid))
            o=dict(c.execute('SELECT * FROM orders WHERE id=?',(oid,)).fetchone())
            if o['status']=='negotiating' and o['rate_code'] and o['quantity']>0 and not o['quote_text'] and not re.search(NEG,norm(text)):
                q=quote(o,o['customer_lang'] or language(text)); c.execute('UPDATE orders SET quote_text=?,updated=? WHERE id=?',(q,now,oid))
    c.execute('INSERT INTO order_events VALUES(?,?)',(mid,now))
    return oid
