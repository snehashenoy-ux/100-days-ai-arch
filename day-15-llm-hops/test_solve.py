"""Call the server the way Grasshopper's Hops component does, without opening Rhino.

    .venv/bin/python app.py &        # in another terminal
    python3 test_solve.py
"""
import json
import time
import urllib.request

URL = "http://127.0.0.1:6500/solve"


def val(name, v, typ="System.String"):
    # Hops sends every input, each as a data tree; values are JSON-encoded inside "data".
    return {"ParamName": name, "InnerTree": {"{0}": [{"type": typ, "data": json.dumps(v)}]}}


def solve(pointer, values):
    body = json.dumps({"pointer": pointer, "values": values}).encode()
    t = time.time()
    req = urllib.request.Request(URL, body, {"Content-Type": "application/json"})
    out = json.loads(urllib.request.urlopen(req, timeout=300).read())
    print(f"{pointer}: {time.time() - t:.1f} s")
    for v in out["values"]:
        items = next(iter(v["InnerTree"].values()))
        print(f"  {v['ParamName']}: {[json.loads(i['data']) if i['type'] == 'System.String' else i['data'][:60] for i in items][:10]}")


if __name__ == "__main__":
    solve("/ask", [val("Prompt", "What is a double-loaded corridor? One sentence."),
                   val("System", "You are a concise assistant for architects."),
                   val("Model", "qwen2.5:7b"), val("Temperature", 0.2, "System.Double")])
    solve("/programme", [val("Brief", "a 2-bed flat with a home studio and a small balcony"),
                         val("Width", 14.0, "System.Double"), val("Model", "qwen2.5:7b")])
