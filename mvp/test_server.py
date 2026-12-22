import base64
import struct
import unittest

import server


class AudioTests(unittest.TestCase):
    def test_ulaw_decode_encode_round_trip_shape(self):
        decoded = server.ulaw_bytes_to_pcm16(base64.b64encode(bytes([0xFF, 0x7F])))
        self.assertEqual(len(decoded), 4)
        self.assertEqual(len(server.pcm16_to_ulaw_bytes(decoded)), 2)

    def test_resampling(self):
        samples = struct.pack('<hh', 100, -200)
        self.assertEqual(server.resample_up2(samples), samples[:2] * 2 + samples[2:] * 2)
        self.assertEqual(server.resample_down3(samples * 3), samples)
        self.assertEqual(server.resample_down2x(samples + samples[:2]), samples[:2] * 2)


class EndpointTests(unittest.IsolatedAsyncioTestCase):
    async def test_root_and_incoming(self):
        try:
            from fastapi.testclient import TestClient
            from starlette.testclient import TestClient as StarletteTestClient
            import httpx
        except ImportError as exc:
            self.skipTest(f"endpoint checks skipped: optional test dependency missing: {exc}")
        with TestClient(server.app) as client:
            root = client.get('/')
            self.assertEqual(root.status_code, 200)
            self.assertEqual(root.json()['service'], 'voice-relay-mvp')
            incoming = client.post('/incoming')
            self.assertEqual(incoming.status_code, 200)
            self.assertIn('<Stream', incoming.text)


if __name__ == '__main__':
    unittest.main()
