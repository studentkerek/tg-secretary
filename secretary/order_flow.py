"""Durable order state machine. No payment confirmation or deadline promises."""
import re, sqlite3, time, unicodedata, json


def norm(s):
    s=unicodedata.normalize('NFKC', str(s or '')).casefold()
    for ch in '’‘ʻʼ`´': s=s.replace(ch,"'")
    return ' '.join(s.replace('\ufe0f','').split())

SERVICES=[('guide',r'metodik\s+qo.llanma|metodikalıq\s+qollanba|методик\w*\s+қолланба|методическ\w*\s+пособие'),('lesson',r'dars\s+ishlanma|sabaq\s+islenbe|сабақ\s+исленбе|дарс\s+ишланма|план\s+урока'),('retrain',r'qayta\s+tayyor|qayta\s+tayarla|қайта\s+таяр|переподготов'),('kurs',r'kurs|курс'),('referat',r'referat|реферат'),('ppt',r'prezent|presentation|slayd|слайд|презент'),('maqola',r'maqala|maqola|мақала|макала|статья|статью'),('tezis',r'tezis|тезис'),('crossword',r'kross|crossword|кросс'),('metod',r'metod|метод')]
NEG=r"\b(?:yo'q|joq|жоқ|жок|йўқ|нет|не\s+(?:надо|начинайте|делайте)|bekor|бийкар|отмен\w*|qimmat|qımbat|қымбат|кымбат|дорого|arzon|arzan|арзан|скидк\w*|chegirma|biraq|biroq|lekin|бирақ|бирак|бірақ|но|однако|кут\w*|kuti\w*|подожд\w*|кейин|keyin)\b"
REFUSAL=r"\b(?:yo'q|joq|жоқ|жок|йўқ|нет|не\s+(?:надо|начинайте|делайте)|bekor|бийкар|отмен\w*|qimmat|qımbat|қымбат|кымбат|дорого|arzon|arzan|арзан|скидк\w*|chegirma|подожд\w*)\b"
YES=r"^(?:(?:bo'ldi|boldi|bo'pti|boldı|болди|болды|бўлди|болды)\s*[,!.]?\s*(?:ishlay\s*bering|ishlayvering|isley\s+beri[nń]|ислей\s+бери[нң]|ишлай\s*беринг)|ha|xa|xo'p|hop|ho'p|xop|mayli|roziman|awa|áwa|aua|axa|aha|maqul|maqúl|аўа|ауа|ава|аха|мақул|ҳа|ха|хоп|майли|да|хорошо|согласен|согласна|ok|okay|ок|👍|👌|✅|ishlay\s*bering|ishlayvering|boshlayvering|isley\s+beri[nń]|ислей\s+бери[нң]|начинайте|делайте)(?=$|[\s,.!;:👍👌✅])"

def exact_yes(text):
    # Strict, whole-message assent: optional affirmation + explicit start command.
    # Do not allow a question, condition, price negotiation or unrelated text to start a paid job.
    if '?' in text: return False
    v=norm(text).strip(' .,!;:')
    v=re.sub(r'[,!.;:]+',' ',v); v=' '.join(v.split())
    lead=r"(?:ha|xa|xo'p|hop|ho'p|xop|mayli|roziman|awa|áwa|aua|axa|aha|maqul|maqúl|аўа|ауа|ава|аха|мақул|ҳа|ха|хоп|майли|да|хорошо|согласен|согласна|ok|okay|ок|bo'ldi|boldi|boldı|boldu|болди|болды|бўлди|бўлды|bo'pti)"
    command=r"(?:ishlay\s*ber(?:ing|in)|ishlayver(?:ing|in)|boshlayver(?:ing|in)|boshlang|isley\s*beri[nń]|isley\s*bereberi[nń]|исле[йи]\s*бер[иыі][нң]|ислейвер[иыі][нң]|ишлай\s*берин[г]?|ишлайверин[г]?|бошлайверин[г]?|начинайте|делайте|приступайте)"
    emoji=r'[👍👌✅]'
    return bool(re.fullmatch(r'(?:(?:'+lead+r')(?:\s+'+command+r')?|'+command+r')(?:\s*'+emoji+r')?|'+emoji,v))

def affirmative(s):
    v=norm(s).strip(' .,!;:')
    if '?' in v or re.search(NEG,v) or re.search(r'\b(?:narx|baha|баҳа|баха|цена|стоимость|qancha|qansha|қанша|канша|сколько)\b',v) or re.search(r'\d[\d ,.]*(?:so\'m|sum|сум|сўм|ming|miń|мын|мың|руб)',v): return False
    if re.search(r'\b(?:emas|emes|емес|не\s+соглас\w*|не\s+могу|ойлан\w*|o.ylab|oylap|подумаю)\b',v): return False
    return exact_yes(s) or bool(re.match(YES,v))

def language(s):
    v=norm(s)
    if re.search(r"[әөңү]|\b(?:исле[йи]\w*|буйыртпа\w*|жумыс\w*|талаплар|ҳәм|хаккында|ҳаққында|сағант|тилинде)\b",v): return "qqc"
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
    special=bool(re.search(r'matematik|математик|(?:qaraqalpaq|qoraqalpoq)\s+tili?\b|(?:қарақалпақ|каракалпак)\s+тили?\b',v))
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
    topic_match=re.search(r'(?:^|[\n.!?]\s*|(?<=\s))(?:(?:mavzu(?:si)?|tema(?:s[ıi])?|тема(?:сы|сын)?|мавзу(?:си)?|тематика))\s*(?:[:=–—-]\s*|\s+)([^\n]+)',text,re.I)
    if topic_match:
        candidate=clean_topic(topic_match.group(1))
        if candidate: fields['topic']=candidate
    m=re.search(r'(?:talablar|талаплар|требования|izoh)\s*[:=]\s*([^\n]+)',text,re.I)
    if m: fields['notes']=m.group(1).strip()[:1200]
    m=re.search(r'\b(?:ertaga|erteńge|erteń|erten|ertenge|bugun|búgin|бүгин|бугин|бугун|ертен|ертең|эртага|завтра|сегодня|послезавтра|\d{1,2}(?:[-–]\d{1,2})?\s*(?:kun|kún|күн|кун|дн[яей]+))\b[^\n.!?]*',text,re.I)
    if m: fields['deadline']=m.group(0).strip()[:150]
    if 'deadline' not in fields:
        tm=re.search(r'(?:sa[áa]t|soat|са[ағг]т|саат|сағант|сагант|час(?:ов)?|к)\s*\d{1,2}[:.]\d{2}(?:\s*(?:ге|га|gacha|ge|ǵa))?',text,re.I)
        if tm: fields['deadline']=tm.group(0).strip()
    lang_match=WORK_LANGUAGE.search(text)
    if lang_match: fields['language']=lang_match.group(0).strip()[:100]
    return fields

# Customer wording is deliberately accepted in Latin, Cyrillic and common unaccented spellings.
WORK_LANGUAGE=re.compile(r"(?<!\w)(?:(?:qaraqalpaq|qoraqalpoq|karakalpak|қарақалпақ|каракалпак|қорақалпоқ|коракалпок)(?:sha|cha|ша|ча|ский|ском|\s+(?:tilinde|tilida|tilde|tilin(?:de|da)|тилинде|тилида|тилде|язык[еа]?))|(?:o[‘’'ʻʼ`]?zbek|uzbek|ўзбек|узбек|өзбек|озбек)(?:cha|ша|ча|ский|ском|\s+(?:tilida|tilinde|тилида|тилинде))|ruscha|rus\s+tilida|rus\s+tilinde|русча|русском|русский|рус\s+тилинде|рус\s+тилида|english|inglizcha|ingliz\s+tilida|английском|английский|инглиз\s+тилида|латын|lotin|latin|кирилл(?:ица)?)(?!\w)",re.I)

def no_extras(text):
    return bool(re.fullmatch(r"(?:qosımsha\s+|qo.s(h)?imcha\s+|қосымша\s+|қўшимча\s+)?(?:talab\w*|талап\w*|талаб\w*|требовани\w*)\s+(?:joq|yo.q|жоқ|жок|йўқ|нет|emas|emes)|нет\s+(?:дополнительных\s+)?требований",norm(text).strip(" .!")))

def clean_topic(value):
    # Never include the separate language declaration in the saved topic.
    lang_match=WORK_LANGUAGE.search(value)
    if lang_match:
        before=value[:lang_match.start()].strip(' \t\n:;,.!?–—-')
        after=value[lang_match.end():].strip(' \t\n:;,.!?–—-')
        value=before or after
    else: value=value.strip()
    value=re.split(r'[.!?]\s*(?=(?:talablar|талаплар|требования|izoh|ertaga|erteń|завтра|ертең|ертен)\b)',value,maxsplit=1,flags=re.I)[0]
    value=re.sub(r'(?:\s+)(?:tili|til|тил|язык)\s*[:=]\s*$','',value,flags=re.I).strip(' \t\n:;,.!?–—-')
    if not value or len(value)>500 or re.search(r'\b(?:qaysi|qaysı|қайсы|кандай|қандай|какой|какая)\b',norm(value)): return ''
    return value

def contextual_details(text, fields, active):
    """Use a free-form answer as a topic only in an active, incomplete request."""
    result=dict(fields or {})
    if not active or active.get('status')!='negotiating': return result
    if not result.get('language') and not active.get('language') and re.fullmatch(r'(?:(?:qaraqalpaq|qoraqalpoq|karakalpak|қарақалпақ|каракалпак|қорақалпоқ|коракалпок|uzbek|o[‘’\'ʻʼ`]?zbek|ўзбек|узбек|өзбек|озбек|rus|рус|russian|english|инглиз|ingliz))',norm(text).strip(' .,!;:')):
        result['language']=text.strip(' .,!;:')[:100]
        return result
    if result.get('topic') or active.get('topic') not in ('',None,'Mavzu aniqlashtirilmoqda'): return result
    if not active.get('quantity') or result.get('service') or result.get('quantity') or result.get('deadline') or result.get('notes') or result.get('payment_claim'): return result
    v=norm(text)
    if no_extras(text) or affirmative(text) or requirement_changes(text) or text.startswith('[') or '?' in text or re.search(NEG,v): return result
    candidate=clean_topic(text)
    if not candidate or not re.search(r'[^\W\d_]',candidate) or re.search(r"\b(?:salom|assalom|ассалом|салом|привет|rahmat|рахмат|спасибо|narx|baha|баҳа|баха|цена|qancha|qansha|қанша|канша|сколько|kerak|kerek|керек|керак|ishlay|isley|ислей|ишлай|tayyor|таяр|готов|xato|хато|қәте|кате|исправ|тўғрила|туўырла|ha|awa|аўа|ауа|да|ok|mayli|майли|болды|boldi|boldı)\b",norm(candidate)): return result
    if len(candidate)>2 and len(candidate.split())<=30: result['topic']=candidate
    return result

LABELS={
'uz':('Jami','Ishlayveraymi? Ha yoki 👍 yuboring.','Buyurtma qoralamaga saqlandi. Egasi tekshiradi.','so‘m','bet','slayd','savol','dona'),
'qq':('Jámi','Isley bereyin be? Awa yamasa 👍 jiberiń.','Buyırtpa qoralamaǵa saqlandı. Iyesi tekseredi.','sum','bet','slayd','soraw','dana'),
'qqc':('Жәми','Ислей берейин бе? Аўа ямаса 👍 жибериң.','Буйыртпа қораламаға сақланды. Ийеси тексереди.','сум','бет','слайд','сораў','дана'),
'uzc':('Жами','Ишлайверайми? Ҳа ёки 👍 юборинг.','Буюртма қораламага сақланди. Эгаси текширади.','сўм','бет','слайд','савол','дона'),
'ru':('Итого','Начинать работу? Ответьте Да или 👍.','Заявка сохранена. Владелец проверит заказ.','сум','стр.','слайд','вопрос','шт.')}
NAMES={'referat':('Referat','Referat','Реферат','Реферат','Реферат'),'kurs':('Kurs ishi','Kurs jumısı','Курс жумысы','Курс иши','Курсовая работа'),'ppt':('Prezentatsiya','Prezentaciya','Презентация','Презентация','Презентация'),'maqola':('Maqola','Maqala','Мақала','Мақола','Статья'),'tezis':('Tezis','Tezis','Тезис','Тезис','Тезисы'),'crossword':('Krossvord','Krossvord','Кроссворд','Кроссворд','Кроссворд'),'lesson':('Dars ishlanmasi','Sabaq islenbesi','Сабақ исленбеси','Дарс ишланмаси','План урока'),'guide':('Metodik qo‘llanma','Metodikalıq qollanba','Методикалық қолланба','Методик қўлланма','Методическое пособие'),'metod':('Metodlar','Metodlar','Методлар','Методлар','Методы'),'retrain':('Qayta tayyorlash','Qayta tayarlaw','Қайта таярлаў','Қайта тайёрлаш','Переподготовка')}

# Amounts are configured by the owner; no model may choose a monetary amount.
EXTRAS = {
    'screenshots': (2000, r"skrinshot|screenshot|скриншот|скриншотлар|экран\w*\s+сним" , ('Skrinshotlar','Skrinshotlar','Скриншотлар','Скриншотлар','Скриншоты')),
    'formulas': (2000, r"mathtype|math type|formul\w*|формул\w*", ('Murakkab formulalar','Formulalar','Формулалар','Формулалар','Формулы')),
    'citations': (1500, r"snoska|сноск\w*|footnote|izohli\s+havola|silteme|сілтеме", ('Snoskalar','Siltemeler','Сноскалар','Сноскалар','Сноски')),
    'diagrams': (1500, r"diagramm?\w*|diagram\w*|grafik\w*|график\w*|диаграмм\w*|chizma\w*|sızılma\w*|сызылма\w*|чизма\w*|черт[её]ж\w*", ('Chizma va diagrammalar','Sızılma hám diagrammalar','Сызылма ҳәм диаграммалар','Чизма ва диаграммалар','Чертежи и диаграммы')),
    'special_layout': (1000, r"maxsus\s+(?:shablon|format|dizayn)|individual\s+dizayn|arnawlı\s+(?:dizayn|format)|арнаўлы\s+(?:дизайн|формат)|махсус\s+(?:шаблон|дизайн|формат)|индивидуальн\w*\s+(?:дизайн|оформлен)|сложн\w*\s+оформлен", ('Maxsus format','Arnawlı format','Арнаўлы формат','Махсус формат','Особое оформление')),
}
DEFAULT_POLICY={'smart_pricing':True,'extra_percent':20,'extra_limit':5000, **{'extra_'+k:v[0] for k,v in EXTRAS.items()}}

def policy(c):
    result=DEFAULT_POLICY.copy()
    for row in c.execute('SELECT key,value FROM meta'):
        k,v=row
        if k in result:
            try: result[k]=(v=='on') if k=='smart_pricing' else max(0,int(v))
            except (ValueError,TypeError): pass
    return result

def requirement_changes(text):
    # Match explicit requirements, including short follow-up messages. Negative requests remove a charge.
    found={}
    for k,(_,pat,_) in EXTRAS.items():
        for m in re.finditer(pat,norm(text)):
            before=norm(text)[max(0,m.start()-28):m.start()]
            after=re.sub(r'^\w+', '', norm(text)[m.end():m.end()+45])
            neg=bool(re.search(r"(?:\b(?:bez|без|не нужно|не надо|не нужны|no|without)\s*)$",before) or re.match(r"\s*(?:[-–]\s*)?(?:shart emas|kerak emas|kerek emes|bolmasin|bo'lmasin|болмасын|болмасин|керек емес|керак эмас|қоспа\w*|қосба\w*|qo'shma\w*|qospa\w*|не нуж\w*|не надо|не требу\w*|siz\b)",after))
            # Questions about a requirement alone should not add a charge.
            if '?' in text and not re.search(r"kerak|kerek|қос|керак|керек|нуж|добав|qo'sh|qos|bo'lsin|bolsın|болсын",norm(text)): continue
            found[k]=not neg
    return found

UNKNOWN_PATTERNS = [
    ('Mustaqil ish',r"mustaqil\s+ish|[óo]z\s+betin(?:she|che)|[өо]з\s+бетинше|мустақил\s+иш|самостоятельн\w*\s+работ"),('Diplom ishi',r"diplom|диплом"),('Biznes reja',r"biznes\s+reja|бизнес[ -]план|бизнес\s+реже"),
    ('Loyiha',r"loyiha|joybar|joybarı|жойбар|лойиҳа|проект|proyekt|proekt|project"),
    ('Laboratoriya ishi',r"laboratoriya|лаборатор\w*"),('Amaliy ish',r"amaliy\s+ish|ámeliy\s+jumıs|амелий\s+жумыс|практическ\w*\s+работ"),
    ('Dastur',r"dastur|programma|программа|дастур"),('Veb sayt',r"veb\s*sayt|web\s*site|веб[ -]?сайт|сайт"),
    ('Tarjima',r"tarjima|awdarma|аўдарма|таржима|перевод\s+текста"),('Test',r"test\w*|тест\w*"),
    ('Diplom taqdimoti',r"diplom\s+taqdimot"),('Infografika',r"infografika|инфографик\w*"),
]
def unknown_service(text):
    v=norm(text)
    if re.search(REFUSAL,v): return None
    if not re.search(r"kerak|kerek|керек|керак|исле|isle|ishla|tayyor|таяр|тайёр|нуж|сдела|подготов|narx|qancha|қанша|канша|цена|сколько|buyurt|буйырт",v): return None
    for name,pat in UNKNOWN_PATTERNS:
        m=re.search(pat,v)
        if m: return m.group(0)
    return None

def custom_details(text, rates, fields=None):
    result=dict(fields or {})
    v=norm(text)
    matches=[]
    for r in rates:
        if not r['code'].startswith('custom_'): continue
        for a in [r['name'],*(r.get('aliases') or '').split(','),*(['óz betinshe','oz betinshe','өз бетинше','оз бетинше','mustaqil ish','мустақил иш'] if re.search(r'mustaqil|betinshe|бетинше|мустақил',norm(r['name'])) else [])]:
            a=norm(a)
            if a and re.search(r'(?<!\w)'+re.escape(a)+r'(?!\w)',v):
                matches.append(r); break
    if result.get('service'):
        r=next((r for r in rates if r['code']==result['service']),None)
        if r:
            q=quantity_for_unit(text,r['unit'])
            if q: result['quantity']=q
            elif requirement_changes(text) and r['unit']!='dona' and result.get('quantity') and not re.search(r'(?:referat|реферат|kurs|курс|slayd|слайд)\w*\s+\d{1,4}\b',v): result.pop('quantity',None)
        return result
    if len(matches)!=1: return result
    r=matches[0]; result['service']=r['code']
    q=quantity_for_unit(text,r['unit'])
    if q: result['quantity']=q
    elif r['unit']=='dona': result['quantity']=1
    else: result.pop('quantity',None)
    return result

def quantity_for_unit(text,unit):
    patterns={'bet':r'bet\w*|бет\w*|страниц\w*|стр\.?','slayd':r'slayd\w*|слайд\w*','savol':r'savol\w*|soraw\w*|сораў\w*|савол\w*|вопрос\w*','dona':r'dona|dana|дана|шт\b'}
    pat=patterns.get(unit)
    if not pat: return None
    nums=re.findall(r'(?<!\d)(\d{1,4})\s*(?:'+pat+r')',norm(text))
    return int(nums[0]) if len(set(nums))==1 and 0<int(nums[0])<=10000 else None

def extra_keys(o):
    try: return set(json.loads(o.get('extra_keys') or '[]')) & EXTRAS.keys()
    except (TypeError,ValueError): return set()

def price_extras(o, keys, cfg):
    base=int(o['quantity'] or 0)*int(o['unit_price'] or 0)
    # Complex presentation tariff already includes complex/custom design.
    chargeable=keys-({'special_layout'} if o['rate_code']=='ppt_complex' else set())
    limit=min(base*cfg['extra_percent']//100,cfg['extra_limit']) if cfg['smart_pricing'] else 0
    # Allocate within the aggregate ceiling, keeping each individual charge visible.
    lines={}
    for k in EXTRAS:
        if k in chargeable:
            value=min(cfg['extra_'+k],max(0,limit-sum(lines.values())))
            if value: lines[k]=value
    return base,lines

EXTRA_HEADERS={'uz':('Asosiy narx','Qo‘shimcha talablar uchun','Qo‘shimcha talab bo‘lsa, oldindan ayting.'),'qq':('Tiykarǵı baha','Qosımsha talaplar ushın','Qosımsha talap bolsa, aldın ala aytıń.'),'qqc':('Тийкарғы баҳа','Қосымша талаплар ушын','Қосымша талап болса, алдын ала айтың.'),'uzc':('Асосий нарх','Қўшимча талаблар учун','Қўшимча талаб бўлса, олдиндан айтинг.'),'ru':('Основная стоимость','Дополнительные требования','Если есть дополнительные требования, сообщите заранее.')}

def quote(o,lang):
    total,question,_,currency,*units=LABELS[lang]
    idx=list(LABELS).index(lang); base=o['rate_code'].split('_')[0]
    name=NAMES.get(base,(o['service'],)*5)[idx]
    unit=units[['bet','slayd','savol','dona'].index(o['unit'])] if o['unit'] in ('bet','slayd','savol','dona') else o['unit']
    fmt=lambda n:f'{n:,}'.replace(',',' ')
    if o['rate_code'].startswith('custom_'): name=o['service']
    base_amount=o['quantity']*o['unit_price']
    first, extra, note=EXTRA_HEADERS[lang]
    lines=[f"{name}: {o['quantity']} {unit} × {fmt(o['unit_price'])} {currency} = {fmt(base_amount)} {currency}"]
    charges=json.loads(o.get('extra_breakdown') or '{}')
    if charges:
        lines.append(extra+':')
        lines.extend(f"• {EXTRAS[k][2][idx]}: +{fmt(v)} {currency}" for k,v in charges.items() if k in EXTRAS)
    if o.get('topic') and o['topic']!='Mavzu aniqlashtirilmoqda':
        lines.append(('Mavzu','Tema','Тема','Мавзу','Тема')[idx]+': '+o['topic'])
    if o.get('language'):
        lines.append(('Til','Til','Тил','Тил','Язык')[idx]+': '+o['language'])
    lines.extend([f"{total}: {fmt(o['total'])} {currency}",note,question])
    return '\n'.join(lines)


def migrate(c):
    cols={r[1] for r in c.execute('PRAGMA table_info(orders)')}
    for name,typ in [('rate_code','TEXT'),('quote_text','TEXT'),('quote_id','INTEGER'),('confirmed_id','INTEGER'),('updated','INTEGER'),('customer_lang','TEXT'),('extra_keys',"TEXT DEFAULT '[]'"),('extra_breakdown',"TEXT DEFAULT '{}'"),('base_total','INTEGER'),('extra_total','INTEGER DEFAULT 0')]:
        if name not in cols: c.execute(f'ALTER TABLE orders ADD COLUMN {name} {typ}')
    c.execute('CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT)')
    if 'aliases' not in {r[1] for r in c.execute('PRAGMA table_info(rates)')}: c.execute("ALTER TABLE rates ADD COLUMN aliases TEXT DEFAULT ''")
    c.execute('CREATE TABLE IF NOT EXISTS order_events(message_id INTEGER PRIMARY KEY, processed INTEGER NOT NULL)')
    c.execute('CREATE INDEX IF NOT EXISTS idx_orders_chat_status ON orders(conn_id,chat_id,status,id)')


def process(c,event,fields,customer):
    """One atomic event, replay-safe. Returns order ID or None. Never changes paid."""
    mid=event['id']; cid=event['conn_id']; chat=str(event['chat_id']); text=event['content']
    if c.execute('SELECT 1 FROM order_events WHERE message_id=?',(mid,)).fetchone(): return None
    cols={r[1] for r in c.execute('PRAGMA table_info(orders)')}
    active_filter=" AND COALESCE(studio_legacy,0)=0 AND COALESCE(studio_closed,0)=0 AND COALESCE(studio_hold,0)=0" if 'studio_legacy' in cols else ''
    current=c.execute("SELECT * FROM orders WHERE conn_id=? AND chat_id=? AND status IN ('negotiating','new')"+active_filter+" ORDER BY id DESC LIMIT 1",(cid,chat)).fetchone()
    o=dict(current) if current else None; oid=o['id'] if o else None
    now=int(time.time()); f=contextual_details(text,fields,o) if event['role']=='user' else (fields or {})
    if event['role']=='assistant':
        if o and o['status']=='negotiating' and o['quote_text'] and norm(text)==norm(o['quote_text']):
            c.execute('UPDATE orders SET quote_id=?,updated=? WHERE id=?',(mid,now,oid))
        elif o and o['status']=='negotiating' and o['quote_id']:
            c.execute('UPDATE orders SET quote_id=NULL,updated=? WHERE id=?',(now,oid))
    elif event['role']=='user':
        if f.get('payment_claim'):
            c.execute('INSERT INTO order_events VALUES(?,?)',(mid,now)); return None
        changes=requirement_changes(text)
        if no_extras(text): f.pop('topic',None); f.pop('notes',None)
        # AI may only classify a literal latest-message phrase; it cannot set a price.
        changes.update({k:v for k,v in f.get('extra_changes',{}).items() if k in EXTRAS and k not in changes and type(v) is bool})
        previous_keys=extra_keys(o) if o else set()
        new_keys=(previous_keys | {k for k,v in changes.items() if v}) - {k for k,v in changes.items() if not v}
        changed=new_keys!=previous_keys
        service=f.get('service'); qty=f.get('quantity')
        if o and changes and not service: qty=quantity_for_unit(text,o['unit'])
        explicit=bool(service and (qty is None or (type(qty) is int and 1<=qty<=10000)))
        # Do not interpret payment, attachments, or rejection as consent.
        if o and o['status']=='negotiating' and o['quote_id'] and mid>o['quote_id'] and affirmative(text) and not changed and not (f.get('payment_claim')) and not (service and service!=o['rate_code']) and not (qty and qty!=o['quantity']) and not any(f.get(k) and norm(f[k])!=norm(o.get(k)) for k in ('topic','language')):
            c.execute("UPDATE orders SET status='new',confirmed_id=?,evidence=?,notified=0,updated=? WHERE id=? AND status='negotiating'",(mid,text[:500],now,oid))
            o['status']='new'
        elif explicit and (not o or (o['status']=='new' and (service!=o['rate_code'] or (qty and qty!=o['quantity']) or (f.get('topic') and o['topic']!='Mavzu aniqlashtirilmoqda' and f['topic']!=o['topic'])))) and not f.get('payment_claim') and not re.search(REFUSAL,norm(text)):
            rate=c.execute('SELECT * FROM rates WHERE code=?',(service,)).fetchone()
            if rate:
                r=dict(rate); qty=qty or 0; oid=c.execute("INSERT INTO orders(conn_id,chat_id,source_id,customer,service,topic,quantity,unit,unit_price,total,language,deadline,notes,evidence,status,paid,created,notified,rate_code,updated,customer_lang) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'negotiating',0,?,1,?,?,?)",(cid,chat,mid,customer[:180],r['name'],f.get('topic') or 'Mavzu aniqlashtirilmoqda',qty,r['unit'],r['price'],qty*r['price'],f.get('language',''),f.get('deadline',''),f.get('notes',''),'',now,service,now,f.get('_reply_lang') or language(text))).lastrowid
                o=dict(c.execute('SELECT * FROM orders WHERE id=?',(oid,)).fetchone())
                previous_keys=set(); new_keys={k for k,v in changes.items() if v}; changed=bool(new_keys)
        elif o and o['status']=='negotiating':
            # Revised quantity/service => invalidate previous quote and require fresh confirmation.
            if (re.search(REFUSAL,norm(text)) and not changed and not no_extras(text)) or re.search(r'\b(?:bekor|бийкар|отмен\w*)\b',norm(text)):
                c.execute("UPDATE orders SET quote_id=NULL,quote_text=NULL,updated=? WHERE id=?",(now,oid)); o['quote_id']=None; o['quote_text']=None
                if re.search(r"\b(?:bekor|бийкар|отмен\w*)\b",norm(text)):
                    c.execute("UPDATE orders SET status='cancelled' WHERE id=?",(oid,)); o['status']='cancelled'
            if o['status']=='negotiating' and ((service and service!=o['rate_code']) or (qty and qty!=o['quantity'])):
                r=c.execute('SELECT * FROM rates WHERE code=?',(service or o['rate_code'],)).fetchone(); n=qty or o['quantity']
                if r and type(n) is int and 0<=n<=10000:
                    c.execute('UPDATE orders SET rate_code=?,service=?,quantity=?,unit=?,unit_price=?,total=?,quote_id=NULL,quote_text=NULL,updated=? WHERE id=?',(r['code'],r['name'],n,r['unit'],r['price'],n*r['price'],now,oid))
                    o=dict(c.execute('SELECT * FROM orders WHERE id=?',(oid,)).fetchone())
        if o:
            # A changed paid/accepted order is never silently increased; paid orders require manual review.
            if o['status']=='new' and changed and not o['paid'] and o.get('rate_code') and price_extras(o,new_keys,policy(c))[0]+sum(price_extras(o,new_keys,policy(c))[1].values())!=o['total']:
                c.execute("UPDATE orders SET status='negotiating',quote_id=NULL,quote_text=NULL,confirmed_id=NULL,evidence='',notified=1 WHERE id=?",(oid,))
                o['status']='negotiating'; o['quote_text']=None
            if o['status']=='negotiating' and (changed or not o.get('quote_text')):
                base,charges=price_extras(o,new_keys,policy(c))
                c.execute('UPDATE orders SET base_total=?,extra_total=?,extra_keys=?,extra_breakdown=?,total=?,quote_text=NULL,quote_id=NULL,updated=? WHERE id=?',(base,sum(charges.values()),json.dumps(sorted(new_keys)),json.dumps(charges),base+sum(charges.values()),now,oid))
            if o['status']=='new' and changed and not o['paid']:
                c.execute('UPDATE orders SET extra_keys=? WHERE id=?',(json.dumps(sorted(new_keys)),oid))
            if changes:
                # Store requirement details even if price ceiling is reached.
                notes=(o.get('notes') or '')
                if text.strip() not in notes.split('\n'): f['notes']=(notes+'\n'+text.strip()).strip()[-2000:]
            detail_changed=any(isinstance(f.get(k),str) and f[k].strip() and norm(f[k])!=norm(o.get(k)) for k in ('topic','language','notes'))
            if o['status']=='negotiating' and (detail_changed or no_extras(text)):
                c.execute('UPDATE orders SET quote_id=NULL,quote_text=NULL WHERE id=?',(oid,))
            for key in ('topic','language','deadline','notes'):
                val=f.get(key)
                if isinstance(val,str) and val.strip(): c.execute(f'UPDATE orders SET {key}=?,updated=? WHERE id=? AND status IN (\'new\',\'negotiating\')',(val.strip()[:{'topic':500,'language':100,'deadline':150,'notes':2000}[key]],now,oid))
            o=dict(c.execute('SELECT * FROM orders WHERE id=?',(oid,)).fetchone())
            if o['status']=='negotiating' and o['rate_code'] and o['quantity']>0 and not o['quote_text'] and (changed or no_extras(text) or not re.search(REFUSAL,norm(text))):
                q=quote(o,o['customer_lang'] or language(text)); c.execute('UPDATE orders SET quote_text=?,updated=? WHERE id=?',(q,now,oid))
    c.execute('INSERT INTO order_events VALUES(?,?)',(mid,now))
    return oid
