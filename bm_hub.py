"""Client for the BlackDiamondHub occupancy tools (hub MCP, JSON-RPC).

The hub tells its occupancy apps (e.g. Frame: TV photos and TV power) that
the lodge is away, preparing or home, and reports how far along each one is.
Auth is a hub MCP token with the ``occupancy:control`` scope.
"""

import json

import requests


class HubClient:
    def __init__(self, url, token, timeout=30):
        self.url = url.rstrip("/")
        self.h = {"Authorization": "Bearer %s" % token,
                  "Content-Type": "application/json",
                  "Accept": "application/json, text/event-stream"}
        self.timeout = timeout
        self._id = 0

    def set(self, state, request_id, arrival=None):
        """``(results, None)`` or ``(None, error)``; one result per app:
        ``{app, label, accepted, error}``."""
        args = {"state": state, "request_id": request_id}
        if arrival:
            args["arrival"] = arrival
        out, err = self._tool("occupancy_set", args)
        return (out.get("results", []), None) if out is not None else (
            None, err)

    def status(self):
        """``(participants, None)`` or ``(None, error)``; one per app:
        ``{app, label, reachable, state, phase, request_id, detail}``."""
        out, err = self._tool("occupancy_status", {})
        return (out.get("participants", []), None) if out is not None else (
            None, err)

    def _tool(self, name, args):
        self._id += 1
        body = {"jsonrpc": "2.0", "id": self._id, "method": "tools/call",
                "params": {"name": name, "arguments": args}}
        try:
            r = requests.post(self.url, headers=self.h, json=body,
                              timeout=self.timeout)
        except requests.RequestException as exc:
            return None, "hub unreachable: %s" % exc
        if r.status_code in (401, 403):
            return None, ("hub refused the token (HTTP %s): expired, revoked"
                          " or missing the occupancy scope" % r.status_code)
        if r.status_code != 200:
            return None, "hub HTTP %s: %s" % (r.status_code, r.text[:200])
        try:
            msg = r.json()
        except ValueError:
            return None, "hub sent a non-JSON reply"
        if msg.get("error"):
            return None, "hub: %s" % msg["error"].get("message", msg["error"])
        res = msg.get("result") or {}
        text = "".join(c.get("text", "") for c in res.get("content") or []
                       if c.get("type") == "text")
        if res.get("isError"):
            return None, "hub: %s" % (text[:200] or "tool error")
        if isinstance(res.get("structuredContent"), dict):
            return res["structuredContent"], None
        try:
            return json.loads(text), None
        except ValueError:
            return None, "hub sent an unreadable tool result"
