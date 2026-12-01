import sqlite3, unittest
from secretary import customer_inbox as inbox
from secretary import order_flow as flow
class CustomerTests(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:'); self.c.row_factory=sqlite3.Row; inbox.migrate(self.c)
    def tearDown(self): self.c.close()
    def add(self,text,chat=123,relationship='unknown',role='user',payment=False):
        f=flow.details(text); f['unknown_service']=flow.unknown_service(text); f['payment_claim']=payment
        return inbox.record(self.c,{'chat_id':chat,'conn_id':'owner','content':text,'role':role,'relationship':relationship},f,'Test','testuser')
    def test_before_consent(self):
        self.assertTrue(self.add('15 bet referat kerak')); self.assertEqual(self.c.execute('SELECT status FROM customer_inbox').fetchone()[0],'new')
    def test_duplicate(self):
        self.add('Referat kerak'); self.add('15 bet referat kerak'); self.assertEqual(self.c.execute('SELECT count(*) FROM customer_inbox').fetchone()[0],1)
    def test_non_customer(self):
        self.assertFalse(self.add('Salom')); self.assertFalse(self.add('Referat haqida gaplashamiz')); self.assertFalse(self.add('15 bet referat kerak',relationship='work')); self.assertFalse(self.add('15 bet referat kerak',chat=-123)); self.assertFalse(self.add('15 bet referat kerak',role='assistant')); self.assertFalse(self.add('15 bet referat kerak',payment=True))
    def test_unknown_service(self): self.assertTrue(self.add('Diplom kerak'))
    def test_excluded(self):
        self.add('Referat kerak'); self.c.execute("UPDATE customer_inbox SET status='excluded'"); self.add('15 bet referat kerak'); self.assertEqual(self.c.execute('SELECT status FROM customer_inbox').fetchone()[0],'excluded')
if __name__=='__main__': unittest.main()
