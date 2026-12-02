from hashlib import sha256
from pathlib import Path
import json, sys
p=Path.cwd()
sys.path.insert(0,str(p.parents[1]/'list1384'/'readers'))
import duckdb
query='''WITH msg AS (
  SELECT min(file_row_number) AS pos, received_time, event_time, first_update_id AS first_id, final_update_id AS final_id, prev_final_update_id AS previous_id
  FROM read_parquet(?,file_row_number=true)
  GROUP BY received_time,event_time,first_id,final_id,previous_id
), cmp AS (
  SELECT *,lag(final_id) OVER (ORDER BY pos) AS preceding_final FROM msg
)
SELECT count(*),count(*) FILTER (WHERE preceding_final IS NOT NULL AND previous_id IS DISTINCT FROM preceding_final),
arg_min(previous_id,pos),arg_min(first_id,pos),arg_min(final_id,pos),arg_max(final_id,pos),min(event_time),max(event_time),count(*) FILTER (WHERE event_time<=1759336647935) FROM cmp
'''
hourly={}
gaps={}
with duckdb.connect(config={'threads':'3'}) as con:
 for hour in ('14','15','16'):
  parquet=(p if hour != '16' else p.parent)/f'book-2025-10-01-{hour}.parquet'
  hourly[hour]=con.execute(query,[str(parquet)]).fetchone()
  detail_sql = query.split('\nSELECT count(*)', 1)[0] + ' SELECT event_time, received_time, preceding_final, previous_id, first_id, final_id FROM cmp WHERE preceding_final IS NOT NULL AND previous_id IS DISTINCT FROM preceding_final ORDER BY pos'
  gaps[hour] = con.execute(detail_sql, [str(parquet)]).fetchall()
arrival = 1759336647935
assert all(row[0] > arrival for hour in gaps.values() for row in hour)
report={'source_pack':'october1-entry-anchor-audit.json','arrival_ms':arrival,'hour_stats_columns':['distinct_update_messages','previous_id_mismatches_within_hour','first_message_prev_final','first_message_first_id','first_message_final_id','last_message_final_id','minimum_event_time_ms','maximum_event_time_ms','messages_at_or_before_arrival'], 'hour_stats':hourly, 'pu_links':{previous+' to '+current:hourly[previous][5]==hourly[current][2] for previous,current in [('14','15'),('15','16')]}, 'gap_columns':['event_time_ms','received_ns','preceding_final','message_previous_final','message_first','message_final'], 'gap_rows':gaps, 'book_anchor_status':'No snapshot in 14, 15 or 16. The only observed native sequence mismatch is strictly after modeled arrival. Earlier sequence continuity cannot establish an initial book.'}
b=(json.dumps(report,indent=2)+'\n').encode(); (p/'october1-entry-sequence-audit.json').write_bytes(b)
print(sha256(b).hexdigest(),json.dumps(report))
