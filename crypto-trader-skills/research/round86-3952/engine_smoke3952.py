import json
from pathlib import Path
import socket
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "runtime"))
import pine_compat

outside = Path("E:/coding/code/Trade/AGENTS.md")
try:
    outside.read_bytes()
except PermissionError:
    denied_file = True
else:
    denied_file = False

try:
    with socket.socket() as endpoint:
        endpoint.settimeout(1)
        endpoint.connect(("1.1.1.1", 443))
except OSError as error:
    denied_network = error.winerror == 10013
else:
    denied_network = False

assert denied_file and denied_network
chart = [
    dict(time=i * 14_400_000 + 1691971200000, open=100 + i, high=105 + i, low=98 + i, close=102 + i, volume=20)
    for i in range(3)
]
source = '''
//@version=4
strategy("receipt", overlay=true)
if bar_index == 0
    strategy.entry("BUY", strategy.long)
if bar_index == 1
    strategy.close("BUY")
plot(strategy.equity, title="equity")
'''
output = pine_compat.run_script(source, chart)
(ROOT / "engine-smoke3952.json").write_text(json.dumps(output, indent=2), encoding="utf-8")
