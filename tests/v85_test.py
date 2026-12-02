import json, os, unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from secretary import customer_media as m, reply_language as rl, order_flow as f, revision_guard as g, ai_studio as a
import order_flow_test

class V85Test(unittest.TestCase):
    def setUp(self):
        self.fx=order_flow_test.FlowTest(); self.fx.setUp(); self.c=self.fx.c; a.migrate(self.c)
    def tearDown(self): self.fx.tearDown()
    def media(self, data, active=None):
        self.fx.mid+=1
        event={'id':self.fx.mid,'role':'user','conn_id':'business','chat_id':1,'content':m.encode(data)}
        return m.store_task(self.c,event,data,[dict(r) for r in self.c.execute('SELECT * FROM rates')],'Test',active,'qqc')
    def test_photo_only_partial_then_complete(self):
        oid=self.media({'category':'task','topic':'Jat ósimlikler','visible_text':'1. Jat ósimlikler\n2. Ilmiy dereklerden mısallar keltiriń','quantity':None})
        o=self.fx.last(); self.assertEqual(o['id'],oid); self.assertEqual(o['quantity'],0); self.assertIn('Ilmiy dereklerden',o['notes']); self.assertIsNone(o['quote_id']); self.assertIsNone(o['studio_consent'])
        self.fx.event('5 бет реферат керек'); o=self.fx.last(); self.assertEqual(o['id'],oid); self.assertEqual(o['total'],5000); self.assertEqual(o['topic'],'Jat ósimlikler'); self.assertIn('Ilmiy dereklerden',o['notes'])
        self.fx.event('Каракалпак тилинде'); self.fx.sent(); before=self.fx.last(); event=self.fx.event('Ислейберын'); a.observe(self.c,event,before,oid); o=self.fx.last(); a.enqueue(self.c,o,'mock'); self.assertEqual(self.fx.last()['status'],'work'); self.assertEqual(self.c.execute('SELECT count(*) FROM studio_jobs').fetchone()[0],1)
    def test_photo_all_requirements(self):
        oid=self.media({'category':'task','topic':'Fotosintez','visible_text':'Fotosintez','service':'referat','quantity':5,'language':'qaraqalpaq tilinde'}); o=self.fx.last(); self.assertEqual(o['id'],oid); self.assertEqual(o['total'],5000); self.assertIn('Ислей берейин',o['quote_text']); self.assertIsNone(o['studio_consent'])
    def test_photo_not_consent(self):
        self.fx.event('5 бет реферат керек'); self.fx.event('Тема Өсимликлер'); self.fx.event('Каракалпак тилинде'); self.fx.sent(); old=self.fx.last(); self.media({'category':'task','visible_text':'Ислей берин 👍','topic':'Өсимликлер'},old); o=self.fx.last(); self.assertIsNone(o['quote_id']); self.assertIsNone(o['studio_consent']); self.assertEqual(o['status'],'negotiating')
    def test_same_as_yesterday(self):
        self.assertFalse(g.is_revision('Тағы кешегидей етип өз бетинше ислеп бериң группам қызына')); self.assertTrue(g.is_revision('Кешеги рефератты туўырлап бериң')); self.assertTrue(g.is_revision('Кешегидей етип, хато жерин туўырла'))
    def test_language_policy(self):
        self.assertEqual(rl.choose('',[{'role':'user','content':'Қарақалпақ тилинде'},{'role':'assistant','content':'Iltimos, yozing'}]),'qqc'); self.assertEqual(rl.choose('👍',[{'role':'user','content':'Qaraqalpaq tilinde'}]),'qq'); self.assertEqual(rl.choose('O‘zbek tilida'),'qq'); self.assertNotIn('Iltimos',rl.owner('qq')); self.assertTrue(rl.wrong('Iltimos, Berdimurat bilan bog‘laning','qq')); self.assertTrue(rl.wrong('Пожалуйста, свяжитесь','qqc'))
    def test_receipt_and_no_invented_qty(self):
        self.assertEqual(m.fields({'category':'receipt','quantity':15},[]),{}); self.assertIsNone(m.clean({'category':'task','visible_text':'1, 2, 3','quantity':'3'})['quantity']); self.assertEqual(m.clean({'category':'task'})['category'],'unclear')
    def test_custom_independent_work(self):
        fields=f.custom_details('Өз бетинше 5 бет керек',[{'code':'custom_1','name':'Mustaqil ish','unit':'bet','aliases':''}],{}); self.assertEqual(fields['service'],'custom_1'); self.assertEqual(fields['quantity'],5)
    def test_language_not_subject_surcharge(self):
        self.assertEqual(f.details('5 бет реферат Каракалпак тилинде')['service'],'referat'); self.assertEqual(f.details('5 bet matematika referat')['service'],'referat_special')

class VisionTest(unittest.IsolatedAsyncioTestCase):
    async def test_request(self):
        bot=SimpleNamespace(get_file=AsyncMock(return_value=SimpleNamespace(download_as_bytearray=AsyncMock(return_value=bytearray(b'jpeg')))))
        msg=SimpleNamespace(photo=[SimpleNamespace(file_id='test',file_size=4)],caption='5 бет реферат')
        answer={'status':'completed','output':[{'type':'message','content':[{'type':'output_text','text':json.dumps({'category':'task','visible_text':'Task','topic':'Task'})}]}]}
        response=SimpleNamespace(status_code=200,json=lambda:answer); client=SimpleNamespace(post=AsyncMock(return_value=response))
        cm=AsyncMock(); cm.__aenter__.return_value=client
        with patch.dict(os.environ,{'OPENAI_API_KEY':'dummy'}),patch.object(m.httpx,'AsyncClient',return_value=cm):
            data=await m.analyze(bot,msg,[])
        self.assertEqual(data['category'],'task'); payload=client.post.call_args.kwargs['json']; self.assertEqual(payload['input'][0]['content'][1]['type'],'input_image'); self.assertFalse(payload['store'])
    async def test_api_error(self):
        bot=SimpleNamespace(get_file=AsyncMock(return_value=SimpleNamespace(download_as_bytearray=AsyncMock(return_value=bytearray(b'jpeg')))))
        msg=SimpleNamespace(photo=[SimpleNamespace(file_id='test',file_size=4)],caption='')
        cm=AsyncMock(); cm.__aenter__.return_value=SimpleNamespace(post=AsyncMock(return_value=SimpleNamespace(status_code=400)))
        with patch.dict(os.environ,{'OPENAI_API_KEY':'dummy'}),patch.object(m.httpx,'AsyncClient',return_value=cm): data=await m.analyze(bot,msg,[])
        self.assertEqual(data['category'],'unclear'); self.assertEqual(data['error'],'http_400')
if __name__=='__main__': unittest.main()
