import unittest
from secretary import order_flow as f, ai_studio as a, revision_guard as g
import order_flow_test

class V83Tests(unittest.TestCase):
    def setUp(self):
        self.fx=order_flow_test.FlowTest(); self.fx.setUp(); self.c=self.fx.c; a.migrate(self.c)
    def tearDown(self): self.fx.tearDown()
    def message(self,text):
        row=self.c.execute('SELECT * FROM orders ORDER BY id DESC LIMIT 1').fetchone()
        before=dict(row) if row else None
        e=self.fx.event(text)
        row=self.c.execute('SELECT * FROM orders ORDER BY id DESC LIMIT 1').fetchone()
        if row: a.observe(self.c,e,before,row['id'])
        return self.fx.last()
    def test_screenshot_path(self):
        self.message('5 бет реферат керек'); o=self.message('Тема осимликлер хаккында'); self.assertEqual(o['topic'],'осимликлер хаккында'); self.assertFalse(o['language']); self.assertEqual(o['quantity'],5)
        o=self.message('Тема : Осимликлер хаккында. Каракалпак тилинде'); self.assertEqual(o['topic'],'Осимликлер хаккында'); self.assertEqual(o['language'],'Каракалпак тилинде'); self.assertEqual(o['total'],5000)
        o=self.message('Тема : Адам организими. Каракалпак тилинде'); self.assertEqual(o['topic'],'Адам организими'); self.assertIn('Адам организими',o['quote_text']); self.fx.sent(); o=self.message('Ислей берин'); self.assertEqual(o['status'],'new'); self.assertTrue(o['studio_consent']); a.enqueue(self.c,o,'mock'); self.assertEqual(self.fx.last()['status'],'work'); self.assertEqual(self.c.execute('SELECT count(*) FROM studio_jobs').fetchone()[0],1)
    def test_free_form_split(self):
        self.message('15 bet referat'); o=self.message('Fotosintez'); self.assertEqual(o['topic'],'Fotosintez'); o=self.message('qaraqalpaq tilinde'); self.assertEqual(o['topic'],'Fotosintez'); self.assertTrue(o['language']); self.fx.sent(); o=self.message('Awa, isley beriń!'); a.enqueue(self.c,o,'mock')
    def test_free_form_both(self):
        self.message('5 бет реферат керек'); o=self.message('Осимликлер хаккында. Каракалпак тилинде'); self.assertEqual(o['topic'],'Осимликлер хаккында'); self.assertTrue(o['language'])
    def test_consent_variants(self):
        for s in ['Ислей берин','Аўа, ислей бериң','Ауа ислей берин','Ислейберин','Awa isley beriń','Bo‘ldi ishlay bering','Да, начинайте','👍','Болды']:
            self.assertTrue(a.exact_yes(s),s); self.assertTrue(f.affirmative(s),s)
        for s in ['Аўа бирақ кейин','Ислей берин?','Ha lekin','Ha 10 ming','Ha keyin aytaman','Исправьте старый реферат','Ha boshqa mavzu']:
            self.assertFalse(a.exact_yes(s),s)
    def test_language_only_not_topic(self):
        self.message('5 бет реферат керек'); o=self.message('Каракалпак тилинде'); self.assertEqual(o['topic'],'Mavzu aniqlashtirilmoqda'); self.assertTrue(o['language']); o=self.message('Адам организими'); self.assertEqual(o['topic'],'Адам организими')
    def test_new_topic_invalidates_sent_quote(self):
        self.message('5 бет реферат керек'); self.message('Тема Адам организими. Каракалпак тилинде'); self.fx.sent(); o=self.message('Тема Осимликлер хаккында'); self.assertIsNone(o['quote_id']); self.assertIn('Осимликлер хаккында',o['quote_text']); self.assertFalse(g.pending_order(self.c,o['id'])); self.fx.sent(); o=self.message('Аўа, ислей берин'); a.enqueue(self.c,o,'mock')
    def test_no_replay(self):
        self.message('5 бет реферат керек'); self.message('Тема Адам организими. Каракалпак тилинде'); self.fx.sent(); o=self.message('Ислей берин'); a.enqueue(self.c,o,'mock'); self.c.execute("UPDATE orders SET status='done' WHERE id=?",(o['id'],)); self.assertTrue(a.eligible(self.fx.last())); self.assertTrue(g.is_revision('Кешеги рефератты туўырла')); self.assertEqual(self.c.execute('SELECT count(*) FROM studio_jobs').fetchone()[0],1)
    def test_no_quote_no_spend(self):
        self.message('5 бет реферат керек'); self.message('Тема Адам организими. Каракалпак тилинде'); o=self.message('Ислей берин'); self.assertFalse(o['studio_consent']); self.assertTrue(a.eligible(o))
    def test_short_language(self):
        self.message('5 бет реферат керек'); self.message('Адам организими'); o=self.message('Каракалпак'); self.assertEqual(o['language'],'Каракалпак'); self.assertEqual(o['topic'],'Адам организими'); self.fx.sent(); o=self.message('Ауа ислей берин'); a.enqueue(self.c,o,'mock')
    def test_language_first_then_topic(self):
        self.message('5 бет реферат керек'); o=self.message('Каракалпак тилинде. Адам организими'); self.assertEqual(o['topic'],'Адам организими'); self.assertTrue(o['language'])
    def test_unrelated_words_not_topic(self):
        self.message('5 бет реферат керек'); o=self.message('рахмат'); self.assertEqual(o['topic'],'Mavzu aniqlashtirilmoqda')
if __name__=='__main__': unittest.main()
