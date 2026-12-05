import asyncio,json
import httpx,pytest
from secretary import miniapp as a,core as s
from test_v10 import db,make_chat

def h(text):return {'role':'customer','text':text,'media':''}

@pytest.mark.parametrize('first', ['not json','{"action":"silent"}','{"action":"handoff","reply":""}', '{"action":"reply","reply":"Хабарыңызды алдым. Бердимуратқа көрсетемен."}'])
def test_real_text_recovery(monkeypatch,first):
    monkeypatch.setattr(a,'PROVIDER','openai');monkeypatch.setattr(a,'BASE','https://api.openai.com/v1');monkeypatch.setattr(a,'KEY','fake');monkeypatch.setattr(a,'MODEL','gpt-6.2-sol');monkeypatch.setattr(a,'FALLBACK_MODEL','')
    seen=[]
    def respond(req):
        body=json.loads(req.content);seen.append(body)
        raw=first if len(seen)==1 else 'Реферат неше бет, презентация неше слайд болсын?'
        return httpx.Response(200,json={'choices':[{'message':{'content':raw},'finish_reason':'stop'}]})
    async def run():
        with s.db() as c:ch=make_chat(c)
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            monkeypatch.setattr(a,'client',client)
            d=await a.analyze(ch,[h('Реферат хам слайд ислеп бериń')],[],[],'','')
            assert 'презентация' in d['reply'] and d['action']=='handoff'
    asyncio.run(run());assert len(seen)==2 and seen[0]['response_format']=={'type':'json_object'} and 'response_format' not in seen[1]
    with s.db() as c:assert s.one(c,'SELECT count(*) n FROM orders')['n']==0

@pytest.mark.parametrize('raw',['{"action":','```json\nabc','analysis: I should answer','5000 sum','1234567890123456','[SILENT]'])
def test_bad_text(raw):
    with pytest.raises(a.InvalidDecision):a.recover_text(raw,[h('Referat kerek')])

def test_version():assert a.health()['version']=='10.7-quote-confirmation'
