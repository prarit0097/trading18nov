"""Verify fixed-price hurdles independently via the recorded commission and drag schedules."""
from decimal import Decimal
from fractions import Fraction as F
from statistics import median
from r6_cost_hurdle import read,near

def units(v):
    return F(Decimal(str(v)))

def check():
    report=read("r6_cost_hurdle_results.json")["cohorts"]
    original=read("r6_session_transport_results.json.gz")
    sessions={i:r["session"] for i,r in enumerate(original["signals"])}
    paths={key:{i:r["model"] for i,r in enumerate(original["venues"][venue]["policies"]["candidate"][kind]) if r["status"]=="settled"}
           for key,venue,kind in (("production_all","production","standalone"),("production_chronological","production","chronological"),("demo_matched","demo","standalone"))}
    all_rows=paths["production_all"]
    paths["production_on_matched_demo"]={i:all_rows[i] for i in paths["demo_matched"]}
    for key in ("london","newyork"):paths["production_"+key]={i:r for i,r in all_rows.items() if sessions[i]==key}
    old=read("positioning_public_results.json")
    for month in ("july","august"):
        q=old["blocks"][month]["production_tick_models"]["candidate"]["events"]
        paths["earlier_production_"+month]={i:r["outcome"] for i,r in enumerate(q) if r["status"]=="settled"}
    for name,rows in paths.items():
        rs=report[name];parts=[]
        for model in rows.values():
            fees=units(model["fee"] if "fee" in model else sum(x["fee"] for x in model["legs"]))
            drag=units(model["drag"] if "drag" in model else sum(x["drag"] for x in model["legs"]))
            a=fees/F(59,100000);b=drag/F(3,10000)
            near(float(a),float(b));parts.append((units(model["gross"]),b))
        n=len(parts);total=sum(turn for _,turn in parts);gross=sum(g for g,_ in parts)
        near(float(total),rs["turnover"]);near(float(10000*gross/total),rs["pooled_break_even_bp"])
        r=sorted(10000*g/v for g,v in parts)
        near(float(median(r)),rs["median_offer_break_even_bp"])
        cut=r[(n-1)//2];near(float(cut),rs["majority_cost_strictly_below_bp"])
        assert sum(x>cut for x in r)<=n//2 and sum(x>=cut for x in r)>n//2
        for rate,v in rs["rates"].items():
            c=units(rate)
            vals=[g-x*c/10000 for g,x in parts]
            near(float(sum(vals)),v["net"]);assert sum(z>0 for z in vals)==v["wins"]
        near(float(F(89,10)-cut),rs["majority_shift_strictly_above_bp_from_8_9"])
    print(len(paths),"overlapping cohort reconstructions;",sum(len(v) for v in paths.values()),"basket memberships;",len(paths)*5,"cost settings checked.")


if __name__=="__main__":check()

