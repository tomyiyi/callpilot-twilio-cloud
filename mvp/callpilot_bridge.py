"""CallPilot Cloud Edition adapter for Twilio Voice AI Hackathon ($30K).

Bridges CallPilot's workbench semantics (JSONL CallJournal transcript/events,
should_end_call flag, barge-in playback clearing) with `repair_flow.RepairFlow`
without modifying existing `server.py` or requiring Bluetooth/HFP hardware.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

from repair_flow import RepairFlow


@dataclass
class CallPilotJournalAdapter:
    """Lightweight JSONL journal aligned with CallPilot's CallJournal layout."""

    out_dir: Path
    call_sid: str
    from_number: str = "twilio-stream"
    provider: str = "twilio_media_streams"
    model: str = "models/gemini-4-live"
    events: list[dict] = field(default_factory=list)
    transcript: list[dict] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.out_dir = Path(self.out_dir)
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.journal_path = self.out_dir / f"{self.call_sid}.jsonl"

    def _append(self, record: dict) -> None:
        record["ts"] = time.time()
        self.events.append(record)
        with self.journal_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    def log_event(self, kind: str, **meta) -> None:
        self._append({"type": "event", "kind": kind, **meta})

    def append_transcript(self, speaker: str, text: str) -> None:
        item = {"type": "transcript", "speaker": speaker, "text": text}
        self.transcript.append(item)
        self._append(item)


class CallPilotTwilioBridge:
    """Unifies CallPilot workbench semantics with Twilio repair dispatch."""

    def __init__(self, journal_dir: Path | str = "/tmp/callpilot_twilio_journals", database: str = ":memory:") -> None:
        self.journal_dir = Path(journal_dir)
        self.flow = RepairFlow(database=database)
        self._journals: dict[str, CallPilotJournalAdapter] = {}

    def _journal(self, call_sid: str, from_number: str = "twilio-stream") -> CallPilotJournalAdapter:
        if call_sid not in self._journals:
            j = CallPilotJournalAdapter(
                out_dir=self.journal_dir,
                call_sid=call_sid,
                from_number=from_number,
            )
            j.log_event("session_started", channel="twilio_media_streams")
            self._journals[call_sid] = j
        return self._journals[call_sid]

    def on_incoming(self, call_sid: str, from_number: str = "twilio-stream") -> dict:
        j = self._journal(call_sid, from_number)
        row = self.flow.incoming(call_sid)
        j.log_event("incoming", state=row["state"])
        return {**row, "mode": "twilio_media_streams", "journal_file": str(j.journal_path)}

    def on_issue(self, call_sid: str, text: str) -> dict:
        j = self._journal(call_sid)
        j.append_transcript("caller", text)
        res = self.flow.submit_issue(call_sid, text)
        if res.get("code") == "SENSITIVE_DATA_REFUSED":
            j.append_transcript("assistant", res["message"])
            j.log_event("sensitive_refused", code=res["code"])
            return {**res, "should_end_call": True, "journal_file": str(j.journal_path)}
        reply = f"Confirming your issue: {res['repeat']}. Should I create a repair ticket?"
        j.append_transcript("assistant", reply)
        j.log_event("state_transition", state=res["state"])
        return {**res, "reply": reply, "should_end_call": False, "journal_file": str(j.journal_path)}

    def on_confirm(self, call_sid: str, confirmed: bool) -> dict:
        j = self._journal(call_sid)
        j.append_transcript("caller", "yes" if confirmed else "no")
        ticket = self.flow.confirm(call_sid, confirmed)
        row = self.flow.get(call_sid)
        if ticket:
            reply = f"Repair ticket created: {ticket}."
            j.append_transcript("assistant", reply)
            j.log_event("ticket_created", ticket=ticket)
            return {**row, "ticket": ticket, "reply": reply, "should_end_call": True, "journal_file": str(j.journal_path)}
        j.log_event("confirm_declined", state=row["state"] if row else None)
        return {**(row or {}), "ticket": None, "should_end_call": False, "journal_file": str(j.journal_path)}

    def queue_playback(self, call_sid: str, items: list[str]) -> None:
        self.flow.queue_playback(call_sid, items)

    def handle_barge_in(self, call_sid: str) -> None:
        j = self._journal(call_sid)
        self.flow.interrupt_playback(call_sid)
        j.log_event("barge_in", cleared=True)

    def close(self, call_sid: str) -> dict | None:
        j = self._journal(call_sid)
        self.flow.close_session(call_sid)
        row = self.flow.get(call_sid)
        j.log_event("session_closed", final_state=row["state"] if row else None, human=row["human"] if row else None)
        return row
