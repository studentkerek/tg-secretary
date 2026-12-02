import sqlite3,tempfile,unittest,json
from pathlib import Path
from secretary import ai_studio as a, order_flow as f
import order_flow_test

class StudioTests(unittest.TestCase):
    def setUp(self):
        self.fixture=order_flow_test.FlowTest(); self.fixture.setUp(); self.c=self.fixture.c; a.migrate(self.c)
        self.fixture.start('15 bet referat\nMavzu: Pedagogika\nTil: qoraqalpoqcha'); self.oid=self.fixture.last()['id']
    def tearDown(self): self.fixture.tearDown()
    def order(self): return self.fixture.last()
    def incoming(self,text):
        before=self.order(); e=self.fixture.event(text); a.observe(self.c,e,before,self.oid); return self.order()
    def test_clear(self):
        o=self.incoming('Ha'); self.assertTrue(o['studio_consent']); self.assertFalse(a.eligible(o)); a.enqueue(self.c,o,'test'); self.assertEqual(self.order()['status'],'work')
        with self.assertRaises(ValueError): a.enqueue(self.c,self.order(),'test')
    def test_mixed(self):
        o=self.incoming('Ha, ertaga aytaman'); self.assertFalse(o['studio_hold']); self.assertTrue(a.guard.pending_order(self.c,o['id'])); self.assertFalse(o['studio_consent']); self.assertTrue(a.eligible(o))
    def test_ambiguous(self):
        o=self.incoming('Narxi qancha?'); self.assertFalse(o['studio_hold']); self.assertTrue(a.guard.pending_order(self.c,o['id'])); self.assertTrue(a.eligible(o))
    def test_old(self): self.assertTrue(a.eligible(self.order()))
    def test_paid_guard(self):
        o=self.incoming('👍'); self.assertFalse(a.eligible(o)); self.assertEqual(o['paid'],0)
        with self.assertRaises(ValueError): a.enqueue(self.c,o,'test',True)
    def test_invalidation(self):
        o=self.incoming('Ha'); a.enqueue(self.c,o,'test'); a.hold(self.c,self.order(),'Changed'); self.assertEqual(self.c.execute('SELECT state FROM studio_jobs').fetchone()[0],'cancelled'); self.assertTrue(a.eligible(self.order()))
    def test_fingerprint(self):
        o=self.incoming('Ha'); o['notes']='new'; self.assertTrue(a.eligible(o))
    def test_exact(self):
        for x in ['Ha','👍','Ауа','Да','ishlayvering','OK','Ha 👍']: self.assertTrue(a.exact_yes(x),x)
        for x in ['Ha lekin','Ha ertaga aytaman','Ha?','👍 narxi','[photo]','Ha to‘lamadim']: self.assertFalse(a.exact_yes(x),x)
    def test_attachment(self):
        o=self.incoming('[document]'); self.assertTrue(o['studio_attachment']); self.assertTrue(o['studio_hold'])
    def test_word(self):
        from docx import Document
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'x.docx'; a.render({'sections':[{'title':'Mavzu','paragraphs':['Matn']},{'title':'Juwmaq','paragraphs':['Matn']}]},'docx',p,2); self.assertEqual(Document(p).styles['Normal'].font.name,'Times New Roman')
            with self.assertRaises(ValueError): a.render({'sections':[{'title':'X','paragraphs':['Y']}]},'docx',p,2)
    def test_slides(self):
        from pptx import Presentation
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'x.pptx'; a.render({'slides':[{'title':'A','bullets':['B']}]},'pptx',p,1); self.assertEqual(len(Presentation(p).slides),1)
    def test_excel(self):
        from openpyxl import load_workbook
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'x.xlsx'; a.render({'sheets':[{'name':'Sheet','rows':[['Name','Value'],['A',12],['=1+1','x']]}]},'xlsx',p,None); w=load_workbook(p); self.assertEqual(w.active['B2'].value,12); self.assertNotEqual(w.active['A3'].data_type,'f'); w.close()
    def test_text(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'x.txt'; a.render({'text':'print(1)'},'txt',p,None); self.assertEqual(p.read_text(),'print(1)')
if __name__=='__main__': unittest.main()
