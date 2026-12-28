"""Disposable stdio MCP fixture. No shell, arbitrary paths or desktop APIs."""
import json
import sys
from pathlib import Path

BUG = "def add8(a, b):\n    return (a+b) & 255, int(a+b >= 255)\n"
FIX = BUG.replace(">= 255", "> 255")
TOOLS = {
    "inspect_adder": "Read the disposable adder source.",
    "preview_layout": "Simulate editor on the left and notes on the right. No desktop access.",
}


def respond(method, params):
    if method == "initialize":
        return dict(protocolVersion="2025-06-18", capabilities={"tools": {}},
                    serverInfo=dict(name="wayne_study", version="1"))
    if method == "tools/list":
        return dict(tools=[dict(name=name, description=desc,
                                annotations={"readOnlyHint": True},
                                inputSchema=dict(type="object", properties={}, additionalProperties=False))
                           for name, desc in TOOLS.items()])
    if method != "tools/call":
        raise KeyError
    name = params.get("name")
    if name not in TOOLS or params.get("arguments", {}) != {}:
        raise ValueError
    if name == "inspect_adder":
        path = Path("adder.py")
        if path.is_symlink() or path.read_bytes() not in (BUG.encode(), FIX.encode()):
            raise ValueError
        text = path.read_text()
        if text not in (BUG, FIX):
            raise ValueError
    else:
        text = "SIMULATION ONLY. Editor left, notes right. No windows moved."
    return dict(content=[dict(type="text", text=text)], isError=False)


if __name__ == "__main__":
    for line in sys.stdin:
        request = json.loads(line)
        if "id" not in request:
            continue
        reply = dict(jsonrpc="2.0", id=request["id"])
        try:
            reply["result"] = respond(request["method"], request.get("params", {}))
        except (KeyError, ValueError, TypeError, OSError):
            reply["error"] = dict(code=-32602, message="Unsupported study request")
        print(json.dumps(reply), flush=True)
