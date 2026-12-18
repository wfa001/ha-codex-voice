"""Read-only stdio MCP server for the optional Codex Voice agent."""

import datetime as dt
import http.client
import json
import math
import os
import re
import ssl
import sys
import tomllib
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo


def settings():
    path = Path.home() / ".config/codex-voice/agent.toml"
    info = path.stat()
    if (
        path.is_symlink()
        or not path.is_file()
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
    ):
        raise PermissionError(
            "agent.toml must belong to the service user and have mode 0600"
        )
    return tomllib.loads(path.read_text(encoding="utf-8"))


def now():
    return dt.datetime.now(ZoneInfo(settings().get("timezone", "UTC")))


def endpoint(config):
    url = urlsplit(config["url"])
    if (
        url.scheme != "https"
        or not url.hostname
        or url.username is not None
        or url.password is not None
        or url.fragment
        or url.query
    ):
        raise ValueError("Expected HTTPS without URL credentials or query")
    return url


def connection(config):
    u = endpoint(config)
    return http.client.HTTPSConnection(
        u.hostname,
        u.port or 443,
        timeout=7,
        context=ssl.create_default_context(cafile=config.get("ca_file")),
    )


def ha(name, **args):
    config = settings()["ha_mcp"]
    c = connection(config)
    try:
        msg = dict(
            jsonrpc="2.0",
            id=1,
            method="tools/call",
            params=dict(name=name, arguments=args),
        )
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": "2025-03-26",
        }
        if config.get("bearer"):
            headers["Authorization"] = "Bearer " + config["bearer"]
        c.request("POST", endpoint(config).path or "/", json.dumps(msg), headers)
        r = c.getresponse()
        if r.status != 200:
            raise ValueError()
        if "event-stream" in r.getheader("content-type", ""):
            data = next(l[5:] for l in r if l.startswith(b"data:"))
        else:
            data = r.read(3000000)
        obj = json.loads(data)["result"]
        if obj.get("isError"):
            raise ValueError()
        result = obj.get("structuredContent") or json.loads(obj["content"][0]["text"])
        if result.get("success") is False:
            raise ValueError()
        return result.get("data", result)
    finally:
        c.close()


TOOLS = {}


def tool(n, description, req="", **types):
    props = {}
    for k, t in types.items():
        props[k] = dict(type="string", enum=t) if isinstance(t, list) else dict(type=t)
    TOOLS[n] = dict(
        name=n,
        description=description,
        inputSchema=dict(
            type="object",
            properties=props,
            required=req.split(),
            additionalProperties=False,
        ),
        annotations=dict(readOnlyHint=True, destructiveHint=False),
    )


S = "string"
I = "integer"
tool(
    "count_entities",
    "Live totals by state for any Home Assistant domain. Use automation for automation counts, omit for all.",
    domain=S,
)
tool(
    "search",
    "Find live Home Assistant entity IDs by keyword, room or domain. Optional state on/off/unavailable.",
    query=S,
    domain=S,
    state=S,
    offset=I,
)
tool(
    "state",
    "Read live HA value, unit, last change and selected attributes.",
    "entity",
    entity=S,
)
tool(
    "history",
    "Recent HA history and numeric min/max; hours 1-168 before now. Check truncation.",
    "entity",
    entity=S,
    hours=I,
)
tool(
    "automation",
    "Inspect triggers, conditions, actions and last five execution traces for any HA automation. Private fields omitted.",
    "entity",
    entity=S,
)
tool(
    "errors",
    "Recent HA system error log categories and times, optional search keyword. No raw messages.",
    query=S,
)

tool(
    "proxmox",
    "Read selected host, guest or storage statistics for configured Proxmox nodes. RAM is host-side.",
    "view",
    view=["host", "guests", "storage"],
)
tool(
    "notes", "Read optional user-approved background notes. Verify live when possible."
)
tool("clock", "Current local date and time.")
PRIVATE = re.compile(
    r"credential|passwd|secret|access_?key|private|passwort|password|token|api_?key|webhook|pin_code|longitude|latitude|gps|geocod|ssid|location|adresse|email|telephone|phone_number|access_code|auth_code|barcode|otp|^person[.]|^device_tracker[.]|^camera[.]|^input_text[.]|^text[.]|^conversation[.]|^calendar[.]|^todo[.]|^notify[.]|^alarm_control_panel[.]",
    re.I,
)


def safe(s):
    return not PRIVATE.search(s) and not re.search(
        r"@|://|(?:\d{1,3}\.){3}\d+|[A-Za-z0-9]{28,}", s
    )


def value(s):
    if s is None or isinstance(s, (float, int, bool)):
        return s
    if (
        isinstance(s, str)
        and safe(s)
        and (len(s) <= 60 or re.fullmatch(r"[a-z]+[.][a-z0-9_]{1,240}", s))
        and re.fullmatch(r"[\w .,+°%:/³²µ()%-]+", s)
    ):
        return s
    return "ausgeblendet"


def pick(d, keys):
    return {k: value(d[k]) for k in keys.split() if k in d}


def project(x, depth=0):
    if depth > 9:
        return "…"
    if isinstance(x, list):
        return [project(i, depth + 1) for i in x[:12]]
    if not isinstance(x, dict):
        return value(x)
    allowed = "trigger triggers platform condition conditions action actions entity_id service target choose default sequence if then else delay for after before from to above below at mode enabled weekday seconds minutes hours time_pattern domain"
    return {k: project(v, depth + 1) for k, v in x.items() if k in allowed.split()}


def prox(view):
    results = {}
    for cfg in settings().get("proxmox", []):
        node = cfg["node"]
        if not re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_.-]*", node):
            raise ValueError()
        c = connection(cfg)
        try:
            path = {
                "host": "/nodes/" + node + "/status",
                "guests": "/cluster/resources?type=vm",
                "storage": "/cluster/resources?type=storage",
            }[view]
            c.request(
                "GET",
                "/api2/json" + path,
                headers={"Authorization": "PVEAPIToken=" + cfg["api_token"]},
            )
            response = c.getresponse()
            if response.status != 200:
                raise ValueError()
            d = json.loads(response.read(2000000))["data"]
            if view == "host":
                results[node] = {
                    k: d[k]
                    for k in ("cpu", "memory", "swap", "uptime", "rootfs")
                    if k in d
                }
            else:
                results[node] = [
                    pick(
                        x,
                        "name vmid type status mem maxmem cpu disk maxdisk storage uptime",
                    )
                    for x in d
                    if x.get("node") == node
                ][:40]
        finally:
            c.close()
    return results or "Proxmox ist nicht eingerichtet."


def call(n, a):
    spec = TOOLS[n]["inputSchema"]
    if (
        not isinstance(a, dict)
        or set(a) - spec["properties"].keys()
        or set(spec["required"]) - a.keys()
    ):
        raise ValueError()
    for k, v in a.items():
        p = spec["properties"][k]
        if type(v) is not (int if p["type"] == I else str) or v not in p.get(
            "enum", [v]
        ):
            raise ValueError()
        if isinstance(v, str) and (len(v) > 255 or not safe(v)):
            raise ValueError()
    e = a.get("entity", "")
    domain = a.get("domain", "")
    q = a.get("query", "")
    if "entity" in a and not re.fullmatch("[a-z][a-z0-9_]*[.][a-z0-9_]+", e):
        raise ValueError()
    if domain and not re.fullmatch("[a-z][a-z0-9_]{0,49}", domain):
        raise ValueError()
    if q and not re.fullmatch(r"[\w .-]{1,70}", q):
        raise ValueError()
    if n == "clock":
        return now().isoformat()
    if n == "proxmox":
        return prox(**a)
    if n == "notes":
        return [value(note) for note in settings().get("notes", [])[:10]]
    if n == "count_entities":
        src = "states['" + domain + "']" if domain else "states"
        t = (
            "{% set s="
            + src
            + "|list %}{{ [s|count,"
            + ",".join(
                "s|selectattr('state','eq','" + v + "')|list|count"
                for v in ["on", "off", "unavailable", "unknown"]
            )
            + "] }}"
        )
        nums = ha("ha_eval_template", template=t)["result"]
        if isinstance(nums, str):
            nums = json.loads(nums)
        return dict(zip(["total", "on", "off", "unavailable", "unknown"], nums))
    if n == "search":
        offset = a.get("offset", 0)
        if not (domain or q or a.get("state")) or not 0 <= offset <= 10000:
            raise ValueError()
        d = ha(
            "ha_search",
            query=q,
            domain_filter=domain or None,
            state_filter=a.get("state"),
            limit=15,
            offset=offset,
        )
        return [
            pick(x, "entity_id friendly_name state")
            for x in d["entities"]
            if safe(x["entity_id"]) and safe(x.get("friendly_name") or "")
        ]
    if n == "state":
        keys = "unit_of_measurement current_temperature temperature hvac_action last_triggered current_position battery_level"
        d = ha("ha_get_state", entity_id=e, attribute_keys=keys.split())
        return {
            **pick(d, "entity_id state last_changed last_updated"),
            **pick(d.get("attributes", {}), keys),
        }
    if n == "automation":
        if not e.startswith("automation."):
            raise ValueError()
        result = {"state": call("state", {"entity": e})}
        try:
            result["config"] = project(
                ha("ha_config_get_automation", entity_id=e)["config"]
            )
        except Exception:
            result["config"] = "nicht verfügbar"
        traces = ha("ha_get_automation_traces", entity_id=e, limit=5)["traces"]
        result["traces"] = [
            {
                **pick(x, "state last_step script_execution"),
                **pick(x.get("timestamp", {}), "start finish"),
            }
            for x in traces
        ]
        return result
    if n == "history":
        h = a.get("hours", 1)
        if not 1 <= h <= 168:
            raise ValueError()
        end = now()
        start = end.astimezone(dt.timezone.utc) - dt.timedelta(hours=h)
        d = ha(
            "ha_get_history",
            entity_ids=e,
            start_time=start.isoformat(),
            end_time=end.isoformat(),
            no_attributes=True,
            limit=1000,
            order="desc",
        )["entities"][0]
        rows = d.get("states", [])
        vals = []
        for x in rows:
            try:
                v = float(x["state"])
            except (TypeError, ValueError):
                continue
            if math.isfinite(v):
                vals.append(v)
        return dict(
            hours=h,
            truncated=d.get("has_more"),
            count=len(rows),
            minimum=min(vals, default=None),
            maximum=max(vals, default=None),
            latest=[pick(x, "state last_changed") for x in rows[:12]],
        )
    if n == "errors":
        log = ha("ha_get_logs", source="error_log", search=q or None, limit=20)["log"]
        return [
            m.groups()
            for m in re.finditer(
                r"(?m)^(\d{4}-\d\d-\d\d[ T]\d\d:\d\d:\d\d).*? (ERROR|WARNING|CRITICAL) .*?\[([a-zA-Z0-9_.]+)\]",
                log,
            )
        ]
    raise ValueError()


def handle(m):
    method = m["method"]
    p = m.get("params", {})
    if method == "initialize":
        return dict(
            protocolVersion="2025-06-18",
            capabilities={"tools": {}},
            serverInfo=dict(name="voice_read", version="1.0"),
        )
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": list(TOOLS.values())}
    if method != "tools/call":
        raise ValueError()
    try:
        obj = call(p["name"], p.get("arguments", {}))
        out = json.dumps(obj, ensure_ascii=False, allow_nan=False)
        if len(out) > 6500:
            out = json.dumps({"truncated": True, "excerpt": out[:5800]})
        return dict(content=[dict(type="text", text=out)])
    except Exception as exc:
        return dict(
            isError=True,
            content=[
                dict(
                    type="text",
                    text="Abfrage gesperrt oder fehlgeschlagen: " + type(exc).__name__,
                )
            ],
        )


if __name__ == "__main__":
    for line in sys.stdin:
        try:
            m = json.loads(line)
            if "id" not in m:
                continue
            response = dict(jsonrpc="2.0", id=m["id"], result=handle(m))
        except Exception:
            response = dict(
                jsonrpc="2.0", id=None, error=dict(code=-32601, message="Unsupported")
            )
        print(json.dumps(response), flush=True)
