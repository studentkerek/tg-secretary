import unittest,tempfile,json,io
from pathlib import Path
from secretary import ai_studio as a,order_flow as f,revision_guard as g,studio_templates as t
import order_flow_test

class V82Tests(unittest.TestCase):
    def setUp(self):
        self.fx=order_flow_test.FlowTest(); self.fx.setUp(); self.c=self.fx.c; a.migrate(self.c)
    def tearDown(self): self.fx.tearDown()
    def start(self,text='15 bet referat\nMavzu: Pedagogika\nTil: qoraqalpoqcha'):
        self.fx.start(text); return self.fx.last()
    def answer(self,text):
        before=self.fx.last(); e=self.fx.event(text); a.observe(self.c,e,before,before['id']); return self.fx.last()
    def test_boldi_auto(self):
        self.start(); o=self.answer('Bo‘ldi, ishlay bering!'); self.assertFalse(a.eligible(o)); self.assertTrue(o['studio_consent']); a.enqueue(self.c,o,'mock'); self.assertEqual(self.fx.last()['status'],'work')
    def test_yes_variants(self):
        for text in ['boldi ishlay bering','Bol dı ishlay bering'.replace('Bol dı','Boldı'),'Болды ислей бериң','Бўлди ишлай беринг','Ha','👍']:
            self.assertTrue(a.exact_yes(text),text); self.assertTrue(f.affirmative(text),text)
        for text in ['Bo‘ldi ishlay bering, lekin keyin','Ha?','ishlay bering, boshqa mavzu','Ha ertaga aytaman']:
            self.assertFalse(a.exact_yes(text),text)
    def test_unknown_then_fresh_quote(self):
        self.start(); o=self.answer('Ha, keyin aytaman'); self.assertFalse(o['studio_hold']); self.assertTrue(g.pending_order(self.c,o['id'])); self.assertTrue(a.eligible(o)); self.fx.sent(); o=self.answer('Bo‘ldi ishlay bering'); self.assertFalse(g.pending_order(self.c,o['id'])); a.enqueue(self.c,o,'mock')
    def test_old_customer_fresh_order(self):
        old=self.start(); self.c.execute("UPDATE orders SET status='done' WHERE id=?",(old['id'],)); g.record(self.c,{'id':99,'conn_id':'business','chat_id':1,'content':'xato bor'},'Test','Tuzatish',old['id']); self.assertTrue(g.pending_order(self.c,old['id'])); self.start('20 slayd prezentatsiya\nMavzu: Biologiya\nTil: qoraqalpoqcha'); o=self.answer('Bo‘ldi ishlay bering'); self.assertNotEqual(old['id'],o['id']); a.enqueue(self.c,o,'mock'); self.assertEqual(self.fx.last()['status'],'work')
    def test_migration_and_old_holds(self):
        old=self.start(); a.hold(self.c,old,'Old'); self.c.execute("INSERT INTO studio_holds VALUES('business','1','old')"); a.upgrade_v82(self.c); self.assertEqual(self.c.execute('SELECT count(*) FROM studio_holds').fetchone()[0],0); self.assertTrue(self.fx.last()['studio_legacy']); self.assertTrue(a.eligible(self.fx.last())); self.start('15 bet referat\nMavzu: Fizika\nTil: ruscha'); o=self.answer('Ha'); a.enqueue(self.c,o,'mock'); self.assertNotEqual(o['id'],old['id']); a.upgrade_v82(self.c); self.assertEqual(self.fx.last()['status'],'work')
    def test_revision_status_question(self):
        for text in ['Kechagi referatni to‘g‘rilab bering','Кешеги жумысымды туўырлап бериң','Исправьте ошибки в курсовой']:
            self.assertTrue(g.is_revision(text)); self.assertFalse(a.exact_yes(text))
        for text in ['Referat tayyormi?','Курс жумысы таярма?','Qachon tayyor?']:
            self.assertTrue(g.is_status_question(text),text)
    def test_word_template_snapshot(self):
        from docx import Document
        from docx.shared import Pt
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); buf=io.BytesIO(); doc=Document(); doc.styles['Normal'].font.size=Pt(16); doc.add_paragraph('OLD SAMPLE'); doc.add_paragraph('{{MAVZU}}'); doc.save(buf)
            tid=t.save(self.c,root,buf.getvalue(),'docx','referat','sample.docx','Use three sections'); self.start(); o=self.answer('Ha'); a.enqueue(self.c,o,'mock'); job=json.loads(self.c.execute('SELECT snapshot FROM studio_jobs').fetchone()[0]); self.assertEqual(job['_template']['id'],tid)
            path=t.verified_path(root,job['_template']); out=root/'out.docx'; a.render({'sections':[{'title':'New','paragraphs':['Body']}]},'docx',out,1,path,job); output=Document(out); self.assertEqual(output.styles['Normal'].font.size.pt,16); self.assertIn('Pedagogika',[p.text for p in output.paragraphs]); self.assertNotIn('OLD SAMPLE',[p.text for p in output.paragraphs])
            t.save(self.c,root,buf.getvalue(),'docx','referat','sample2.docx'); self.assertNotEqual(t.select(self.c,o,'docx')['id'],tid); self.assertTrue(t.verified_path(root,job['_template']).is_file())
    def test_ppt_template(self):
        from pptx import Presentation
        from pptx.util import Inches
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); buf=io.BytesIO(); p=Presentation(); p.slide_width=Inches(10); p.slides.add_slide(p.slide_layouts[1]).shapes.title.text='old text'; p.save(buf); t.save(self.c,root,buf.getvalue(),'pptx','*','sample.pptx'); x=t.select(self.c,{'rate_code':'ppt'},'pptx'); out=root/'out.pptx'; a.render({'slides':[{'title':'New','bullets':['Body']}]},'pptx',out,1,t.verified_path(root,x),{}); p=Presentation(out); self.assertEqual(len(p.slides),1); self.assertEqual(p.slide_width,Inches(10)); self.assertEqual(p.slides[0].shapes.title.text,'New')
    def test_excel_template(self):
        from openpyxl import Workbook,load_workbook
        from openpyxl.styles import Font
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); buf=io.BytesIO(); w=Workbook(); w.active['A1']='old'; w.active['A1'].font=Font(bold=True); w.active.column_dimensions['A'].width=29; w.save(buf); t.save(self.c,root,buf.getvalue(),'xlsx','*','sample.xlsx'); x=t.select(self.c,{},'xlsx'); out=root/'out.xlsx'; a.render({'sheets':[{'name':'New','rows':[['Header'],[5]]}]},'xlsx',out,None,t.verified_path(root,x),{}); w=load_workbook(out); self.assertEqual(w.active['A1'].value,'Header'); self.assertTrue(w.active['A1'].font.bold); self.assertEqual(w.active.column_dimensions['A'].width,29); w.close()
    def test_template_validation(self):
        with self.assertRaises(ValueError): t.validate(b'invalid','docx')
        with self.assertRaises(ValueError): t.validate(b'invalid','exe')
if __name__=='__main__': unittest.main()
