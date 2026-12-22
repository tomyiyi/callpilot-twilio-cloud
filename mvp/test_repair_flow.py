import unittest
from repair_flow import RepairFlow

class RepairFlowTests(unittest.TestCase):
    def setUp(self): self.flow=RepairFlow()
    def test_full_confirm_flow(self):
        self.flow.incoming('a'); self.assertEqual(self.flow.submit_issue('a','泵体异响')['repeat'],'泵体异响')
        self.assertEqual(self.flow.confirm('a',True),self.flow.get('a')['ticket']); self.assertEqual(self.flow.get('a')['state'],'ticket_created')
    def test_sensitive_refused(self):
        self.flow.incoming('a')
        for text in ('password is abc','银行卡 CVV','付款资料'):
            self.assertEqual(self.flow.submit_issue('a',text)['code'],'SENSITIVE_DATA_REFUSED')
    def test_barge_in(self):
        self.flow.queue_playback('a',['one','two']); self.flow.interrupt_playback('a'); self.assertEqual(self.flow.playback['a'],[])
    def test_disconnect(self):
        self.flow.incoming('a'); self.flow.close_session('a'); self.assertEqual(self.flow.get('a')['human'],'NEEDS_HUMAN')
    def test_ten_calls_and_retry_idempotency(self):
        tickets=[]
        for i in range(9):
            sid='call-'+str(i); self.flow.incoming(sid); self.flow.submit_issue(sid,'设备不启动'); tickets.append(self.flow.confirm(sid,True))
        self.flow.incoming('call-0'); tickets.append(self.flow.confirm('call-0',True))
        self.assertEqual(len(set(tickets)),9); self.assertEqual(tickets[-1],tickets[0])
        self.assertEqual(self.flow.db.execute('select count(*) from calls where ticket is not null').fetchone()[0],9)

if __name__=='__main__': unittest.main()
