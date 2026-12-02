from bisect import bisect_right
from datetime import datetime, timezone
import gzip, hashlib, json, sys
from pathlib import Path

root=Path(sys.argv[1]); start=int(datetime(2026,8,1,tzinfo=timezone.utc).timestamp()*1000); day=86400000; end=start+day
book=root/'BTC-USD-260925.OK.csv.gz'; receipts=json.loads((root/'issuer-book-receipt.json').read_bytes()); pin='5296f27da442ef4b57771fcbad8573e74f8d534f711594256cc897bd2640d751'; assert receipts['sha256']==pin==hashlib.sha256(book.read_bytes()).hexdigest()
files={'preceding-daily.json':'8a3aaa80db4b29dff99ed97f5fd4879bdf95465bde0ff1d7aa8a8374e78d03b6','session-daily.json':'5ce712a438e171ed131264a4280c8dcd5cb311a3ce55f6a3b1319b8bc4ed29e3'}
for file,d in files.items(): assert hashlib.sha256((root/file).read_bytes()).hexdigest()==d
pre=list(reversed(json.loads((root/'preceding-daily.json').read_bytes())['data'])); assert len(pre)==51 and [int(r[0]) for r in pre]==list(range(start-day*51,start,day)); assert all(x[-1]=='1' for x in pre)
current,=json.loads((root/'session-daily.json').read_bytes())['data']; assert int(current[0])==start and current[-1]=='1'
pre=[dict(Time=int(row[0]),**{k:float(val) for k,val in zip(('Open','High','Low','Close'),row[1:5])}) for row in pre]
prior_band=(min(x['Low'] for x in pre[-21:-1]),max(x['High'] for x in pre[-21:-1])); with_forming_band=(min(x['Low'] for x in pre[-20:]),max(x['High'] for x in pre[-20:])); assert prior_band==with_forming_band==(62256,67394.4)
min_ask=None; max_bid=None; snapshots=[]; negative_lag=0; max_lag=0; max_snap_gap=0; first=None; last=None; invalid=0; file_clock_regressions=0; max_regression=0
with gzip.open(book,'rt',encoding='utf-8-sig') as f:
 header=f.readline().strip().replace(chr(34),'').split(','); assert header[:8]==['timeMs','exchTimeMs','bid_1_px','bid_1_qty','bid_1_ordCnt','ask_1_px','ask_1_qty','ask_1_ordCnt']; assert header[-1]=='symbol' and len(header)==303
 for line in f:
  clock,ex,pb,vb,_,pa,va,*_=line.split(',',8)
  time,native=int(clock),int(ex); bid,ask,bid_size,ask_size=map(float,(pb,pa,vb,va)); assert line.rstrip().rsplit(',',1)[-1].strip(chr(34))=='BTC-USD-260925.OK'
  assert start<=time<end
  if last is not None and time<last: file_clock_regressions+=1; max_regression=max(max_regression,last-time)
  if not 0<bid<=ask or min(bid_size,ask_size)<=0: invalid+=1
  first=time if first is None else first; last=time
  negative_lag+=native>time; max_lag=max(max_lag,time-native)
  snapshots.append((max(time,native),time,native,bid,ask,bid_size,ask_size));
  if min_ask is None or ask<min_ask[0]: min_ask=(ask,time,native,ask_size)
  if max_bid is None or bid>max_bid[0]: max_bid=(bid,time,native,bid_size)
archive_clocks=sorted(r[1] for r in snapshots); first,last=archive_clocks[0],archive_clocks[-1]; max_snap_gap=max(b-a for a,b in zip(archive_clocks,archive_clocks[1:]))
assert invalid==0 and start+3000>first and last>=end-3000
assert min_ask[0] > prior_band[0] and max_bid[0] < prior_band[1], (min_ask,max_bid,prior_band)
snapshots.sort(key=lambda row:(row[0],row[1],row[2])); availability=[x[0] for x in snapshots]; polls=[]; fresh={5:0,10:0}; max_ages=[0,0]
for clock in range(start+3000,end,3000):
 i=bisect_right(availability,clock)-1; assert i>=0; _,obs,ex,bid,ask,*_=snapshots[i]; assert ex<=clock and obs<=clock
 assert ask>prior_band[0] and bid<prior_band[1]
 for seconds in fresh: fresh[seconds]+= max(clock-obs,clock-ex)<=seconds*1000
 max_ages=[max(max_ages[0],clock-obs),max(max_ages[1],clock-ex)]; polls.append([clock,bid,ask,obs,ex])
assert len(polls)==28799
report=dict(source_book_sha256=pin,raw_snapshot_rows=len(snapshots),scope_utc=['2026-08-01T00:00:03Z','2026-08-01T23:59:57Z'],confirmed_d1_warmup=len(pre),source_gate=dict(ask_at_or_below=prior_band[0],bid_at_or_above=prior_band[1]), min_ask=dict(price=min_ask[0],archive_ms=min_ask[1],exchange_ms=min_ask[2],size=min_ask[3]),max_bid=dict(price=max_bid[0],archive_ms=max_bid[1],exchange_ms=max_bid[2],size=max_bid[3]),all_states_pass_sides_bound=True,raw_invalid_snapshots=invalid, archive_order=dict(first_archive_ms=first,last_archive_ms=last,max_consecutive_archive_gap_ms=max_snap_gap, file_clock_regressions=file_clock_regressions, max_file_clock_regression_ms=max_regression,exchange_later_than_archive_rows=negative_lag,max_archive_minus_exchange_ms=max_lag), polls=len(polls),eligible_gates=0, archive_exchange_age_ms_max=max_ages,polls_with_both_clocks_fresh_seconds=fresh,source_note='Full quoted states with archive and exchange timestamp fields. Availability is the later field. No actual FMZ latency or private book assumed. Both completed-record and extra forming-day-record extrema are equal; native TA excludes the final record.')
(root/'issuer-gate-proof.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8'); (root/'native-input.json').write_text(json.dumps({'bars':pre,'polls':polls},separators=(',',':')),encoding='utf-8'); print(json.dumps(report,indent=2))
