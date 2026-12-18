"""Offline tests. No real credentials, network or Codex account required."""

import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import agent
import bridge
import voice_reader as reader


class Contract(unittest.TestCase):
    def test_default_and_opt_in(self):
        with (
            patch.dict(os.environ, {}, clear=True),
            tempfile.TemporaryDirectory() as root,
            patch.object(Path, "home", return_value=Path(root)),
        ):
            self.assertIs(bridge.worker_class(), bridge.Worker)
            os.environ["CODEX_VOICE_MODE"] = "invalid"
            with self.assertRaises(ValueError):
                bridge.worker_class()
            os.environ["CODEX_VOICE_MODE"] = "agent"
            with self.assertRaises(FileNotFoundError):
                bridge.worker_class()
            p = Path(root) / ".config/codex-voice/agent.toml"
            p.parent.mkdir(parents=True)
            p.write_text('[ha_mcp]\nurl="https://example.invalid/mcp"\n')
            p.chmod(0o644)
            with self.assertRaises(PermissionError):
                bridge.worker_class()
            p.chmod(0o600)
            self.assertIs(bridge.worker_class(), agent.Agent)
            for url in (
                "http://example.invalid",
                "https://user@example.invalid",
                "https://example.invalid/?key=1",
            ):
                with self.assertRaises(ValueError):
                    reader.endpoint({"url": url})

    def test_reject(self):
        with patch.object(reader, "ha") as ha, patch.object(reader, "prox") as prox:
            for name, args in [
                ("ha_call_service", {}),
                ("create_vm", {}),
                ("state", {"entity": "sensor.password"}),
                ("search", {"query": "token"}),
                ("count_entities", {"domain": "automation]}}"}),
                ("proxmox", {"view": "restart"}),
                ("automation", {"entity": "script.test"}),
                ("history", {"entity": "sensor.example", "hours": 999}),
                ("errors", {"path": "/etc/passwd"}),
                ("state", {"entity": "person.example"}),
                ("ha_read_file", {}),
                ("ha_eval_template", {"template": "x"}),
            ]:
                result = reader.handle(
                    dict(method="tools/call", params=dict(name=name, arguments=args))
                )
                self.assertTrue(result["isError"])
            ha.assert_not_called()
            prox.assert_not_called()

    def test_history(self):
        rows = [{"state": s} for s in ("4.5", "unavailable", "nan", "8")]
        with (
            patch.object(reader, "settings", return_value={}),
            patch.object(
                reader,
                "ha",
                return_value={"entities": [{"states": rows, "has_more": True}]},
            ),
        ):
            summary = reader.call("history", {"entity": "sensor.example"})
            self.assertEqual((summary["minimum"], summary["maximum"]), (4.5, 8.0))
            self.assertTrue(summary["truncated"])

    def test_counts(self):
        with patch.object(
            reader, "ha", return_value={"result": [12, 9, 2, 1, 0]}
        ) as ha:
            result = reader.call("count_entities", {"domain": "automation"})
            self.assertEqual(result["total"], 12)
            self.assertEqual(result["off"], 2)
            self.assertEqual(ha.call_args.args[0], "ha_eval_template")
            self.assertIn("states['automation']", ha.call_args.kwargs["template"])

    def test_projection(self):
        result = reader.project(
            {"action": [{"action": "notify.example", "data": {"message": "excluded"}}]}
        )
        self.assertNotIn("excluded", json.dumps(result))
        self.assertEqual(reader.value("https://example.invalid"), "ausgeblendet")


class Queue(unittest.IsolatedAsyncioTestCase):
    async def test_result(self):
        jobs = agent.Jobs()
        jobs.submit(lambda: asyncio.sleep(0, result="ok"))
        code = next(iter(jobs.items))
        self.assertIn("läuft", jobs.lookup(code))
        await jobs.items[code][1]
        self.assertEqual(jobs.lookup(" ".join(code)), "ok")
        self.assertNotEqual(jobs.lookup("0000"), "ok")


if __name__ == "__main__":
    unittest.main()
