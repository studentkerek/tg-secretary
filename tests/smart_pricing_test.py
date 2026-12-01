"""Offline V6 regression tests for owner-defined prices and surcharge safety."""
import order_flow_test
from secretary import order_flow as f
import json

class SmartPricingTest(order_flow_test.FlowTest):
    def test_extra_same_message(self):
        self.event('15 bet referat kerak, skrinshotlar bilan')
        o=self.last(); self.assertEqual(o['base_total'],15000); self.assertEqual(o['extra_total'],2000); self.assertEqual(o['total'],17000); self.assertIn('17 000',o['quote_text'])
    def test_followup_requote(self):
        self.start('15 bet referat kerak'); self.event('Keyin skrinshotlar ham qo‘shing')
        o=self.last(); self.assertEqual(o['total'],17000); self.assertIsNone(o['quote_id']); self.event('Ha'); self.assertEqual(self.last()['status'],'negotiating'); self.sent(); self.event('Ha'); self.assertEqual(self.last()['status'],'new')
    def test_cap_and_no_duplicate(self):
        self.start('15 bet referat kerak'); self.event('Skrinshotlar va MathType formulalar ham kerak')
        self.assertEqual(self.last()['total'],18000); self.sent(); self.event('Skrinshotlar ham kerak'); self.assertEqual(self.last()['total'],18000)
    def test_remove(self):
        self.event('15 bet referat, skrinshotlar kerak'); self.sent(); self.event('Skrinshotlar kerak emas'); self.assertEqual(self.last()['total'],15000); self.assertIsNone(self.last()['quote_id'])
    def test_disabled(self):
        self.c.execute("INSERT INTO meta VALUES('smart_pricing','off')"); self.event('15 bet referat, skrinshotlar kerak'); self.assertEqual(self.last()['total'],15000)
    def test_owner_caps(self):
        self.c.executemany('INSERT INTO meta VALUES(?,?)',[('extra_percent','10'),('extra_limit','800'),('extra_screenshots','3000')]); self.event('15 bet referat, skrinshotlar kerak'); self.assertEqual(self.last()['total'],15800)
    def test_normal_requirements(self):
        self.event('15 bet referat, Times New Roman 14, 7 ta adabiyot, ertaga kerak'); self.assertEqual(self.last()['total'],15000)
    def test_confirmed_changes_require_reapproval(self):
        self.start('15 bet referat kerak'); self.event('Ha'); self.event('Snoskalar ham kerak'); self.assertEqual(self.last()['status'],'negotiating'); self.assertEqual(self.last()['total'],16500); self.assertIsNone(self.last()['confirmed_id'])
    def test_paid_order_unchanged(self):
        self.start('15 bet referat kerak'); self.event('Ha'); self.c.execute('UPDATE orders SET paid=1'); self.event('Skrinshotlar ham kerak'); self.assertEqual(self.last()['total'],15000); self.assertEqual(self.last()['paid'],1)
    def test_custom_service(self):
        self.c.execute("INSERT INTO rates(code,name,unit,price,aliases) VALUES('custom_demo','Loyiha','dona',25000,'проект,joybar')")
        text='проект керек'; rates=[dict(r) for r in self.c.execute('SELECT * FROM rates')]; fields=f.custom_details(text,rates,f.details(text)); self.assertEqual(fields['service'],'custom_demo'); self.assertEqual(fields['quantity'],1)
        with self.c: f.process(self.c,{'id':1,'conn_id':'business','chat_id':1,'role':'user','content':text},fields,'Test')
        self.assertEqual(self.last()['total'],25000); self.assertIn('Loyiha',self.last()['quote_text'])
    def test_unknown_service(self):
        self.assertEqual(f.unknown_service('проект керек'), 'проект'); self.assertIsNone(f.unknown_service('projekt haqida gaplashdik'))
    def test_multilingual(self):
        self.event('15 бет реферат керек, скриншотлар менен'); self.assertEqual(self.last()['total'],17000); self.assertIn('Скриншотлар',self.last()['quote_text'])
    def test_multiple_quantity(self):
        text='15 bet referat 5 dona diagramma kerak'; rates=[dict(r) for r in self.c.execute('SELECT * FROM rates')]; fields=f.custom_details(text,rates,f.details(text)); self.assertEqual(fields['quantity'],15)
    def test_complex_design_not_double_charged(self):
        self.event('10 slayd murakkab prezentatsiya maxsus dizayn'); self.assertEqual(self.last()['total'],15000)
    def test_replayed_requirements(self):
        self.start('15 bet referat kerak'); e=self.event('Skrinshotlar ham kerak'); f.process(self.c,e,f.details(e['content']),'Test'); self.assertEqual(self.last()['total'],17000)
