"""Offline SQLite tests: python -m unittest discover -s tests -p order_flow_test.py"""
import sqlite3, tempfile, unittest
from pathlib import Path
from secretary import order_flow as f

class FlowTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.path=Path(self.temp.name)/'panel.db'; self.c=sqlite3.connect(self.path); self.c.row_factory=sqlite3.Row
        self.c.executescript("""CREATE TABLE orders(id INTEGER PRIMARY KEY AUTOINCREMENT,conn_id TEXT,chat_id TEXT,source_id INTEGER UNIQUE,customer TEXT,service TEXT,topic TEXT,quantity INTEGER,unit TEXT,unit_price INTEGER,total INTEGER,language TEXT,deadline TEXT,notes TEXT,evidence TEXT,status TEXT DEFAULT 'new',paid INTEGER DEFAULT 0,created INTEGER,notified INTEGER DEFAULT 0); CREATE TABLE rates(code TEXT PRIMARY KEY,name TEXT,unit TEXT,price INTEGER); INSERT INTO rates VALUES('referat','Referat','bet',1000),('kurs','Kurs ishi','bet',3500),('referat_special','Maxsus referat','bet',1200),('ppt','Prezentatsiya','slayd',1000),('ppt_complex','Murakkab prezentatsiya','slayd',1500);""")
        f.migrate(self.c); self.mid=0
    def tearDown(self): self.c.close(); self.temp.cleanup()
    def event(self,text,role='user',chat=1,payment=False):
        self.mid+=1; e={'id':self.mid,'conn_id':'business','chat_id':chat,'role':role,'content':text}; fields=f.details(text) if role=='user' else {}; fields['payment_claim']=payment
        with self.c: f.process(self.c,e,fields,'Test')
        return e
    def last(self,chat=1): return dict(self.c.execute('SELECT * FROM orders WHERE chat_id=? ORDER BY id DESC LIMIT 1',(str(chat),)).fetchone())
    def sent(self,chat=1): self.event(self.last(chat)['quote_text'],'assistant',chat)
    def start(self,text='15 бет реферат ислеу керек.'): self.event(text); self.sent()
    def test_exact_screenshot(self):
        self.start(); self.assertEqual(self.last()['total'],15000); self.event('Ауа ислей берин. Ертен саат 12 00 ге керек'); o=self.last(); self.assertEqual(o['status'],'new'); self.assertEqual(o['deadline'],'Ертен саат 12 00 ге керек'); self.assertEqual(o['paid'],0); self.assertEqual(o['notified'],0)
    def test_without_sent_quote(self): self.event('25 bet kurs ishi kerak'); self.event('Ha'); self.assertEqual(self.last()['status'],'negotiating')
    def test_split(self): self.event('Referat kerak'); self.assertEqual(self.last()['quantity'],0); self.event('15 bet'); self.assertEqual(self.last()['total'],15000); self.sent(); self.event('👍'); self.assertEqual(self.last()['status'],'new')
    def test_reprice(self): self.start(); self.event('20 bet'); self.assertEqual(self.last()['total'],20000); self.assertIsNone(self.last()['quote_id']); self.event('Ha'); self.assertEqual(self.last()['status'],'negotiating'); self.sent(); self.event('Ha'); self.assertEqual(self.last()['status'],'new')
    def test_reject(self): self.start(); self.event('Ауа, бирақ қымбат'); self.assertEqual(self.last()['status'],'negotiating'); self.assertIsNone(self.last()['quote_id'])
    def test_cancel(self): self.start(); self.event('Bekor qiling'); self.assertEqual(self.last()['status'],'cancelled')
    def test_payment_claim(self): self.start(); self.event('Кетти 260',payment=True); self.assertEqual(self.last()['status'],'negotiating'); self.assertEqual(self.last()['paid'],0)
    def test_replay(self): self.start(); e=self.event('Awa 👍'); with_count=self.c.execute('SELECT COUNT(*) FROM orders').fetchone()[0]; f.process(self.c,e,f.details(e['content']),'Test'); self.assertEqual(self.c.execute('SELECT COUNT(*) FROM orders').fetchone()[0],with_count)
    def test_other_chat(self): self.start(); self.event('Ha',chat=2); self.assertEqual(self.c.execute('SELECT COUNT(*) FROM orders').fetchone()[0],1); self.assertEqual(self.last()['status'],'negotiating')
    def test_quote_not_sent(self): self.event('15 bet referat'); self.event('Boshqa savol?','assistant'); self.event('Ha'); self.assertEqual(self.last()['status'],'negotiating')
    def test_intervening_question(self): self.start(); self.event('Qoraqalpoq tilida bo‘ladimi?','assistant'); self.event('Ha'); self.assertEqual(self.last()['status'],'negotiating')
    def test_rate_snapshot(self): self.start(); self.c.execute("UPDATE rates SET price=1200 WHERE code='referat'"); self.event('Ha'); self.assertEqual(self.last()['total'],15000)
    def test_special(self): self.event('15 bet matematika referat'); self.assertEqual(self.last()['total'],18000)
    def test_russian(self): self.event('Нужна курсовая 25 страниц'); self.sent(); self.event('Да, начинайте. Завтра к 12:00'); self.assertEqual(self.last()['status'],'new'); self.assertEqual(self.last()['total'],87500)
    def test_details_after_consent(self): self.start(); self.event('Ha'); self.event('Mavzu: Pedagogika'); self.assertEqual(self.last()['topic'],'Pedagogika'); self.assertEqual(self.c.execute('SELECT COUNT(*) FROM orders').fetchone()[0],1)
    def test_migration_preserves(self): self.c.execute("INSERT INTO orders(customer,service,topic,quantity,total,status,paid) VALUES('old','Referat','Old',10,10000,'done',1)"); f.migrate(self.c); self.assertEqual(self.c.execute("SELECT paid FROM orders WHERE customer='old'").fetchone()[0],1)
    def test_restart(self): self.start(); self.c.close(); self.c=sqlite3.connect(self.path); self.c.row_factory=sqlite3.Row; f.migrate(self.c); self.event('👌'); self.assertEqual(self.last()['status'],'new')
    def test_ambiguous(self): self.start(); self.event('Ha qancha'); self.assertEqual(self.last()['status'],'negotiating')
    def test_five_services(self):
        self.assertEqual(f.details('25 bet kurs ishi')['service'],'kurs'); self.assertEqual(f.details('20 slayd murakkab prezentatsiya')['service'],'ppt_complex'); self.assertEqual(f.details('10 savol krossvord')['quantity'],10); self.assertEqual(f.details('dars ishlanmasi')['quantity'],1); self.assertEqual(f.details('maqola 3 bet')['service'],'maqola')
if __name__=='__main__': unittest.main()
