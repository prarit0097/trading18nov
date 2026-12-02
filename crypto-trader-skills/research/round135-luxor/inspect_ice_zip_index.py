from hashlib import sha256
from pathlib import Path
import json,re,struct,sys
import requests

folder=Path(sys.argv[1])
url="https://www.ice.com/publicdocs/data/tvus-historic-ticks-2013-2022.zip"
total=102515459
def part(first,last):
    with requests.get(url,headers={"Range":f"bytes={first}-{last}",
        "Accept-Encoding":"identity"},stream=True,timeout=(7,9)) as r:
        expected=f"bytes {first}-{last}/{total}"
        assert r.status_code==206 and r.headers.get("Content-Range")==expected,(r.status_code,r.headers.get("Content-Range"))
        data=r.raw.read(last-first+1)
        assert len(data)==last-first+1
        return data,{"content_range":expected,"bytes":len(data),"sha256":sha256(data).hexdigest()}
tail_start=total-65557
tail,tail_receipt=part(tail_start,total-1)
pos=tail.rfind(b"PK\x05\x06")
assert pos>=0
signature,disk,cd_disk,disk_count,count,size,off,comment_len=struct.unpack_from("<4s4H2LH",tail,pos)
assert not disk and not cd_disk and disk_count==count and pos+22+comment_len==len(tail)
assert 0<size<2_000_000 and off+size<=total
if off>=tail_start:
    central=tail[off-tail_start:off-tail_start+size]
    cd_receipt={"contained_in_tail":True,"sha256":sha256(central).hexdigest(),"bytes":len(central)}
else:
    central,cd_receipt=part(off,off+size-1)
index=0
names=[]
while index<size:
    assert central[index:index+4]==b"PK\x01\x02"
    filename_bytes,extra_bytes,comment_bytes=struct.unpack_from("<HHH",central,index+28)
    beginning=index+46
    name=central[beginning:beginning+filename_bytes].decode()
    names.append(name)
    index=beginning+filename_bytes+extra_bytes+comment_bytes
assert len(names)==count and index==size
years=sorted(set(re.findall(r"(?:19|20)[0-9]{2}"," ".join(names))))
dated_names=sorted(set(re.findall(r'20[0-9]{2}-[01][0-9]-[0-3][0-9]'," ".join(names))))
assert len(dated_names)>3500
report={"minimum_daily_member_date":dated_names[0],"maximum_daily_member_date":dated_names[-1],
    "daily_member_count":len(dated_names),
    "exact_public_reference_dates":{date:date in dated_names for date in ("2022-12-30","2023-02-08","2024-08-09")},
    "url":url,"total_bytes":total,"tail":tail_receipt,"central_directory":cd_receipt,
    "members":count,"years_labeled":years,"first_names":names[:8],"last_names":names[-8:],
    "exact_2024_name_matches":[n for n in names if re.search(r"(?<![0-9])2024",n)],
    "scope":"Read the ZIP central directory directly. No trade row was opened."}
(folder/"ice-archive-index.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
print(json.dumps(report,indent=2),flush=True)
