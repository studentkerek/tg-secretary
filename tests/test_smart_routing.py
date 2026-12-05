import asyncio,json
import httpx,pytest
from secretary import miniapp as a,core as s
from test_v10 import db,make_chat

FLASH='google/gemini-3.8-flash'
HYDROGEN='google/gemini-4-hydrogen'
def h(text,role='customer',media=''):
    return {'role':role,'text':text,'media':media,'created':s.now()}

@pytest.fixture(autouse=True)
def routing(monkeypatch):
    for key,value in {'PROVIDER':'openrouter','MODEL':FLASH,'KEY':'mock-key','BASE':'https://openrouter.ai/api/v1','COMPLEX_MODEL':HYDROGEN,'FALLBACK_MODEL':''}.items():
        monkeypatch.setattr(a,key,value)

@pytest.mark.parametrize('text',['Ассалаўма әлейкум','15 бет реферат керек','Неше сум болады?','Awa isley beriń','Презентация готова?','Рахмет','10 slayd, tema ekologiya','Кешеги жумысым таярма?'])
def test_flash(text):
    assert [x[1] for x in a.model_candidates([h(text)])]==[FLASH]

@pytest.mark.parametrize('text',['Реферат хам слайд ислеу керек','Курс жумысы формулалар, скриншотлар менен болсын','Гречиха туралы 2 топарға басқаша методика керек','Excel va Word uchun SQL dastur hamda diagramma va tahlil kerak','Подготовьте презентацию и статью'])
def test_complex(text):
    assert [x[1] for x in a.model_candidates([h(text)])]==[HYDROGEN,FLASH]

def test_batch_and_old_context():
    assert a.model_candidates([h('Referat kerek'),h('Slayd da kerek')])[0][1]==HYDROGEN
    assert a.model_candidates([h('Referat hám slayd'),h('Neshe bet?','assistant'),h('15 bet')])[0][1]==FLASH

def test_photo_and_receipt():
    assert a.model_candidates([h('Mına tapsırma')],True)[0][1]==HYDROGEN
    assert a.model_candidates([h('Чек')],False)[0][1]==FLASH

def test_disabled(monkeypatch):
    monkeypatch.setattr(a,'COMPLEX_MODEL','')
    assert [x[1] for x in a.model_candidates([h('Referat hám slayd')])]==[FLASH]

def test_duplicate_fallback(monkeypatch):
    monkeypatch.setattr(a,'FALLBACK_MODEL',HYDROGEN);monkeypatch.setattr(a,'FALLBACK_PROVIDER','openrouter');monkeypatch.setattr(a,'FALLBACK_KEY','mock-key')
    assert [x[1] for x in a.model_candidates([h('Referat kerek')])]==[FLASH]
    assert [x[1] for x in a.model_candidates(check_all=True)]==[FLASH,HYDROGEN]

def good():return httpx.Response(200,json={'choices':[{'message':{'content':'{"action":"reply","reply":"Teması qanday?","conversation_language":"kk"}'}}]})

@pytest.mark.parametrize('text,expected',[('Referat kerek',[FLASH]),('Referat hám slayd kerek',[HYDROGEN])])
def test_one_call(monkeypatch,text,expected):
    seen=[]
    def respond(req):seen.append(json.loads(req.content)['model']);return good()
    async def run():
        with s.db() as c:ch=make_chat(c)
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            monkeypatch.setattr(a,'client',client);assert (await a.analyze(ch,[h(text)],[],[],'',''))['action']=='reply'
    asyncio.run(run());assert seen==expected

@pytest.mark.parametrize('status,expected',[(503,[HYDROGEN,FLASH]),(402,[HYDROGEN]),(403,[HYDROGEN])])
def test_complex_failure(monkeypatch,status,expected):
    seen=[]
    def respond(req):
        seen.append(json.loads(req.content)['model'])
        if len(seen)==1:return httpx.Response(status,json={'error':{'message':'unavailable'}})
        return good()
    async def run():
        with s.db() as c:ch=make_chat(c)
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            monkeypatch.setattr(a,'client',client)
            if status==503:assert (await a.analyze(ch,[h('Referat hám slayd kerek')],[],[],'',''))['action']=='reply'
            else:
                with pytest.raises(a.ProviderError):await a.analyze(ch,[h('Referat hám slayd kerek')],[],[],'','')
    asyncio.run(run());assert seen==expected

def test_api_check_both(monkeypatch):
    seen=[]
    def respond(req):seen.append(json.loads(req.content)['model']);return good()
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            monkeypatch.setattr(a,'client',client);r=await a.check();assert all(x['ok'] for x in r['results'])
    asyncio.run(run());assert seen==[FLASH,HYDROGEN]
