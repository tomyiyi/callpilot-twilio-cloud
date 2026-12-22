# CallPilot Cloud Edition — Twilio Voice AI Repair Dispatcher ($30,000)

Dual-mode AI voice dispatch workbench built on **CallPilot** concepts (macOS Bluetooth HFP + cloud **Twilio Media Streams** `8kHz μ-law`), developed for the [Twilio Voice AI Hackathon](https://twilio.devpost.com/) (#31893, deadline **2027-01-25**).

## What Works Today (11/11 Tests Passing)
- **`mvp/server.py`**: Bidirectional `8kHz μ-law` ↔ PCM audio bridge, `GET /`, `POST /incoming` TwiML endpoint (`3/3` tests passing).
- **`mvp/repair_flow.py`**: Deterministic SQLite repair dispatch state machine — confirmation repeat-back, sensitive-data refusal (`password` / `card` / `CVV` → `SENSITIVE_DATA_REFUSED`), `barge-in` playback clearing, disconnect cleanup (`NEEDS_HUMAN`), and idempotent ticket IDs (`5/5` tests passing).
- **`mvp/callpilot_bridge.py`**: Adapts CallPilot's JSONL `CallJournal` transcript/event layout, `should_end_call` hangup signal, and barge-in hooks onto `RepairFlow` (`3/3` tests passing).

## Run Local Verification (Zero External Network Required)
```bash
cd mvp
python3 -m unittest test_server.py test_repair_flow.py test_callpilot_bridge.py -v
```

## Remaining Steps for Live Phone Demo
1. Set `GEMINI_API_KEY` and Twilio phone number + webhook URL (public HTTPS tunnel).
2. Place a live test call to confirm `8kHz μ-law` audio, barge-in interruption, and ticket creation.
3. Record ≤3-minute real call demo and complete Devpost submission.
