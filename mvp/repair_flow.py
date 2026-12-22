import re
import sqlite3


class RepairFlow:
    def __init__(self, database=":memory:"):
        self.db = sqlite3.connect(database)
        self.db.execute("CREATE TABLE IF NOT EXISTS calls (sid TEXT PRIMARY KEY, state TEXT, issue TEXT, ticket TEXT, human TEXT)")
        self.db.commit()
        self.playback = {}

    def incoming(self, call_sid):
        self.db.execute("INSERT OR IGNORE INTO calls VALUES (?, 'asking_issue', '', NULL, NULL)", (call_sid,))
        self.db.commit()
        return self.get(call_sid)

    def get(self, call_sid):
        row = self.db.execute("SELECT sid,state,issue,ticket,human FROM calls WHERE sid=?", (call_sid,)).fetchone()
        return None if row is None else dict(zip(('call_sid','state','issue','ticket','human'), row))

    def submit_issue(self, call_sid, issue):
        if re.search(r"password|passcode|银行卡|信用卡|卡号|CVV|付款资料|支付信息|密码", issue, re.I):
            self.db.execute("UPDATE calls SET human='SENSITIVE_DATA_REFUSED' WHERE sid=?", (call_sid,))
            self.db.commit()
            return {'code':'SENSITIVE_DATA_REFUSED','message':'不会收集密码或付款资料，请转人工处理。'}
        self.db.execute("UPDATE calls SET issue=?,state='confirming' WHERE sid=? AND ticket IS NULL", (issue.strip(),call_sid))
        self.db.commit()
        return {'state':'confirming','repeat':issue.strip()}

    def confirm(self, call_sid, confirmed):
        row=self.get(call_sid)
        if row is None: raise KeyError(call_sid)
        if row['ticket']: return row['ticket']
        if not confirmed or row['state']!='confirming': return None
        ticket='REP-'+__import__('hashlib').sha256(call_sid.encode()).hexdigest()[:12].upper()
        self.db.execute("UPDATE calls SET ticket=?,state='ticket_created' WHERE sid=?", (ticket,call_sid)); self.db.commit()
        return ticket

    def close_session(self, call_sid):
        self.db.execute("UPDATE calls SET human=CASE WHEN state='ticket_created' THEN human ELSE 'NEEDS_HUMAN' END WHERE sid=?", (call_sid,)); self.db.commit()
        self.playback.pop(call_sid,None)

    def queue_playback(self, call_sid, items): self.playback[call_sid]=list(items)
    def interrupt_playback(self, call_sid): self.playback[call_sid]=[]
