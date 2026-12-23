# Twilio × CallPilot Cloud Edition — ≤3-Minute Demo Script

- **0:00–0:20 | Problem & architecture**: Show CallPilot Cloud Edition bridging Twilio Media Streams (`8kHz μ-law`) to deterministic `RepairFlow` state machine (never collects passwords or payment info).
- **0:20–1:15 | Live call flow**: Inbound call → describe device fault → readback confirmation → single unique ticket created.
- **1:15–1:55 | Edge cases**: Demonstrate barge-in interruption, noisy speech confirmation, and duplicate-call idempotency (10 calls → zero duplicate tickets).
- **1:55–2:30 | Disconnect cleanup & handoff**: Show clean hangup state release and fallback escalation path.
- **2:30–2:50 | Tests & repo**: Show `unittest` passing (`rc=0 OK`) and public GitHub repo `https://github.com/tomyiyi/callpilot-twilio-cloud`.
