import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import requests  # noqa: E402

import bm_hub  # noqa: E402


def reply(status=200, body=None, text=None):
    r = mock.Mock(status_code=status)
    r.text = text if text is not None else json.dumps(body)
    if body is None:
        r.json.side_effect = ValueError("no json")
    else:
        r.json.return_value = body
    return r


def tool_result(payload, is_error=False):
    text = payload if isinstance(payload, str) else json.dumps(payload)
    return {"jsonrpc": "2.0", "id": 1, "result": {
        "content": [{"type": "text", "text": text}], "isError": is_error}}


class TestHubClient(unittest.TestCase):
    def setUp(self):
        self.c = bm_hub.HubClient("http://hub:8097/mcp/", "bdhmcp_x")

    def test_set_sends_the_tool_call_and_returns_results(self):
        res = [{"app": "frame", "accepted": True, "error": ""}]
        with mock.patch.object(bm_hub.requests, "post", return_value=reply(
                body=tool_result({"results": res}))) as post:
            out, err = self.c.set("preparing", "r1", "2026-12-01T16:00:00-07:00")
        self.assertEqual((out, err), (res, None))
        url, kw = post.call_args[0][0], post.call_args[1]
        self.assertEqual(url, "http://hub:8097/mcp")
        self.assertEqual(kw["headers"]["Authorization"], "Bearer bdhmcp_x")
        self.assertEqual(kw["json"]["method"], "tools/call")
        self.assertEqual(kw["json"]["params"], {
            "name": "occupancy_set", "arguments": {
                "state": "preparing", "request_id": "r1",
                "arrival": "2026-12-01T16:00:00-07:00"}})

    def test_status_reads_participants(self):
        rows = [{"app": "frame", "phase": "done"}]
        with mock.patch.object(bm_hub.requests, "post", return_value=reply(
                body=tool_result({"participants": rows}))):
            self.assertEqual(self.c.status(), (rows, None))

    def test_errors_become_messages(self):
        cases = [
            (reply(401, text="no"), "expired, revoked"),
            (reply(500, text="oops"), "hub HTTP 500"),
            (reply(body={"jsonrpc": "2.0", "id": 1,
                         "error": {"code": -32601, "message": "nope"}}),
             "hub: nope"),
            (reply(body=tool_result("bad state", is_error=True)),
             "hub: bad state"),
            (reply(text="<html>"), "non-JSON"),
        ]
        for r, want in cases:
            with mock.patch.object(bm_hub.requests, "post", return_value=r):
                out, err = self.c.status()
            self.assertIsNone(out)
            self.assertIn(want, err)
        with mock.patch.object(bm_hub.requests, "post",
                               side_effect=requests.ConnectionError("down")):
            self.assertIn("hub unreachable", self.c.set("away", "r")[1])


if __name__ == "__main__":
    unittest.main()
