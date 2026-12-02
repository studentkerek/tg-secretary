import unittest
from secretary import revision_guard as g, ai_studio as a, order_flow as f
import order_flow_test

class RevisionGuardTests(unittest.TestCase):
    def setUp(self):
        self.fixture=order_flow_test.FlowTest(); self.fixture.setUp(); self.c=self.fixture.c; a.migrate(self.c)
    def tearDown(self): self.fixture.tearDown()
    def order(self): return self.fixture.last()
    def consented(self):
        self.fixture.start('15 bet referat\nMavzu: Pedagogika\nTil: qoraqalpoqcha')
        before=self.order(); e=self.fixture.event('Ha'); a.observe(self.c,e,before,before['id']); return self.order()
    def test_revision_languages(self):
        for text in ["Oldingi 15 bet referatni to‘g‘rilab bering",'xato bor','Кешеги рефератты туўырлап бериң','Исправьте ошибки в курсовой','Қәте бар','aldınǵı jumıs','tuwırlap beriń','avvalgi fayl']:
            self.assertTrue(g.decision(text,f.details(text)),text)
    def test_new_repeat(self):
        text='Yangi 15 bet referat kerak'; self.assertFalse(g.decision(text,f.details(text),previous={'id':3},historical=True))
        text='15 bet referat kerak'; self.assertFalse(g.decision(text,f.details(text),previous={'id':3}))
    def test_new_customer(self):
        text='15 bet referat kerak'; self.assertFalse(g.decision(text,f.details(text)))
    def test_followup_new_order(self): self.assertFalse(g.decision('Ha',{},current={'id':1},previous={'id':2},historical=True))
    def test_reopened_completed(self):
        o=self.consented(); self.c.execute("UPDATE orders SET status='done' WHERE id=?",(o['id'],)); self.c.execute("UPDATE orders SET status='work',studio_consent=?,studio_hash=? WHERE id=?",('owner:1',a.fingerprint(o),o['id'])); self.assertEqual(self.order()['studio_closed'],1); self.assertTrue(a.eligible(self.order()))
        with self.assertRaises(ValueError): a.enqueue(self.c,self.order(),'test')
    def test_retry_block(self):
        o=self.consented(); a.enqueue(self.c,o,'test'); self.c.execute("UPDATE studio_jobs SET state='failed'")
        with self.assertRaises(ValueError): a.enqueue(self.c,self.order(),'test')
    def test_pending_revisions(self):
        o=self.consented(); event={'id':100,'conn_id':'business','chat_id':1,'content':'xato bor'}; g.record(self.c,event,'Test','Tuzatish',o['id']); g.record(self.c,{**event,'id':101,'content':'xatoni tuzatish'},'Test','Tuzatish',o['id']); self.assertTrue(g.pending(self.c,'business',1)); self.assertEqual(self.c.execute('SELECT count(*) FROM studio_manual_requests').fetchone()[0],1); self.assertEqual(self.c.execute('SELECT sample FROM studio_manual_requests').fetchone()[0],'xatoni tuzatish'); self.assertEqual(self.order()['status'],'new')
        with self.assertRaises(ValueError): a.enqueue(self.c,self.order(),'test')
        self.c.execute("UPDATE studio_manual_requests SET state='resolved'"); self.assertFalse(g.pending(self.c,'business',1)); self.assertEqual(self.c.execute('SELECT count(*) FROM studio_jobs').fetchone()[0],0)
    def test_legacy_migration(self):
        o=self.consented(); a.enqueue(self.c,o,'test'); self.c.execute("DELETE FROM meta WHERE key='studio_v81_migrated'"); a.migrate(self.c); self.assertTrue(self.order()['studio_legacy']); self.assertFalse(self.order()['studio_consent']); self.assertEqual(self.c.execute('SELECT state FROM studio_jobs').fetchone()[0],'cancelled'); self.assertTrue(a.eligible(self.order())); a.migrate(self.c); self.assertEqual(self.c.execute('SELECT COUNT(*) FROM orders').fetchone()[0],1)
if __name__=='__main__': unittest.main()
