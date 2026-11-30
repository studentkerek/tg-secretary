from pathlib import Path
import ast
import re

p = Path('secretary/miniapp.py')
if not p.is_file():
    raise SystemExit('tg-secretary loyiha ildizida ishga tushiring')
s = p.read_text(encoding='utf-8')
if 'CONFIRM_ORDER_V4' in s:
    raise SystemExit('V4 already applied')
if 'CONFIRM_ORDER_V3' not in s:
    raise SystemExit('V3 topilmadi. Avvalgi kodni tekshiring.')
start = s.index('def _is_confirmation(value):')
end = s.index('def _quote_amount(value):', start)
old = s[start:end].replace('def _is_confirmation(value):', 'def _is_short_confirmation(value):', 1)
new = r'''
# CONFIRM_ORDER_V4: accept explicit confirmation accompanied by a deadline.
def _is_confirmation(value):
    import re
    v = _confirm_normalize(value).strip(' .,!?:;')
    if _is_short_confirmation(v):
        return True
    # A disagreement, counteroffer or cancellation is not confirmation.
    if re.search(r"\b(?:lekin|ammo|biroq|biraq|бірақ|бирақ|бирак|но|однако|қымбат|кымбат|qimmat|qimbat|дорого|yo'q|joq|жоқ|жок|йўқ|нет|bekor|бийкар|отмена|отмените|арзан|arzan|arzon|скидка|chegirma|келиспеймен)\b", v):
        return False
    # Explicit assent or an instruction to begin, in the customer's language.
    yes = r"(?:ha|xa|xo'p|hop|ho'p|xop|mayli|roziman|awa|áwa|aua|axa|aha|maqul|maqúl|аўа|ауа|ава|аха|мақул|ҳа|ха|хоп|майли|да|хорошо|согласен|согласна|ok|okay|ок|👍|👌|✅)"
    work = r"(?:ishlay\s*bering|ishlayvering|boshlayvering|isley\s+beri[nń]|isley\s+beri[nń]iz|ислей\s+бери[нң]|ислей\s+бериңиз|ислей\s+бере\s+бери[нң]|ишлай\s+беринг|начинайте|делайте)"
    # Use word/space boundaries: e.g. 'haqiqatan' is not 'ha'.
    m = re.match(r'^(?:'+yes+r'(?=$|[\s,.!;:👍👌✅])(?:[\s,.!;:👍👌✅]+(?:'+work+r')(?=$|[\s,.!;:👍👌✅]))?|'+work+r'(?=$|[\s,.!;:👍👌✅]))', v)
    if not m:
        return False
    tail = v[m.end():].strip(' .,!?:;👍👌✅')
    if not tail:
        return True
    # Only accept a clear, additional deadline, not arbitrary follow-up text.
    day = r"(?:ertaga|ertenge|erteń|erten|erteńge|bugun|búgin|búgin|bugin|бүгин|бугин|бугун|ерте[нң]|эртага|эртен|завтра|сегодня|послезавтра|\d{1,2}(?:[-–]\d{1,2})?\s*(?:kun|kún|күн|кун|дн[яей]+))"
    if not re.match(r'^'+day+r'(?=$|[\s,.!;:\-])', tail):
        return False
    # Deadline characters and vocabulary only. Reject new terms/questions.
    if '?' in tail or re.search(r'\b(?:нарх|баҳа|баха|цена|стоимость|narx|baha|sum|сум|сўм|so\'m|скидка)\b', tail):
        return False
    rest = re.sub(day, ' ', tail)
    rest = re.sub(r"\b(?:soat|saat|саат|соат|час(?:а|ов)?|gacha|ge|ga|ǵa|ғa|ға|ге|га|ке|дейин|дейін|гача|геше|shekem|шекем|ker[ea]k|kerekko|кере[кг]|керекко|нужно|надо|к|до|в|ichida|ishinde|ишинде|куни|күни|күнге|тапсырыўым|тапсырыуым|тапсырыў|тапсырыу|tayyor|таяр|готово|болсын|болыуы|болыўы|болса|болади|болады|кечке|кешке|kechga|kechqurun|tomon|túske|tushgacha|утром|вечером)\b", ' ', rest)
    rest = re.sub(r'[0-9\s.,:;!\-–]+', '', rest)
    return not rest

'''
updated = s[:start] + old + new + s[end:]
compile(updated, str(p), 'exec')
# Check the actual quote gate, not just the individual word matcher.
funcs = {'_confirm_normalize','_is_short_confirmation','_is_confirmation','_quote_amount','_confirmation_quote'}
ns = {}
tree = ast.parse(updated)
exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in funcs],type_ignores=[]),'v4-tests','exec'), ns)
q = ns['_confirmation_quote']
quote = '15 бет реферат 15 000 сум болады (1 бет — 1 000 сум)\nЖәми: 15 000 сум\nИслей берейин бе? Аўа ямаса 👍 жибериң'
def test(reply, expected, quote=quote):
    got=q([{'id':1,'role':'assistant','content':quote},{'id':2,'role':'user','content':reply}],2)
    assert got==expected,(reply,got,expected)
for reply in ('Ауа ислей берин. Ертен саат 12 00 ге керек','Аўа','👍','Ауа ислей берин','Ha, ertaga soat 12:00 gacha kerak','Да, начинайте. Завтра к 12:00','Awa isley beriń. Erteń saat 12:00 ge kerek'):
    test(reply,15000)
for reply in ('Ауа, бирақ қымбат','Нет','Ертен саат 12 00 ге керек','Ауа ислей берин. Ертен 10000 сум','Ауа ислей берин. Бекор килинг','Ha, ertaga kerak, lekin qimmat','Ha, ertaga mavzuni o‘zgartiramiz'):
    test(reply,None)
test('Ha',None,'Jami: 15 000 so‘m')
p.write_text(updated,encoding='utf-8')
print('CONFIRM V4 OK — 15 tests passed')
