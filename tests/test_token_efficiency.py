import asyncio,json,re
import httpx,pytest
from secretary import miniapp as a,core as s
from test_v10 import db,make_chat,sample


def h(text,role='customer',created=None,media=''):
    return {'role':role,'text':text,'created':created or s.now(),'media':media}


def history():
    old=[h('Ekologiya referat 15 bet qaraqalpaq tilinde, erteńge',created=s.now()-90000),h('15 000 sum',role='owner',created=s.now()-90000)]
    old += [h('Boshqa xabar '+str(i),'owner' if i%2 else 'customer') for i in range(42)]
    return old+[h('Eki topar ushın metodika kerek')]


def examples():
    return '\n\n'.join(f'{i}.\nMijaz: '+('Metodika eki topar ushın kerek' if i==47 else 'Referat '+str(i)+' bet')+'\nJuwap: '+('Neshe minutqa?' if i==47 else 'Teması qanday?') for i in range(1,51))


def test_history_compaction_and_unchanged_source():
    with s.db() as c:ch=make_chat(c)
    hist=history(); original=json.dumps(hist)
    context=a.customer_context(ch,hist,[],[],'',examples(),[])
    assert len(context['history'])==16
    assert len(context['older_excerpts'])<=4
    assert context['history'][-1]['text']==hist[-1]['text']
    assert json.dumps(hist)==original
    assert context['current_details']['quantity']==15


def test_latest_batch_never_truncated():
    with s.db() as c:ch=make_chat(c)
    hist=[h('earlier','owner')]+[h(f'talap {i}') for i in range(24)]
    context=a.customer_context(ch,hist,[],[],'','',[])
    assert [x['text'] for x in context['history'][-24:]]==[x['text'] for x in hist[-24:]]


def test_relevant_examples_not_first_five():
    with s.db() as c:ch=make_chat(c)
    context=a.customer_context(ch,[h('Eki toparǵa metodika kerek')],[],[],'',examples(),[])
    assert '47.' in context['examples'] and 'Neshe minutqa?' in context['examples']
    assert len(re.findall(r'(?m)^\d+\.',context['examples']))<=5
    assert len(context['examples'])<=a.EXAMPLE_CHARS


def test_example_pairs_without_numbers():
    with s.db() as c:ch=make_chat(c)
    raw='Mijaz: Referat\nJuwap: Neshe bet?\nMijaz: Курс жумысы\nJuwap: Темасы қандай?'
    context=a.customer_context(ch,[h('Курс жумысы керек')],[],[],'',raw,[])
    assert 'Mijaz: Курс жумысы\nJuwap: Темасы қандай?' in context['examples']


def test_quote_and_custom_rates_preserved():
    with s.db() as c:ch=make_chat(c,'quoted',s.make_quote(c,sample()))
    rates=[{'code':'custom','name':'New project','price':7654,'unit':'dona'}]
    context=a.customer_context(ch,[h('Awa')],rates,[],'My style','',[])
    assert context['last_delivered_quote']==json.loads(ch['quote'])
    assert context['rates']==rates and context['owner_style']=='My style'


def test_relevant_older_order_and_latest_kept():
    with s.db() as c:ch=make_chat(c)
    past=[{'topic':f'Other {i}','status':'done','created':s.now()-i} for i in range(8)]
    past[7].update(topic='Ekologiya referat',status='work')
    context=a.customer_context(ch,[h('Ekologiya referat tayar ma?')],[],[],'','',past)
    assert len(context['past_orders'])==3
    assert context['past_orders'][0]['topic']=='Other 0'
    assert any(r['topic']=='Ekologiya referat' for r in context['past_orders'])


def test_old_specific_details_preserved_in_excerpt():
    with s.db() as c:ch=make_chat(c);ch['details']='{}'
    hist=[h('Gul ekini metodika tema, 20 minut, 2 topar',created=s.now()-90000),h('Awa','owner')]+[h('other','owner') for _ in range(25)]+[h('Gul ekini metodika haqida')]
    context=a.customer_context(ch,hist,[],[],'','',[])
    assert any('20 minut' in m['text'] and m['sent_at'] for m in context['older_excerpts'])


def test_filenames_and_redaction():
    with s.db() as c:ch=make_chat(c)
    context=a.customer_context(ch,[h('1234567890123456',media=json.dumps({'kind':'document','name':'task.docx'}))],[],[],'','',[])
    assert context['history'][-1]['filename']=='task.docx'
    assert '1234567890123456' not in json.dumps(a.redact_data(context))


def test_single_api_call_no_summary_charge(monkeypatch):
    monkeypatch.setattr(a,'PROVIDER','openai');monkeypatch.setattr(a,'KEY','fake');monkeypatch.setattr(a,'MODEL','fake');monkeypatch.setattr(a,'FALLBACK_MODEL','')
    seen=[]
    def respond(req):
        seen.append(json.loads(req.content))
        return httpx.Response(200,json={'choices':[{'message':{'content':'{"action":"reply","reply":"Neshe minutqa?","conversation_language":"kk"}'}}]})
    async def run():
        with s.db() as c:ch=make_chat(c)
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            monkeypatch.setattr(a,'client',client)
            assert (await a.analyze(ch,history(),[],[],'',examples()))['action']=='reply'
    asyncio.run(run());assert len(seen)==1
    ctx=json.loads(seen[0]['messages'][1]['content'][0]['text'])
    assert len(ctx['history'])==16 and len(ctx['examples'])<=1200
