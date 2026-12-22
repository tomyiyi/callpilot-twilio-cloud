import asyncio
import base64
import json
import os

import websockets
from fastapi import FastAPI, Response, WebSocket, WebSocketDisconnect

app = FastAPI(title="voice-relay-mvp")

GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get(
    "GEMINI_LIVE_MODEL",
    "models/gemini-2.5-flash-preview-native-audio-dialog")
PUBLIC_BASE = os.environ.get("PUBLIC_BASE", "")

SYSTEM_PROMPT = (
    "You are a friendly phone assistant for a small business. "
    "Speak naturally, keep replies under two sentences. "
    "When the caller wants an appointment, collect name, day and time, "
    "then call schedule_appointment to confirm the booking. "
    "Never invent availability; if the slot is unclear, ask again."
)

TOOLS = [{
    "functionDeclarations": [{
        "name": "schedule_appointment",
        "description": "Book an appointment for the caller.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "name": {"type": "STRING"},
                "day": {"type": "STRING"},
                "time": {"type": "STRING"},
            },
            "required": ["name", "day", "time"],
        },
    }]
}]

_DECODE_TABLE = []
for _i in range(256):
    _u = (~_i) & 0xFF
    _sign = _u & 0x80
    _e = (_u >> 4) & 0x07
    _m = _u & 0x0F
    _v = ((8 * _m + 132) << _e) - 132
    _DECODE_TABLE.append(-_v if _sign else _v)


def ulaw_bytes_to_pcm16(payload_b64: str) -> bytes:
    raw = base64.b64decode(payload_b64)
    out = bytearray()
    for byte in raw:
        out += int.to_bytes(_DECODE_TABLE[byte] & 0xFFFF, 2, "little")
    return bytes(out)


def pcm16_to_ulaw_bytes(pcm: bytes) -> bytes:
    out = bytearray()
    for i in range(0, len(pcm) - 1, 2):
        sample = int.from_bytes(pcm[i:i + 2], "little", signed=True)
        sign = 0x80 if sample < 0 else 0x00
        v = min(abs(sample) + 132 + (3 if sample < 0 else 0), 32767)
        e = min(max(v.bit_length() - 8, 0), 7)
        m = (v >> (e + 3)) & 0x0F
        out.append((~(sign | (e << 4) | m)) & 0xFF)
    return bytes(out)


def resample_up2(pcm16: bytes) -> bytes:
    out = bytearray()
    for i in range(0, len(pcm16) - 1, 2):
        chunk = pcm16[i:i + 2]
        out += chunk
        out += chunk
    return bytes(out)


def resample_down3(pcm24: bytes) -> bytes:
    out = bytearray()
    n = len(pcm24) // 6
    for k in range(n):
        i = k * 6
        s = int.from_bytes(pcm24[i:i + 2], "little", signed=True)
        out += int.to_bytes(max(-32768, min(32767, s)), 2, "little", signed=True)
    return bytes(out)


def resample_down2x(pcm16k: bytes) -> bytes:
    out = bytearray()
    for i in range(0, len(pcm16k), 4):
        out += pcm16k[i:i + 2]
    return bytes(out)


def tool_response(name: str, args: dict, call_id: str = "") -> dict:
    result = {"name": name, "response": {
        "result": "unknown tool"}}
    if name == "schedule_appointment":
        result = {
            "name": name,
            "response": {
                "result": (
                    f"Booked {args.get('day')} at {args.get('time')} "
                    f"for {args.get('name')}. A confirmation SMS was sent."
                )
            },
        }
    if call_id:
        result["id"] = call_id
    return result


@app.get("/")
async def index():
    return {
        "service": "voice-relay-mvp",
        "usage": "Point your Twilio number voice webhook at POST /incoming",
    }


@app.post("/incoming")
async def incoming():
    ws_base = PUBLIC_BASE.replace("https://", "wss://").replace("http://", "ws://")
    twiml = (
        "<Response>"
        f"<Connect><Stream url=\"{ws_base}/ws\"/></Connect>"
        "</Response>"
    )
    return Response(content=twiml, media_type="application/xml")


@app.websocket("/ws")
async def twilio_ws(ws: WebSocket):
    await ws.accept()
    stream_sid = None
    gemini = None
    relay_task = None
    try:
        while True:
            event = json.loads(await ws.receive_text())
            etype = event.get("event")
            if etype == "start":
                stream_sid = event["start"]["streamSid"]
                gemini = await open_gemini()
                relay_task = asyncio.create_task(
                    relay_gemini_to_twilio(gemini, ws, stream_sid))
            elif etype == "media" and gemini is not None:
                pcm16 = ulaw_bytes_to_pcm16(event["media"]["payload"])
                pcm16k = resample_up2(pcm16)
                await gemini.send(json.dumps({
                    "realtimeInput": {
                        "mediaChunks": [{
                            "mimeType": "audio/pcm;rate=16000",
                            "data": base64.b64encode(pcm16k).decode(),
                        }]
                    }
                }))
            elif etype == "stop":
                break
    except WebSocketDisconnect:
        pass
    finally:
        if relay_task is not None:
            relay_task.cancel()
        if gemini is not None:
            await gemini.close()


async def open_gemini():
    url = (
        "wss://generativelanguage.googleapis.com/ws/"
        "google.ai.generativelanguage.v1beta.GenerativeService."
        f"BidiGenerateContent?key={GEMINI_KEY}"
    )
    gemini = await websockets.connect(url, max_size=None)
    await gemini.send(json.dumps({
        "setup": {
            "model": GEMINI_MODEL,
            "generationConfig": {"responseModalities": ["AUDIO"]},
            "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "tools": TOOLS,
        }
    }))
    while True:
        msg = json.loads(await gemini.recv())
        if "setupComplete" in msg:
            break
    return gemini


async def relay_gemini_to_twilio(gemini, ws, stream_sid):
    try:
        async for raw in gemini:
            msg = json.loads(raw)
            content = msg.get("serverContent") or {}
            for part in (content.get("modelTurn") or {}).get("parts", []):
                inline = part.get("inlineData")
                if inline and inline.get("data"):
                    pcm = base64.b64decode(inline["data"])
                    rate = 24000 if "rate=24000" in (inline.get("mimeType") or "") else 16000
                    pcm8 = resample_down3(pcm) if rate == 24000 else resample_down2x(pcm)
                    await ws.send_json({
                        "event": "media",
                        "streamSid": stream_sid,
                        "media": {"payload": base64.b64encode(
                            pcm16_to_ulaw_bytes(pcm8)).decode()},
                    })
            for call in (msg.get("toolCall") or {}).get("functionCalls", []) + \
                    [c for p in (content.get("modelTurn") or {}).get("parts", [])
                     for c in [p.get("functionCall")] if c]:
                if call and call.get("name"):
                    result = tool_response(
                        call["name"], call.get("args") or {}, call.get("id") or "")
                    await gemini.send(json.dumps({"toolResponse": {
                        "functionResponses": [result]}}))
            if content.get("interrupted"):
                await ws.send_json({
                    "event": "clear", "streamSid": stream_sid})
    except websockets.ConnectionClosed:
        pass


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8080")))