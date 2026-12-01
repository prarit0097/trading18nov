from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen
from hashlib import sha256
from zipfile import ZipFile
from tarfile import open as tar_open
import json
from io import BytesIO
pypi=json.loads(Path('pypi-kumex-python.json').read_bytes())
def get(version):
 candidates=pypi['releases'][version]
 item=next(x for x in candidates if x["packagetype"]=="sdist")
 with urlopen(item["url"],timeout=20) as r:
  raw=r.read()
 assert sha256(raw).hexdigest()==item["digests"]["sha256"]
 Path(item["filename"]).write_bytes(raw)
 with tar_open(fileobj=BytesIO(raw)) as tar:
  for f in tar.getmembers():
   if f.name.endswith(('/kumex/trade/trade.py','/kumex/client.py','/kumex/base_request/base_request.py','/kumex/market/market.py')):
    src=tar.extractfile(f).read()
    output=Path(f"{version}-{Path(f.name).name}")
    output.write_bytes(src)
    print(version, f.name, str(output), sha256(src).hexdigest())
with ThreadPoolExecutor(max_workers=3) as workers:
 list(workers.map(get, ['2.0.0','2.0.3','2.0.5']))
