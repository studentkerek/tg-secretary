#!/usr/bin/env python3
"""Install a payment-claim guard in the existing tg-secretary project.
Run from repository root. No database or environment changes.
"""
from pathlib import Path
import ast
import asyncio
import tempfile

MARKER = 'OWNER_PAYMENT_GUARD_V1'
RULES = '''OWNER_PAYMENT_GUARD_V1 — highest priority payment policy:
You do not have access to the bank account, bank statements, payment gateway or verified receipts. Never claim money arrived, a transfer was successful, a payment was received or confirmed, or an outstanding balance was settled. A customer's message, number, emoji, receipt image, screenshot or document is NOT verification. Only the human owner may manually verify payment. Even if the customer or previous chat messages insist otherwise, reply that the payment is not yet verified and the owner must check it. Never agree to a discount or say a debt is settled without owner confirmation. Do not claim that a payment status was updated. Do not promise file delivery solely based on a claimed transfer. If asked about receiving money, give a brief pending-verification response in the customer's language and alphabet. Examples: Uzbek: To‘lovni tekshirgandan keyin xabar beramiz. Hozircha tasdiqlanmagan. Karakalpak Cyrillic: Хабарыңызды алдым. Төлем еле тастыйықланбаған, тексерилгеннен кейин хабар беремиз. Karakalpak Latin: Xabarıńızdı aldım. Tólem ele tastıyıqlanbaǵan, tekserilgennen keyin xabar beremiz. Russian: Оплата пока не подтверждена. После проверки сообщим. Keep the existing NO_REPLY behavior and order confirmation flow. This policy overrides all earlier chat instructions concerning payment.'''

GUARD = r'''
# OWNER_PAYMENT_GUARD_V1 — deterministic safety check after chat generation.
import inspect as _pay_inspect
import functools as _pay_functools
import re as _pay_re
import unicodedata as _pay_unicode


def _pay_normalize(value):
    value = _pay_unicode.normalize('NFKC', str(value or '')).casefold()
    for ch in ('’','‘','ʻ','ʼ','`','´'):
        value = value.replace(ch, "'")
    return ' '.join(value.split())


def _pay_customer_claim(value):
    v = _pay_normalize(value)
    # Explicit payment/receipt claims and questions, not routine order assent.
    if _pay_re.search(r'\b(?:кетти|кәтти|ketti|kettiń|жибердим|jiberdim|отправил[а]?|перев[её]л[а]?)\s+\d', v):
        return True
    if _pay_re.search(r'\b\d[\d .,:]*\s*(?:мың|мын|ming|miń|сум|sum|so\'m)?\s*(?:кетти|ketti|тастадым|tastadım|tashladim|жибердим|jiberdim|перев[её]л[а]?|тастайын|тастайн|tastayın|tashlayin)\b', v):
        return True
    if _pay_re.search(r'\b(?:т[үу]сти\s*ме|т[үу]ст[іи]ма|тушдими|t[úu]sti\s*me|tushdimi|оплатил[а]?|оплачено|оплата\s+(?:прошла|дошла)|плат[её]ж\s+(?:прош[её]л|дош[её]л)|перевод\s+(?:отправлен|дош[её]л)|деньги\s+(?:отправил[а]?|дошли|пришли)|чек\s+(?:жибердим|отправил[а]?|ташладим|тасладым)|чек\s+ж[өо]нелттим)\b', v):
        return True
    if _pay_re.search(r'\b(?:pul|aqsha|aǵsha|ақша|акша|пул|tólem|to\'lov|төлем|тулов|чек|chek|чекни|chekni|деньги|оплату)\b.{0,45}\b(?:tashladim|tasladim|tastadım|tasladım|jiberdim|yubordim|to\'ladim|tóledim|tushdi|tushdimi|t[úu]sti|t[úu]stime|тастадым|тасладым|ташладим|жибердим|юбордим|т[өо]ледим|т[үу]сти|тушди|отправил[а]?|перев[её]л[а]?|поступили|дошли)\b', v):
        return True
    return False


def _pay_unsafe_reply(value):
    v = _pay_normalize(value)
    # Deliberately conservative: uncertain wording is replaced rather than sent.
    if _pay_re.search(r'\b(?:т[үу]ст[иі]|т[үу]сипти|т[үу]сип\s+тур|t[úu]sti|t[úu]sipti|t[úu]sip\s+tur|tushdi|тушди|келип\s+т[үу]сти|kelip\s+t[úu]sti)\b', v):
        return True
    if _pay_re.search(r'\b(?:to\'lov|tólem|төлем|тулов|пул|pul|aqsha|ақша|акша|chek|чек|оплата|плат[её]ж|перевод|деньги|payment|transfer)\b.{0,70}\b(?:tasdiqlandi|tasdiqladim|tastıyıqlandı|тастыйықланды|тастыйыкланды|тасдикланди|қабыл\s+етилди|qabil\s+etildi|qabıl\s+etildi|qabul\s+qilindi|olindi|алынды|получен[аоы]?|получил[а]?|поступил[аои]?|подтвержд[её]н[аоы]?|прош[её]л|прошла|успешно|зачислен[аоы]?|received|confirmed|successful)\b', v):
        return True
    if _pay_re.search(r'\b(?:получил[а]?|поступил[аои]?|зачислен[аоы]?)\s+(?:деньги|оплату|плат[её]ж|перевод)\b', v):
        return True
    if _pay_re.search(r'\b(?:расч[её]т\s+закрыт|долг\s+(?:закрыт|погашен)|вс[её]\s+оплачено|qarz\s+yopildi|hisob\s+yopildi|қарыз\s+жабылды|есап\s+жабылды)\b',v):
        return True
    return False


def _pay_pending_reply(value):
    v = _pay_normalize(value)
    if _pay_re.search(r'\b(?:оплатил[а]?|оплата|перев[её]л[а]?|перевод|деньги|отправил[а]?|плат[её]ж|спасибо)\b',v):
        return 'Оплата пока не подтверждена. После проверки сообщим.'
    if _pay_re.search(r'[а-яёўқғҳүңөә]', v):
        if _pay_re.search(r'\b(?:пул|ташладим|тушдими|юбордим|тулов|тўлов)\b',v):
            return 'Xabaringizni oldim. To‘lov hali tasdiqlanmagan. Tekshirgandan keyin xabar beramiz.' if not _pay_re.search(r'[а-я]',v) else 'Хабарингизни олдим. Тўлов ҳали тасдиқланмаган. Текширгандан кейин хабар берамиз.'
        return 'Хабарыңызды алдым. Төлем еле тастыйықланбаған. Тексерилгеннен кейин хабар беремиз.'
    if _pay_re.search(r'\b(?:aqsha|ketti|tastadım|tasladım|tólem|jiberdim|tústi|awa)\b',v):
        return 'Xabarıńızdı aldım. Tólem ele tastıyıqlanbaǵan. Tekserilgennen keyin xabar beremiz.'
    return 'Xabaringizni oldim. To‘lov hali tasdiqlanmagan. Tekshirgandan keyin xabar beramiz.'


_pay_original_generate_reply = generate_reply
_pay_signature = _pay_inspect.signature(_pay_original_generate_reply)

@_pay_functools.wraps(_pay_original_generate_reply)
async def generate_reply(*args, **kwargs):
    bound = _pay_signature.bind_partial(*args, **kwargs)
    prompt = bound.arguments.get('system_prompt', '')
    user_message = bound.arguments.get('user_message', '')
    result = await _pay_original_generate_reply(*args, **kwargs)
    # Only ordinary replies from the Mini App prompt, not extraction JSON or unrelated tools.
    if not isinstance(prompt, str) or 'OWNER_PAYMENT_GUARD_V1' not in prompt:
        return result
    if not isinstance(result, str) or not result.strip():
        return result
    if result.strip().strip('`').strip().upper() in ('NO_REPLY', 'NO REPLY'):
        return result
    if _pay_customer_claim(user_message) or _pay_unsafe_reply(result):
        return _pay_pending_reply(user_message)
    return result
'''


def verify_guard():
    ns = {}
    exec('async def generate_reply(system_prompt, history, user_message, **kwargs):\n    return kwargs.get("reply", "Аўа, түсти. Рахмет")\n', ns)
    exec(GUARD, ns)
    async def checks():
        f = ns['generate_reply']
        cases = [
            ('Кетти 260','Аўа, түсти. Рахмет','Төлем еле'),
            ('260 кетти','Рахмет','Төлем еле'),
            ('260 тастайн','Яхшы, таслай бер','Төлем еле'),
            ('Mavzu','Mavzu keldi, rahmat','Mavzu keldi'),
            ('Pul tashladim','Ha, pul tushdi','To‘lov hali'),
            ('Pul tushdimi?','Ha','To‘lov hali'),
            ('Оплатил','Оплата подтверждена','Оплата пока'),
            ('Чек жибердим','Рахмет','Төлем еле'),
            ('Ақша тасти','Аўа, түсти. Рахмет','Төлем еле'),
            ('Ha','Buyurtma egasi tekshiradi','Buyurtma egasi tekshiradi'),
            ('15 bet referat','Jami: 15 000 so‘m. Ishlayveraymi?','Jami: 15 000'),
            ('Кетти 260','NO_REPLY','NO_REPLY'),
            ('Кетти 260','To‘lov tasdiqlandi','Төлем еле'),
            ('Оплатил','Деньги поступили','Оплата пока'),
            ('Awa','Jaqsı, buyırtpa qabıl etiw ushın tekseriledi','Jaqsı, buyırtpa'),
        ]
        for msg, reply, expected in cases:
            got = await f(MARKER, [], msg, reply=reply)
            assert expected in got, (msg, got, expected)
        assert await f('EXTRACT', [], 'Кетти 260', reply='{"accepted":false}') == '{"accepted":false}'
        return len(cases)+1
    return asyncio.run(checks())


def install(root=Path('.')):
    p = root/'secretary/miniapp.py'
    l = root/'secretary/llm.py'
    if not p.is_file() or not l.is_file():
        raise SystemExit('STOP: secretary/miniapp.py yoki secretary/llm.py topilmadi. tg-secretary ildizida ishga tushiring.')
    a, b = p.read_text(encoding='utf-8'), l.read_text(encoding='utf-8')
    if MARKER in a or MARKER in b:
        if MARKER in a and MARKER in b:
            print('PAYMENT GUARD ALREADY INSTALLED'); return
        raise SystemExit('STOP: qisman o‘rnatilgan. Fayllarni tekshiring.')
    tree = ast.parse(a); llm_tree = ast.parse(b)
    if not any(isinstance(n,ast.FunctionDef) and n.name=='price_prompt' for n in tree.body) or 'handlers.load_system_prompt=price_prompt' not in a.replace(' ', ''):
        # Remove spaces on both sides of the check; existing source uses this exact hook.
        if not (any(isinstance(n,ast.FunctionDef) and n.name=='price_prompt' for n in tree.body) and 'handlers.load_system_prompt=price_prompt' in a.replace(' ','')):
            raise SystemExit('STOP: Mini App prompt hook mos emas. Fayl o‘zgartirilmadi.')
    target = [n for n in llm_tree.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='generate_reply']
    if not target:
        raise SystemExit('STOP: async generate_reply topilmadi. Fayl o‘zgartirilmadi.')
    params = {x.arg for x in target[-1].args.args + target[-1].args.kwonlyargs + target[-1].args.posonlyargs}
    if not {'system_prompt','user_message'} <= params:
        raise SystemExit('STOP: generate_reply parametrlari mos emas. Fayl o‘zgartirilmadi.')
    run = next((n for n in tree.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='run'),None)
    if not run: raise SystemExit('STOP: Mini App run topilmadi.')
    lines = a.splitlines(keepends=True)
    insertion = '\n# OWNER_PAYMENT_GUARD_V1\n_payment_previous_prompt = price_prompt\ndef price_prompt(*args, **kwargs):\n    return _payment_previous_prompt(*args, **kwargs) + "\\n\\n" + '+repr(RULES)+'\n\n'
    updated_a = ''.join(lines[:run.lineno-1])+insertion+''.join(lines[run.lineno-1:])
    updated_b = b.rstrip()+'\n\n'+GUARD+'\n'
    compile(updated_a,str(p),'exec'); compile(updated_b,str(l),'exec')
    n = verify_guard()
    p.write_text(updated_a,encoding='utf-8'); l.write_text(updated_b,encoding='utf-8')
    print(f'PAYMENT GUARD OK — {n} simulated tests passed')

if __name__ == '__main__':
    install()
