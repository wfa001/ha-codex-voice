"""Lokaler Vertragstest mit HA-Core, WebSocket über Loopback und echtem Codex."""
import asyncio, json, tempfile
from types import SimpleNamespace
import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestServer
from homeassistant.core import HomeAssistant, Context
from homeassistant.components.conversation import ChatLog, ConversationInput
from homeassistant.exceptions import Unauthorized
from custom_components.codex_voice import DOMAIN, Relay, subscribe, reply
from custom_components.codex_voice.conversation import Agent, snapshot
from bridge import serve

async def main(folder):
    hass=HomeAssistant(folder)
    hass.data[DOMAIN]=Relay()
    hass.states.async_set("sensor.example_a","54")
    hass.states.async_set("sensor.example_b","unknown")
    hass.states.async_set("sensor.unrelated","7")
    opts={"sensors":["sensor.example_a","sensor.example_b"],"labels":{"sensor.example_a":"Testtank °C"}}
    assert snapshot(hass,{})=={}
    assert list(snapshot(hass,opts))==["Testtank °C"]
    from bridge import endpoint
    try: endpoint({"HA_WS_URL":"ws://example.invalid/api/websocket"})
    except ValueError: pass
    else: raise AssertionError("Insecure default")
    conn=SimpleNamespace(user=SimpleNamespace(is_admin=False),subscriptions={})
    try: subscribe(hass,conn,{"id":1})
    except Unauthorized: pass
    else: raise AssertionError("Kein Adminschutz")
    conn.user.is_admin=True
    agent=Agent(SimpleNamespace(entry_id="test",options=opts))
    agent.hass=hass
    agent.entity_id="conversation.codex_voice"
    chat=ChatLog(hass,"session-1")
    async def ask(text):
        msg=ConversationInput(text=text,context=Context(),conversation_id=chat.conversation_id,
                              device_id=None,satellite_id=None,language="de",agent_id=agent.entity_id)
        res=await agent._async_handle_message(msg,chat)
        assert res.conversation_id==chat.conversation_id
        return res.response.speech["plain"]["speech"]
    assert "nicht erreichbar" in await ask("Hallo")
    ready=asyncio.Event()
    async def handler(request):
        ws=web.WebSocketResponse()
        await ws.prepare(request)
        def send(**data):
            asyncio.create_task(ws.send_json(data))
        conn.send_result=lambda i:send(id=i,type="result",success=True)
        conn.send_event=lambda i,data:send(id=i,type="event",event=data)
        conn.send_error=lambda i,*args:send(id=i,type="result",success=False)
        try:
            async for frame in ws:
                data=frame.json()
                if data["type"]=="codex_voice/subscribe":
                    subscribe(hass,conn,data)
                    ready.set()
                else:reply(hass,conn,data)
        finally:
            conn.subscriptions[1]()
        return ws
    app=web.Application()
    app.router.add_get("/",handler)
    async with TestServer(app) as srv,aiohttp.ClientSession() as client:
        async with client.ws_connect(srv.make_url("/")) as ws:
            task=asyncio.create_task(serve(ws))
            try:
                await asyncio.wait_for(ready.wait(),5)
                for q in ["Wie warm ist der Testtank?","Und wie viel wären es drei Grad mehr?"]:
                    print(await ask(q),flush=True)
                assert len(chat.content)>=3
            finally:
                task.cancel()
                await asyncio.gather(task,return_exceptions=True)
    assert not hass.data[DOMAIN].pending

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        asyncio.run(main(tmp))
