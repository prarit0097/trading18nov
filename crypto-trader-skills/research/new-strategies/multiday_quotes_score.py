"""Score a single preregistered multi-date quote arm. Public data readiness only."""
from decimal import Decimal as D
from itertools import combinations,product
from sweep_depletion import FIVE,FIX,at,public_checks,cap_budget
from aligned_pair_checks import provider_bounds
from basket_replay import levels, DRAG
from roster_books import fee
from roster_books import blob,sha

def result(status,stage,reason,**details):
    return dict(status=status,stage=stage,reason=reason,measured=status!='missing',success=status=='success',**details)

def prepared(rows,instant,probe,anchor,*,probe_cut=None):
    if not probe:return None,'missing_probe'
    scheduled=instant if probe_cut is None else probe_cut
    if instant-scheduled not in range(5):return None,'probe_reuse_outside_four_seconds'
    begin=probe['begin'][0]/1e9
    if not scheduled-8.01<=begin<=scheduled-7:return None,'missed_probe_start'
    try:bounds=list(map(float,provider_bounds(probe,anchor,instant,True)))
    except (ValueError,KeyError,TypeError,AssertionError,ZeroDivisionError):return None,'unverified_clock'
    lo,hi=bounds;cut=instant*1000
    if not rows or rows[-1]['wall_ms']+lo<=cut:return None,'missing_postcut_receipt_watermark'
    ack={}
    for r in rows:
        if r['wall_ms']+1+hi>=cut:break
        if r['message']['type']=='subscriptions':
            for leg in r['message'].get('channels',[]):
                key=leg['name']
                if key in ('ob_l2','mark_price') and set(leg['symbols'])==set(FIVE if key=='ob_l2' else ['MARK:'+s for s in FIVE]):
                    ack[key]=r['sequence']
    if set(ack)!={'ob_l2','mark_price'}:return None,'incomplete_subscription_acknowledgment'
    # Do not accept packets from before the acknowledgement for their own channel.
    observed=[r for r in rows if r['message']['type'] not in ack or r['sequence']>ack[r['message']['type']]]
    phase=at(instant,observed,FIVE,bounds)
    for v in phase.values():
        for field in ('books','marks'):
            errors=set(v[field+'_errors']);errors.discard('age_or_clock')
            for r in v[field]:
                m=r['message'];ex=m.get('lts',m['ts'])
                if instant*10**6-ex>3_000_000:errors.add('stale_exchange_update')
                if ex>instant*10**6:errors.add('future_exchange_update')
                if r['wall_ms']*1000+lo*1000<m['ts']:errors.add('publication_order_uncertain')
            v[field+'_errors']=sorted(errors)
    return phase,None

UNKNOWN={'feed','clock','missing','future_exchange_update','publication_order_uncertain','sequence','update_after_publish'}
def uncertain(p):
    return any(set(p[field+'_errors'])&UNKNOWN for field in ('books','marks'))

def trouble(phase):
    return {s:{k:phase[s][k+'_errors'] for k in ('books','marks')} for s in phase}
def quotes(phase,ss,sides,products,closing=False):
    evidence={}
    for s in ss:
        possibilities=[]
        for r in phase[s]['books']:
            m=r['message']
            if not m['b'] or not m['a']:continue
            bid,nb=map(lambda x:D(str(x)),m['b'][0]);ask,na=map(lambda x:D(str(x)),m['a'][0])
            if min(bid,ask)<=0:continue
            side=-sides[s] if closing else sides[s]
            p,n=(ask,na) if side==1 else (bid,nb)
            usd=p*D(products[s]['contract_value'])*3
            possibilities.append(dict(bid=str(bid),ask=str(ask),marketable_price=str(p),available_contracts=str(n),
                spread_bp=str((ask-bid)/bid*10000),model_fee_usd=str(usd*fee(products[s])),model_drag_allowance_usd=str(usd*DRAG)))
        evidence[s]=possibilities
    return evidence

def selection(phase,terms,instant):
    checks=public_checks(phase,terms)
    def first(pool):
        for symbols in combinations(sorted(pool),4):
            for orient in product((1,-1),repeat=4):
                sides=dict(zip(symbols,orient))
                if any(checks[s][str(d)]['reasons'] for s,d in sides.items()):continue
                if any(not funding(instant,terms[s]) for s in symbols):continue
                risk=cap_budget(symbols,sides,checks,terms)
                if risk is not None:
                    caps={s:list(checks[s][str(d)]['caps']) for s,d in sides.items()}
                    return dict(roster=list(symbols),sides=sides,risk=risk,leverage=5,contracts_each=3,decision_caps=caps,selection_quotes=quotes(phase,symbols,sides,terms))
        return None
    def absent(pool):
        # An unobserved quote could complete an apparently infeasible roster. Test
        # whether even the optimistic count can reach four before marking missing.
        possible=[s for s in pool if funding(instant,terms[s]) and (uncertain(phase[s]) or any(not checks[s][str(d)]['reasons'] for d in (1,-1)))]
        return len(possible)>=4 and any(uncertain(phase[s]) for s in possible)
    return dict(checks=checks,issues=trouble(phase),flexible=first(FIVE),fixed=first(FIX),uncertain=dict(flexible=absent(FIVE),fixed=absent(FIX)))
def funding(entry,p):
    interval=int(p['product_specs']['rate_exchange_interval']);return interval>0 and entry%interval!=0 and entry//interval==(entry+600)//interval
def seal_valid(proof,seal,probe,anchor,t):
    if not seal or not probe:return False
    try:
        wall,mono=seal['saved'];a,b=anchor;_,upper=provider_bounds(probe,anchor,t,True)
        return (seal['sha256']==sha(blob(proof)) and abs((wall-a)-(mono-b))<=10_000_000
                and wall/1e9+float(upper)/1000<t and wall>=proof['assembled'][0] and mono>=proof['assembled'][1])
    except (AssertionError,KeyError,ValueError,TypeError,ZeroDivisionError):return False
def grade(name,t,offer,selection_missing,witnessed,opening,closing,terms):
    if offer is None:return result('missing','selection',selection_missing)
    choice=offer[name]
    if not witnessed:return result('missing','witness','missing_or_late_immutable_selection')
    if not choice:
        return result('missing' if offer['uncertain'][name] else 'veto','selection','no_four_feasible',
                      issues=offer['issues'],sides_checked=offer['checks'])
    ss=choice['roster'];sides=choice['sides'];ent,why=opening
    if ent is None:return result('missing','entry',why,choice=choice)
    checked=public_checks(ent,terms,offer['checks'])
    bad={}
    for s in ss:
        d=sides[s];side_checks=checked[s][str(d)];errors=set(side_checks['reasons'])
        caps=choice['decision_caps'][s];tick=D(terms[s]['tick_size'])
        if caps!=offer['checks'][s][str(d)]['caps']:raise ValueError('Changed frozen cap')
        for cap in caps:
            low,high=sorted(levels(D(cap),tick,d))
            if any(not low<D(str(m['message']['p']))<high for m in ent[s]['marks']):
                errors.add('mark_outside_original_bracket')
        if errors:bad[s]=sorted(errors)
    if bad:
        known=any(not uncertain(ent[s]) or set(bad[s])&{'would_chase_original_cap','spread_above_30bp','depth','stale_exchange_update','mark_outside_bracket','mark_outside_original_bracket'} for s in bad)
        return result('veto' if known else 'missing','entry','locked_roster_failed',choice=choice,issues=trouble(ent),reasons=bad)
    current_risk=cap_budget(ss,sides,checked,terms)
    fixed_risk=cap_budget(ss,sides,offer['checks'],terms)
    risk={k:max(fixed_risk[k],current_risk[k]) for k in fixed_risk} if fixed_risk and current_risk else None
    if not risk:return result('veto','entry','risk_or_margin',choice=choice)
    close,why=closing
    if close is None:return result('missing','exit',why,choice=choice,entry_risk=risk)
    reasons={};prices={}
    for s in ss:
        v=close[s];err=set(v['books_errors']+v['marks_errors']);px=[];tick=D(terms[s]['tick_size'])
        for r in v['books']:
            m=r['message']
            if not m['a'] or not m['b']:err.add('invalid_ladder');continue
            ask,asize=map(lambda x:D(str(x)),m['a'][0]);bid,bsize=map(lambda x:D(str(x)),m['b'][0])
            if bid<=0 or bid>=ask or ask%tick or bid%tick:err.add('invalid_tick_or_spread')
            if ask-bid>bid*D('.003'):err.add('spread_above_30bp')
            p,n=(bid,bsize) if sides[s]>0 else (ask,asize)
            if n<3:err.add('opposite_side_depth')
            px.append(str(p))
        if err:reasons[s]=sorted(err)
        prices[s]=px
    if reasons:
        certain=any(set(v)-UNKNOWN for v in reasons.values())
        return result('veto' if certain else 'missing','exit','closing_quote_failed',choice=choice,entry_risk=risk,issues=reasons)
    return result('success','exit','same_locked_four_observable',choice=choice,entry_risk=risk,entry_caps={s:checked[s][str(sides[s])]['caps'] for s in ss},exit_quotes=prices,entry_book=quotes(ent,ss,sides,terms),exit_book=quotes(close,ss,sides,terms,closing=True))
