"""Codex Voice worker. Only connects to a configured HA WebSocket."""

import asyncio, json, os, time
from urllib.parse import urlsplit
import aiohttp
from voice import Dialog

RULES = """Du bist der deutsche Sprachassistent Codex für Home Assistant. Die Nachricht
ist JSON mit Frage und Messwerten, jeweils Wert und Zeitpunkt der letzten Meldung.
Antworte kurz in höchstens zwei Sätzen, ohne Markdown. Sage Zahlen mit Einheiten.
Nutze nur den Gesprächsverlauf und die beigefügten Messwerte. Fehlende Werte sind
unbekannt. Erfinde keine Messwerte und behaupte keine Geräteaktion. Du kannst keine
Aktionen ausführen. Keine Werkzeuge. Bei unklaren Fragen frage kurz nach."""


class Worker:
    def __init__(self):
        self.dialog = self.session = None
        self.last = 0

    async def reset(self):
        if self.dialog:
            await self.dialog.close()
        self.dialog = self.session = None

    async def respond(self, event):
        try:
            async with asyncio.timeout(28):
                if (
                    event["session"] != self.session
                    or time.monotonic() - self.last > 120
                ):
                    await self.reset()
                    self.dialog = Dialog(RULES)
                    await self.dialog.start()
                    self.session = event["session"]
                text = event["text"]
                if not 0 < len(text.strip()) <= 800:
                    raise ValueError()
                answer = await self.dialog.ask(
                    json.dumps(
                        {"Frage": text, "Messwerte": event["values"]},
                        ensure_ascii=False,
                    )
                )
                self.last = time.monotonic()
                return answer
        except Exception as exc:
            print("Anfrage fehlgeschlagen", type(exc).__name__, flush=True)
            await self.reset()
            return "Codex konnte diese Frage gerade nicht beantworten."


def worker_class():
    mode = os.environ.get("CODEX_VOICE_MODE", "standard")
    if mode == "standard":
        return Worker
    if mode == "agent":
        from voice_reader import settings, endpoint
        from agent import Agent

        endpoint(settings()["ha_mcp"])
        return Agent
    raise ValueError("Invalid CODEX_VOICE_MODE")


async def serve(ws):
    worker_type = worker_class()
    worker = worker_type()
    await ws.send_json({"id": 1, "type": "codex_voice/subscribe"})
    ack = await ws.receive_json(timeout=10)
    if not ack.get("success"):
        raise RuntimeError("Anmeldung am Sprachdienst fehlgeschlagen")
    print("Codex Voice bereit", flush=True)
    seq = 1
    try:
        while True:
            try:
                msg = await ws.receive_json(timeout=125)
            except TimeoutError:
                await worker.reset()
                continue
            if msg.get("type") != "event" or msg.get("id") != 1:
                continue
            event = msg["event"]
            answer = await worker.respond(event)
            seq += 1
            await ws.send_json(
                dict(
                    id=seq,
                    type="codex_voice/reply",
                    request=event["request"],
                    answer=answer,
                )
            )
    finally:
        await worker.reset()


async def connect(endpoint, token):
    async with aiohttp.ClientSession() as session:
        async with session.ws_connect(endpoint, heartbeat=30) as ws:
            if (await ws.receive_json(timeout=10))["type"] != "auth_required":
                raise RuntimeError("HA-Protokollfehler")
            await ws.send_json(dict(type="auth", access_token=token))
            if (await ws.receive_json(timeout=10))["type"] != "auth_ok":
                raise RuntimeError("Authentifizierung fehlgeschlagen")
            await serve(ws)


def endpoint(env):
    url = urlsplit(env["HA_WS_URL"])
    if (
        url.scheme not in ("wss", "ws")
        or not url.hostname
        or url.username is not None
        or url.password is not None
        or url.query
        or url.fragment
        or url.path != "/api/websocket"
    ):
        raise ValueError("Invalid HA WebSocket address")
    if url.scheme != "wss" and env.get("ALLOW_INSECURE_WS") != "1":
        raise ValueError("Use wss:// or explicitly allow a trusted local connection")
    return url.geturl()


async def main():
    await connect(endpoint(os.environ), os.environ["HA_TOKEN"])


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        print("Verbindung fehlgeschlagen", type(exc).__name__, flush=True)
        raise SystemExit(1)
