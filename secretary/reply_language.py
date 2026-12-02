"""Owner policy: customer-facing replies are Karakalpak, never Uzbek.
Work/document language is independent. Default Cyrillic for attachment-only chats.
"""
import re

def choose(text='',history=()):
    candidates=[text]+[h.get('content','') for h in reversed(history) if h.get('role')=='user']
    for value in candidates:
        if not value or value.startswith('[') or re.fullmatch(r'(?i)(?:ok|okay|ок|👍|👌|✅|[\d\s.,!?]+)',value.strip()): continue
        if re.search('[А-Яа-яЁёӘәӨөҮүҢңҚқҒғҲҳЎў]',value): return 'qqc'
        if re.search('[A-Za-zÁáǴǵŃńÚúÍıÓó]',value): return 'qq'
    return 'qqc'

def owner(lang): return 'Бул мәселе бойынша Бердимурат пенен байланысың.' if lang=='qqc' else 'Bul másele boyınsha Berdimurat penen baylanısıń.'
def payment(lang): return 'Хабарыңызды алдым. Төлемди Бердимурат тексергеннен кейин хабар беремиз.' if lang=='qqc' else 'Xabarıńızdı aldım. Tólemdi Berdimurat teksergennen keyin xabar beremiz.'
def media_question(lang,category,missing=''):
    if category=='receipt': return payment(lang)
    if category=='task':
        return ('Сүўреттеги тапсырманы көрдим. '+(missing or 'Қандай жумыс ислеў керек, неше бет ямаса слайд керек?')) if lang=='qqc' else ('Súwrettegi tapsırmanı kórdim. '+(missing or 'Qanday jumıs islew kerek, neshe bet yamasa slayd kerek?'))
    return 'Жиберген файлыңызды алдым. Мазмунын анық оқый алмадым. Тапсырманы қысқаша жазып ямаса анығырақ сүўрет жибериң.' if lang=='qqc' else 'Jibergen faylıńızdı aldım. Mazmunın anıq oqıy almadım. Tapsırmanı qısqasha jazıp yamasa anıǵıraq súwret jiberiń.'

def instruction(lang):
    return '\nOWNER LANGUAGE RULE: All customer-facing responses MUST be natural Karakalpak (Qaraqalpaq), '+('Cyrillic' if lang=='qqc' else 'Latin')+' alphabet. Never answer in Uzbek, Kazakh, Russian or English even if asked for a document in that language. A requested document language does NOT change chat language. Do not repeat questions answered in customer messages or attachment analysis. Only ask missing details. If a photo cannot be read, ask for a clearer photo, do not refer to Berdimurat automatically.'

def wrong(text,lang):
    # Catch common leaked Uzbek/russian boilerplate; proper names and quoted titles may be mixed.
    return bool(re.search(r"\b(?:iltimos|bog[‘’']?laning|buyurtmangiz|qabul qilindi|tayyorlash|yozing|nechta|so['‘’]m|qo['‘’]shimcha|o['‘’]zbekcha javob|илтимос|боғланинг|буюртмангиз|қабул қилинди|ёзинг|қандай хизмат керак|пожалуйста|свяжитесь|заказ принят|пришлите|уточните)\b",text,re.I))


def clarify(lang):
    return 'Түсиникли. Қандай жәрдем кереклигин қысқаша жазып жибериң.' if lang=='qqc' else 'Túsinikli. Qanday járdem kerekligin qısqasha jazıp jiberiń.'
