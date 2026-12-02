import sqlite3, unittest
from secretary import customer_menu as m, ai_studio as a
import order_flow_test

class MenuTests(unittest.TestCase):
    def setUp(self):
        self.fx=order_flow_test.FlowTest(); self.fx.setUp(); self.c=self.fx.c; a.migrate(self.c); m.configure(self.c)
    def tearDown(self): self.fx.tearDown()
    def start(self): return m.open_menu(self.c,'cid',123)
    def quote(self, notes=''):
        s=self.start()
        for action,typed in [('s0',False),('q15',False),('Fotosintez',True),('l0',False),('d0',False),(notes or 'none',bool(notes))]:
            step,d=m.advance(s,action,m.menu_rates(self.c),typed)
            s=m.create_quote(self.c,s,d,'Mijoz') if step=='complete' else m.save(self.c,'cid',123,step,d)
        return s
    def delivered(self,s):
        s['data']['quote_delivered']=True; return s
    def test_steps(self):
        s=self.quote(); self.assertEqual(s['step'],'confirm'); text,buttons=m.view(s,m.menu_rates(self.c)); self.assertIn('15 000 sum',text); self.assertIn('Múddeti: Búgin',text); self.assertIn(m.NOTICE,text); self.assertIn(('✅ Awa, isley beriń','yes'),buttons[0]); self.assertEqual(self.c.execute('SELECT count(*) FROM studio_jobs').fetchone()[0],0)
    def test_approve_only_delivered(self):
        s=self.quote()
        with self.assertRaises(ValueError): m.accept(self.c,s,'mock',True,True,False)
        oid,queued=m.accept(self.c,self.delivered(s),'mock',True,True,False); self.assertTrue(queued); self.assertEqual(self.c.execute('SELECT state FROM studio_jobs').fetchone()[0],'queued')
        with self.assertRaises(ValueError): m.accept(self.c,s,'mock',True,True,False)
        self.assertEqual(self.c.execute('SELECT count(*) FROM studio_jobs').fetchone()[0],1)
    def test_edited_order_no_consent(self):
        s=self.quote(); self.c.execute('UPDATE orders SET total=99 WHERE id=?',(s['data']['order_id'],))
        with self.assertRaises(ValueError): m.accept(self.c,self.delivered(s),'mock',True,True,False)
    def test_cancel(self):
        s=self.quote(); m.cancel_quote(self.c,s); self.assertEqual(self.c.execute('SELECT status FROM orders').fetchone()[0],'cancelled')
        with self.assertRaises(ValueError): m.accept(self.c,self.delivered(s),'mock',True,True,False)
    def test_custom_button(self):
        self.c.execute("INSERT INTO rates(code,name,unit,price,menu_label) VALUES('custom_a','Loyiha','dona',4000,'Joybar')")
        s=self.start(); text,buttons=m.view(s,m.menu_rates(self.c)); self.assertTrue(any(('Joybar','s5') in r for r in buttons)); self.c.execute("UPDATE rates SET menu_visible=0 WHERE code='custom_a'")
        self.assertFalse(any(any(x[0]=='Joybar' for x in row) for row in m.view(s,m.menu_rates(self.c))[1]))
    def test_paid_guard(self):
        s=self.quote(); oid,queued=m.accept(self.c,self.delivered(s),'mock',True,True,True); self.assertFalse(queued); self.assertEqual(self.c.execute('SELECT paid FROM orders WHERE id=?',(oid,)).fetchone()[0],0)
    def test_extras(self):
        s=self.quote('MathType, skrinshotlar'); self.assertIn('18 000 sum',s['data']['quote']); self.assertIn('MathType',s['data']['quote'])
    def test_token_changes(self):
        s=self.start(); nxt,d=m.advance(s,'s0',m.menu_rates(self.c)); t=m.save(self.c,'cid',123,nxt,d); self.assertNotEqual(s['token'],t['token'])
    def test_bad_quantity(self):
        s=self.start(); nxt,d=m.advance(s,'s0',m.menu_rates(self.c)); t=m.save(self.c,'cid',123,nxt,d)
        with self.assertRaises(ValueError): m.advance(t,'0',m.menu_rates(self.c),True)
    def test_auto_disabled(self):
        s=self.quote(); oid,queued=m.accept(self.c,self.delivered(s),'mock',False,True,False); self.assertFalse(queued); self.assertEqual(self.c.execute('SELECT status FROM orders WHERE id=?',(oid,)).fetchone()[0],'new')
if __name__=='__main__': unittest.main()
