from datetime import datetime, timezone
from pathlib import Path
from hashlib import sha256
import gzip,re,json

root=Path(__file__).resolve().parent
full=root/"input4595-extended.json.gz"
raw=gzip.decompress(full.read_bytes())
tag=b',"books":['
start=raw.index(tag)+len(tag)
end=raw.index(b'],"trades":[',start)
first_open=1789134589300
potential_close=1789483200000
keep=[(first_open-600000,first_open+600000),(potential_close-3_600_000,potential_close+4_000_000)]
pattern=re.compile(rb'\[(\d{13}),\[(\[\d+,\d+\])(?:,\[\d+,\d+\])*\],\[(\[\d+,\d+\])(?:,\[\d+,\d+\])*\]\]')
out=root/"input4595-compact.json.gz"
count=deep=0
last=start
with gzip.GzipFile(out,"wb",compresslevel=4,mtime=0) as stream:
    stream.write(raw[:start])
    cache=bytearray()
    for m in pattern.finditer(raw,start,end):
        assert m.start()==last+(0 if count==0 else 1),(last,m.start(),raw[last:last+60])
        t=int(m[1])
        if count:cache.extend(b',')
        if any(lo<=t<=hi for lo,hi in keep):
            deep+=1
            cache.extend(m[0])
        else:
            cache.extend(b'['+m[1]+b',['+m[2]+b'],['+m[3]+b']]')
        last=m.end()
        count+=1
        if len(cache)>2_000_000:
            stream.write(cache)
            cache.clear()
    assert last==end
    stream.write(cache)
    stream.write(raw[end:])
assert count==4_191_101
receipt={"events":count,"full_levels_events":deep,"source_sha256":sha256(full.read_bytes()).hexdigest(),
         "compact_sha256":sha256(out.read_bytes()).hexdigest(),"full_levels_intervals_ms":keep}
(root/"compact-receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf8")
print(receipt)
