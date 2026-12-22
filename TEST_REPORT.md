
## 2026-12-22 repair_flow 本地单元测试

- 命令：`cd /Users/tom/Desktop/workspace/competitions/devpost-twilio-voice-30k/mvp && python3 -m unittest test_repair_flow.py -v`
- 结果：通过，5 tests，0 failures/errors。
- 覆盖：确认报修流程、敏感资料拒绝、播放打断、断线转人工、10 次呼叫及重复 call_sid 幂等。
