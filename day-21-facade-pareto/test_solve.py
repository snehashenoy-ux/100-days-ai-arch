"""Call /explain the way Grasshopper's Hops component does, without opening Rhino.

    ../day-15-llm-hops/.venv/bin/python app.py &     # in another terminal
    python3 test_solve.py
"""
import json
import time
import urllib.request

from app import picks_from_pareto   # noqa: E402 (only reads out/pareto.json)

URL = "http://127.0.0.1:6501/solve"


def tree(name, values, typ):
    # Hops sends each input as a data tree; a list input is one branch with several items
    return {"ParamName": name, "InnerTree": {"{0}": [{"type": typ, "data": json.dumps(v)} for v in values]}}


opts = picks_from_pareto()
D = "System.Double"
values = [tree("Names", [o["name"] for o in opts], "System.String"),
          tree("Daylight", [o["daylight"] for o in opts], D), tree("Heat", [o["heat"] for o in opts], D),
          tree("Glass", [o["wwr"] for o in opts], D), tree("Top", [o["top"] for o in opts], D),
          tree("Bottom", [o["bottom"] for o in opts], D)]
t = time.time()
req = urllib.request.Request(URL, json.dumps({"pointer": "/explain", "values": values}).encode(),
                             {"Content-Type": "application/json"})
out = json.loads(urllib.request.urlopen(req, timeout=300).read())
print(f"/explain: {time.time() - t:.1f} s")
for v in out["values"]:
    items = [json.loads(i["data"]) for b in v["InnerTree"].values() for i in b]
    print(f"\n{v['ParamName']}:", *items, sep="\n  ")
