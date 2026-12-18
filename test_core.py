"""Ephemeral HA instance bound to localhost. Simulated values, real Codex."""
import asyncio,shutil,tempfile,socket,sys,signal
from pathlib import Path
from homeassistant import bootstrap,runner
from homeassistant.components import conversation
from homeassistant.core import Context
from homeassistant.auth.const import GROUP_ID_ADMIN


async def run(folder,port):
    hass=await bootstrap.async_setup_hass(runner.RuntimeConfig(config_dir=str(folder),skip_pip=True))
    assert hass is not None
    await hass.async_start()
    try:
        flow=hass.config_entries.flow
        r=await flow.async_init("codex_voice",context={"source":"user"})
        assert r["type"]=="form",r["type"]
        created=await flow.async_configure(r["flow_id"],{})
        await hass.async_block_till_done()
        print("Entry",created["result"].state,flush=True)
        assert created["result"].state.value=="loaded"
        agent=next(e for e in hass.states.async_entity_ids("conversation") if "codex" in e)
        hass.states.async_set("sensor.example_a","54")
        opts=hass.config_entries.options
        new=await opts.async_init(created["result"].entry_id)
        assert new["type"]=="form"
        updated=await opts.async_configure(new["flow_id"],{
            "sensors":["sensor.example_a"],"labels":{"sensor.example_a":"Testtank °C"}})
        assert updated["type"]=="create_entry",updated["type"]
        user=await hass.auth.async_create_user("Local",group_ids=[GROUP_ID_ADMIN])
        token=await hass.auth.async_create_refresh_token(user,client_id=f"http://127.0.0.1:{port}/")
        code = ("import sys,asyncio,bridge,signal; signal.signal(signal.SIGINT,lambda *_:sys.exit(0)); asyncio.run(bridge.connect("
                f"'ws://127.0.0.1:{port}/api/websocket',sys.stdin.readline().strip()))")
        proc=await asyncio.create_subprocess_exec(sys.executable,"-B","-c",code,stdin=-1)
        proc.stdin.write((hass.auth.async_create_access_token(token)+"\n").encode())
        await proc.stdin.drain()
        proc.stdin.close()
        try:
            for _ in range(50):
                if hass.data["codex_voice"].client:break
                assert proc.returncode is None
                await asyncio.sleep(.1)
            session=None
            for question,expected in [("Wie warm ist der Testtank? Antworte mit Ziffern.","54"),
                                      ("Und drei Grad mehr? Antworte mit Ziffern.","57")]:
                res=await conversation.async_converse(hass,text=question,context=Context(user_id=user.id),
                    conversation_id=session,agent_id=agent,language="de")
                answer=res.response.speech["plain"]["speech"]
                print(answer,flush=True)
                assert expected in answer
                if session:assert res.conversation_id==session
                session=res.conversation_id
        finally:
            if proc.returncode is None:
                proc.send_signal(signal.SIGINT)
                await asyncio.wait_for(proc.wait(),10)
        await asyncio.sleep(.2)
        assert not hass.data["codex_voice"].client
        res=await conversation.async_converse(hass,text="Hallo",context=Context(user_id=user.id),
            conversation_id=session,agent_id=agent,language="de")
        assert "nicht erreichbar" in res.response.speech["plain"]["speech"]
        assert await hass.config_entries.async_unload(created["result"].entry_id)
        print("PASS: Dialog, Verbindungsausfall, Entladen",flush=True)
    finally:
        await hass.async_stop()

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            port=sock.getsockname()[1]
        shutil.copytree("custom_components",folder/"custom_components")
        (folder/"configuration.yaml").write_text(f"""homeassistant:
  name: Sprachtest
  latitude: 0
  longitude: 0
  elevation: 0
  time_zone: Europe/Berlin
  unit_system: metric
  country: DE
http:
  server_host: 127.0.0.1
  server_port: {port}
websocket_api:
conversation:
""")
        asyncio.run(run(folder,port))
