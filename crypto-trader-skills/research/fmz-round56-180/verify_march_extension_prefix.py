import gzip,json,pathlib,sys
root=pathlib.Path(sys.argv[1]);sys.path.insert(0,str(root));from verify import audit,load,sha
s=root/'sandbox'; base=s/'2021-03-01-1000-first.json.gz'; latest=s/'2021-03-01-1000-extended.json.gz'; before=load(base); after=load(latest)
assert before['polls']==after['polls'][:len(before['polls'])]
assert before['reads']==after['reads'][:len(before['reads'])]
assert before['fills']==after['fills'][:len(before['fills'])]
x=audit(latest,s/'2021-03-01-replay-input-extended.json.gz'); x['first_hour_prefix_exact']=True
out=root/'independent-extended-1000-audit.json';out.write_text(json.dumps(x,indent=2)+'\n',encoding='utf-8'); print(sha(out)); print(x['closed_ledger_exact_decimal']); print(x['raw_l2_verified_order_times'],x['independent_1m_vwap_checks'])
