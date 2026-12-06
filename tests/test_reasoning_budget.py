"""V10.8: Gemini thinking must not eat the whole answer budget.

Before the fix a reasoning model could spend the 3000-token cap on thinking,
return empty content with finish_reason=length, and every customer message
ended in the reply-only handoff ("Qol menen juwap kerek").
"""
import asyncio,json
import httpx,pytest
from secretary import miniapp as a,core as s
from test_v10 import db,make_chat

FLASH='google/gemini-3.8-flash'
HYDROGEN='google/gemini-4-hydrogen'
def h(text):return {'role':'customer','text':text,'media':'','created':s.now()}
REPLY=json.dumps({'action':'reply','reply':'Ўәлейкум ассалам. Қандай темада, неше бет керек?','conversation_language':'kk-cyrl','details':{'service':'referat'}},ensure_ascii=False)
CUT={'choices':[{'finish_reason':'length','message':{'content':''}}],'usage':{'completion_tokens':8000,'completion_tokens_details':{'reasoning_tokens':8000}}}
OK={'choices':[{'finish_reason':'stop','message':{'content':REPLY}}]}

@pytest.fixture(autouse=True)
def openrouter(monkeypatch):
    for key,value in {'PROVIDER':'openrouter','MODEL':FLASH,'KEY':'mock-key','BASE':'https://openrouter.ai/api/v1','COMPLEX_MODEL':'','FALLBACK_MODEL':'','REASONING_EFFORT':'low','MAX_TOKENS':8000}.items():
        monkeypatch.setattr(a,key,value)

def run(monkeypatch,responses,history):
    bodies=[]
    def responder(req):
        bodies.append(json.loads(req.content));return httpx.Response(200,json=responses[min(len(bodies),len(responses))-1])
    async def go():
        with s.db() as c:ch=make_chat(c)
        async with httpx.AsyncClient(transport=httpx.MockTransport(responder)) as cl:
            monkeypatch.setattr(a,'client',cl);return await a.analyze(ch,history,[],[],'','')
    return asyncio.run(go()),bodies

def test_openrouter_body_limits_thinking(monkeypatch):
    d,bodies=run(monkeypatch,[OK],[h('Ассалаўма әлейкум, реферат керек еди')])
    assert d['action']=='reply' and len(bodies)==1
    assert bodies[0]['reasoning']=={'effort':'low'} and bodies[0]['max_completion_tokens']==8000

def test_cut_off_answer_retries_full_decision_not_handoff(monkeypatch):
    d,bodies=run(monkeypatch,[CUT,OK],[h('Ассалаўма әлейкум, реферат керек еди')])
    # The retry is the normal JSON decision, so details/quotes keep working.
    assert d['action']=='reply' and d['details']=={'service':'referat'}
    assert len(bodies)==2 and bodies[1]['messages'][0]['content']==bodies[0]['messages'][0]['content']+'\nReturn valid JSON only; if uncertain ask one useful question.'
    assert bodies[1]['max_completion_tokens']==16000 and bodies[1]['reasoning']=={'effort':'low'}

def test_high_effort_is_lowered_on_retry(monkeypatch):
    monkeypatch.setattr(a,'REASONING_EFFORT','high')
    d,bodies=run(monkeypatch,[CUT,OK],[h('15 бет реферат керек')])
    assert bodies[0]['reasoning']=={'effort':'high'} and bodies[1]['reasoning']=={'effort':'low'}

def test_cut_off_twice_reports_clear_error(monkeypatch):
    with pytest.raises(a.TruncatedDecision):run(monkeypatch,[CUT,CUT],[h('15 бет реферат керек')])

def test_invalid_json_still_uses_reply_only_recovery(monkeypatch):
    bad={'choices':[{'finish_reason':'stop','message':{'content':'not json'}}]}
    text={'choices':[{'finish_reason':'stop','message':{'content':'Қандай темада керек?'}}]}
    d,bodies=run(monkeypatch,[bad,text],[h('Реферат керек')])
    assert d['action']=='handoff' and bodies[1]['messages'][0]['content'].startswith('You are the disclosed')

def test_effort_can_be_disabled(monkeypatch):
    monkeypatch.setattr(a,'REASONING_EFFORT','')
    _,bodies=run(monkeypatch,[OK],[h('Реферат керек')])
    assert 'reasoning' not in bodies[0]

def test_openai_never_gets_reasoning_param(monkeypatch):
    monkeypatch.setattr(a,'PROVIDER','openai')
    _,bodies=run(monkeypatch,[OK],[h('Реферат керек')])
    assert 'reasoning' not in bodies[0] and bodies[0]['response_format']=={'type':'json_object'}

def test_complex_cut_off_falls_back_to_flash_full_decision(monkeypatch):
    monkeypatch.setattr(a,'COMPLEX_MODEL',HYDROGEN)
    d,bodies=run(monkeypatch,[CUT,OK],[h('Реферат хам слайд ислеу керек')])
    assert [b['model'] for b in bodies]==[HYDROGEN,FLASH] and d['action']=='reply'
    assert not bodies[1]['messages'][0]['content'].startswith('You are the disclosed')
