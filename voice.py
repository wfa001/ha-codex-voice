"""Isolierter Sprachdialog mit Codex App Server, eine Sitzung je Prozess."""
import asyncio, json, os, sys, tempfile, tomllib
from pathlib import Path

RULES = """Du bist ein deutschsprachiger Gesprächspartner im Sprachtest.
Antworte mündlich in maximal zwei kurzen Sätzen unter 280 Zeichen ohne Markdown.
Nutze nur den Gesprächsverlauf. Keine Werkzeuge, keine Geräte bedienen.
Erfinde keine Messwerte. Mache bei Bedarf deutlich, dass du keine Geräte siehst."""

class Dialog:
    def __init__(self, rules=RULES):
        self.rules = rules
        self.counter = 0
        self.proc = None
        self.lock = asyncio.Lock()

    async def send(self, data):
        self.proc.stdin.write((json.dumps(data)+"\n").encode())
        await self.proc.stdin.drain()

    async def receive(self):
        line = await self.proc.stdout.readline()
        if not line:
            raise RuntimeError("App-Server beendet")
        item = json.loads(line)
        if "method" in item and "id" in item:
            await self.send({"id":item["id"],"error":{"code":-32601,"message":"Keine Freigaben im Sprachtest"}})
            raise RuntimeError("Werkzeuganfrage abgewiesen")
        return item

    async def rpc(self, method, params):
        self.counter += 1
        await self.send(dict(id=self.counter,method=method,params=params))
        while True:
            msg=await self.receive()
            if msg.get("id")==self.counter:
                if "error" in msg:
                    raise RuntimeError(str(msg["error"]["message"])[:180])
                return msg["result"]

    async def start(self):
        self.work=tempfile.TemporaryDirectory()
        cfg_path=Path.home()/".codex/config.toml"
        cfg=tomllib.loads(cfg_path.read_text()) if cfg_path.exists() else {}
        args=["codex","app-server","--stdio","-c","features.shell_tool=false",
              "-c",'web_search="disabled"',"-c","features.apps=false",
              "-c","features.unified_exec=false","-c","features.js_repl=false"]
        for key in cfg.get("mcp_servers",{}):
            args.extend(["-c",f"mcp_servers.{key}.enabled=false"])
        self.proc=await asyncio.create_subprocess_exec(*args,cwd=self.work.name,
            stdin=-1,stdout=-1,stderr=asyncio.subprocess.DEVNULL,limit=4194304,
            env={k:os.environ[k] for k in ("PATH","HOME","USER","LANG","TERM") if k in os.environ})
        await self.rpc("initialize",{"clientInfo":{"name":"codex_voice","version":"0.2.0"}})
        await self.send({"method":"initialized"})
        data=await self.rpc("thread/start",dict(cwd=self.work.name,ephemeral=True,
            sandbox="read-only",approvalPolicy="never",developerInstructions=self.rules))
        self.thread=data["thread"]["id"]

    async def ask(self,text):
        if not text.strip() or len(text)>2000:
            raise ValueError("Ungültige Eingabelänge")
        async with self.lock, asyncio.timeout(90):
            turn=(await self.rpc("turn/start",{"threadId":self.thread,
                "input":[{"type":"text","text":text}]}))["turn"]["id"]
            answer=""
            while True:
                msg=await self.receive()
                event=msg.get("method")
                p=msg.get("params",{})
                if event=="item/started" and p["item"]["type"] not in (
                    "userMessage","agentMessage","reasoning","plan","contextCompaction"):
                    raise RuntimeError("Unerwartete Aktion: "+p["item"]["type"])
                if event=="item/completed" and p.get("turnId")==turn:
                    item=p["item"]
                    if item["type"]=="agentMessage" and item.get("phase")!="commentary":
                        answer=item["text"].strip()
                if event=="turn/completed" and p["turn"]["id"]==turn:
                    if p["turn"]["status"]!="completed" or not answer:
                        raise RuntimeError(str(p["turn"].get("error"))[:180])
                    return answer if len(answer)<=400 else answer[:395].rsplit(" ",1)[0]+"."

    async def close(self):
        if self.proc and self.proc.returncode is None:
            self.proc.stdin.close()
            try: await asyncio.wait_for(self.proc.wait(),3)
            except TimeoutError:
                self.proc.kill()
                await self.proc.wait()
        if hasattr(self,"work"): self.work.cleanup()

async def main():
    d=Dialog()
    try:
        await asyncio.wait_for(d.start(),30)
        for line in sys.stdin:
            if line.strip():
                print(await d.ask(line.strip()),flush=True)
    finally: await d.close()

if __name__=="__main__":
    asyncio.run(main())
