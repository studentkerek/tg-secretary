import unittest
from secretary import order_flow as f, ai_studio as a
import order_flow_test

class V84Test(unittest.TestCase):
    def setUp(self):
        self.fx=order_flow_test.FlowTest(); self.fx.setUp(); self.c=self.fx.c; a.migrate(self.c)
    def tearDown(self): self.fx.tearDown()
    def message(self,t):
        old=self.c.execute('SELECT * FROM orders ORDER BY id DESC LIMIT 1').fetchone()
        e=self.fx.event(t); o=self.fx.last(); a.observe(self.c,e,dict(old) if old else None,o['id']); return self.fx.last()
    def complete(self):
        self.message('5 бет презентация керек'); self.message('Тема Психодиагностика'); return self.message('Озбек тилинде, сағант 14:00 ге керек')
    def test_screenshot(self):
        o=self.complete(); self.assertEqual(o['topic'],'Психодиагностика'); self.assertEqual(o['language'],'Озбек тилинде'); self.assertEqual(o['total'],5000); self.assertIn('14:00',o['deadline']); self.assertIn('Ислей берейин',o['quote_text']); self.fx.sent(); o=self.message('Талаплар жок'); self.assertEqual(o['status'],'negotiating'); self.assertIsNone(o['quote_id']); self.assertIn('5 000',o['quote_text']); self.fx.sent(); o=self.message('Ислейберын'); self.assertTrue(o['studio_consent']); a.enqueue(self.c,o,'mock'); self.assertEqual(self.fx.last()['status'],'work')
    def test_owner_start(self):
        o=self.complete(); a.owner_start(self.c,o,'mock'); self.assertEqual(self.fx.last()['status'],'work'); self.assertEqual(self.c.execute('SELECT count(*) FROM studio_jobs').fetchone()[0],1)
        with self.assertRaises(ValueError): a.owner_start(self.c,self.fx.last(),'mock')
    def test_archive(self):
        o=self.complete(); a.owner_start(self.c,o,'mock'); self.assertEqual(a.archive_all(self.c),1); self.assertTrue(self.fx.last()['archived']); self.assertEqual(self.c.execute('SELECT state FROM studio_jobs').fetchone()[0],'cancelled')
        with self.assertRaises(ValueError): a.owner_start(self.c,self.fx.last(),'mock')
        self.message('Янги 5 бет реферат керек'); self.assertNotEqual(self.fx.last()['id'],o['id'])
    def test_retry_400(self):
        o=self.complete(); a.owner_start(self.c,o,'mock'); self.c.execute("UPDATE studio_jobs SET state='failed',error='OpenAI HTTP 400' "); a.owner_start(self.c,self.fx.last(),'mock'); self.assertEqual(self.c.execute('SELECT state FROM studio_jobs').fetchone()[0],'queued'); self.assertEqual(self.c.execute('SELECT count(*) FROM studio_jobs').fetchone()[0],1)
    def test_language(self):
        self.assertEqual(f.language('Ислейберин'),'qqc'); self.assertEqual(f.language('Озбек тилинде, сағант 14:00 ге керек'),'qqc'); self.assertTrue(f.no_extras('Талаплар жок')); self.assertEqual(f.details('Өзбек тилинде')['language'],'Өзбек тилинде')
if __name__=='__main__': unittest.main()
