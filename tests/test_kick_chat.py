"""Regression checks for Kick's Centrifugo connection and reconnect handling."""
import json
import unittest
from unittest.mock import Mock, patch

import highlight_clipper as hc


class KickChatTests(unittest.TestCase):
    def run_connection(self, frames):
        ws = Mock()
        ws.recv.side_effect = frames
        meter = Mock(error=None)
        with patch('websocket.create_connection', return_value=ws), \
                patch.object(hc, 'kick_centrifugo_connection', return_value=('wss://example.test', 'test-token')), \
                patch.object(hc.time, 'sleep', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                hc.kick_chat('sample', meter, chatroom=123)
        ws.close.assert_called_once()
        return ws, meter

    def test_connect_subscribe_heartbeat_and_chat(self):
        event = {'push': {'pub': {'data': {'event': 'App\\Events\\ChatMessageEvent'}}}}
        ws, meter = self.run_connection([
            '{"id":1,"connect":{}}',
            '{"id":2,"subscribe":{}}',
            '{}\n' + json.dumps(event),
            '',
        ])
        sent = [json.loads(call.args[0]) for call in ws.send.call_args_list]
        self.assertEqual(sent[0], {'id': 1, 'connect': {'token': 'test-token'}})
        self.assertEqual(sent[1], {'id': 2, 'subscribe': {'channel': 'chatrooms.123.v2'}})
        self.assertEqual(sent[2], {})
        meter.add.assert_called_once()
        self.assertIn('closed the chat connection', meter.error)

    def test_empty_login_reports_disconnect_instead_of_json_error(self):
        ws, meter = self.run_connection([''])
        self.assertEqual(meter.error, 'kick chat: Kick closed the chat connection during login')
        self.assertEqual(ws.send.call_count, 1)
        meter.add.assert_not_called()

    def test_rejected_login_closes_socket(self):
        _, meter = self.run_connection(['{"id":1,"error":{"code":101,"message":"unauthorized"}}'])
        self.assertIn('connect refused', meter.error)
        meter.add.assert_not_called()


if __name__ == '__main__':
    unittest.main()
