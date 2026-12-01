#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>
#include "../json.hpp"
using std::abs, std::pow, std::trunc, std::string, std::vector, std::runtime_error, std::max, std::min, std::max_element, std::min_element, std::ifstream, std::ofstream;
using json=nlohmann::json;

int AddMax=3,DPeriod=30,NPeriod=200,LeavePeriod=100,OpenAmount=2,StopLoss=20,StopWin=50;
double SlidePrice=1.;
uint64_t nowUs=0;
uint64_t Unix(){ return nowUs/1000000; }
uint64_t UnixNano(){ return nowUs*1000; }
void Sleep(uint64_t ms){ nowUs+=ms*1000; }
string _D(){ return ""; }
double _N(double x,int p){ auto f=pow(10.,p); return trunc(x*f)/f; }
template <typename... A> void Log(A&&...) {}
template <typename... A> void LogStatus(A&&...) {}
template <typename... A> void LogProfit(A&&...) {}
template <typename... A> string format(const char* pattern,A...args) {
    char buf[512]; snprintf(buf,sizeof(buf),pattern,args...); return buf;
}
[[noreturn]] void Panic(string why){ throw runtime_error(why); }

struct Record { uint64_t Time; double Open,High,Low,Close; };
struct Records : vector<Record> {
    bool Valid=false;
    vector<double> High() const {vector<double> out; for(const auto&r:*this) out.push_back(r.High); return out;}
    vector<double> Low() const {vector<double> out; for(const auto&r:*this) out.push_back(r.Low); return out;}
};
struct Technicals {
    double Highest(const vector<double>& x,int n) { return *max_element(x.end()-n-1,x.end()-1); }
    double Lowest(const vector<double>& x,int n) { return *min_element(x.end()-n-1,x.end()-1); }
} TA;
struct DepthLevel { double Price,Amount; };
struct Depth { bool Valid=false; vector<DepthLevel> Bids,Asks; };
struct Order { unsigned Id; };
struct Position { string ContractType; double Price,Amount; int Type; };
int PD_LONG=0,PD_LONG_YD=2;
template <typename T> struct List : vector<T> { bool Valid=true; };
struct Account { bool Valid=true; double Stocks=.1,FrozenStocks=0.,Balance=0.,FrozenBalance=0.; };
const string names[2]={"this_week","quarter"};

struct Frame {
    uint64_t receive,venue;
    Depth depth;
    int leg;
    double remaining[2][5]={};
};
struct ContractPosition {
    int sign=0;
    double units=0;
    long double entry_btc=0;
};
struct Pending { unsigned id; int leg; double size; };
vector<Frame> frames;
vector<size_t> venue_order[2];
ContractPosition positions[2];
json order_log=json::array(), fill_log=json::array(), cancel_log=json::array(), flag_log=json::array();
bool any_resting=false, both_once=false, settled=false;
uint64_t private_lat_us=1000;
unsigned next_id=1;
long double fees=0,gross=0,minimum_cash=.1L;
long double peak=0.1L,max_dd=0.0L;
long double netCash(){ return .1L+gross-fees; }
double signed_size(){ return positions[0].units+positions[1].units; }

Frame* venueBook(int leg,uint64_t arrive) {
    const auto& idx=venue_order[leg];
    auto pt=std::upper_bound(idx.begin(),idx.end(),arrive,[](uint64_t t,size_t pos){return t<frames[pos].venue;});
    if (pt==idx.begin()) return nullptr;
    Frame& f=frames[*--pt];
    return arrive-f.venue<=250000 ? &f : nullptr;
}
struct Chart {
    Chart(string) {}
    void add(int index,const json &point,int = 0){ if(index%2!=0) flag_log.push_back(point); }
    void reset(int = 0) {}
    void update(string) {}
};
struct OfflineExchange {
    int leg=0;
    string direction;
    vector<Pending> pending;

    List<Order> GetOrders(){
        List<Order> out;
        for(auto p:pending) if(p.leg==leg) out.push_back({p.id});
        return out;
    }
    List<Position> GetPosition(){
        List<Position> out;
        for(int i=0;i<2;i++){
            const auto &p=positions[i];
            if(p.units) out.push_back({names[i],double(p.units*100.L/p.entry_btc),p.units,p.sign==1?PD_LONG:1});
        }
        return out;
    }
    Account GetAccount(){ return {true,double(netCash()),0.,0.,0.}; }
    string GetName(){ return "Futures_OKCoin"; }
    void SetContractType(const string &c){ if(c!=names[0]&&c!=names[1]) Panic("Unexpected leg"); leg=c==names[0]?0:1; }
    void SetDirection(const string &d){ direction=d; }
    void CancelOrder(unsigned id){
        auto p=std::find_if(pending.begin(),pending.end(),[id](const Pending &n){return n.id==id;});
        if(p==pending.end()) Panic("Unexpected cancel");
        cancel_log.push_back({{"id",id},{"leg",names[p->leg]},{"remaining",p->size},{"cancelled_us",nowUs}});
        pending.erase(p);
    }
    void receipt(bool buy,double price,double units){
        const auto submitted=nowUs;
        const auto arrival=submitted+private_lat_us;
        const auto id=next_id++;
        nowUs=arrival+private_lat_us;
        auto *book=venueBook(leg,arrival);
        auto &pos=positions[leg];
        const bool closing=direction=="closebuy"||direction=="closesell";
        const int sign=direction=="buy"||direction=="closebuy"?1:-1;
        if (units<=0 || (closing && (units>pos.units||pos.sign!=sign)) || (!closing&&pos.units&&pos.sign!=sign))
            Panic("Unsupported or divergent position semantics");
        double unfilled=units;
        if(book) {
            const auto &levels=buy?book->depth.Asks:book->depth.Bids;
            for(size_t i=0;i<levels.size()&&unfilled>0;i++){
                const auto market=levels[i];
                if(buy?market.Price>price:market.Price<price) break;
                auto &available=book->remaining[buy?1:0][i];
                const double take=min(available,unfilled);
                if(take<=0) continue;
                const long double value=100.L*take/market.Price;
                const long double fee=value*.0005L;
                if(!closing && positions[0].entry_btc+positions[1].entry_btc+value>netCash())
                    Panic("Initial coin collateral insufficient at conservative 1x");
                long double realized=0;
                if(closing){
                    const long double cost=pos.entry_btc*(take/pos.units);
                    realized=pos.sign*(cost-value);
                    gross+=realized;
                    pos.entry_btc-=cost;
                    pos.units-=take;
                    if(pos.units==0) pos={};
                } else {
                    pos.sign=sign;
                    pos.units+=take;
                    pos.entry_btc+=value;
                }
                fees+=fee;
                available-=take;
                unfilled-=take;
                minimum_cash=min(minimum_cash,netCash());
                fill_log.push_back({{"id",id},{"contract",names[leg]},{"direction",direction},{"size",take},{"price",market.Price},
                    {"arrival_us",arrival},{"book_exchange_us",book->venue},{"book_receive_us",book->receive},
                    {"book_level",i},{"observed_liquidity",market.Amount},{"fee_btc",fee},{"gross_pnl_btc",realized}});
            }
        }
        order_log.push_back({{"id",id},{"contract",names[leg]},{"direction",direction},{"side",buy?"buy":"sell"},{"price",price},
            {"size",units},{"submitted_us",submitted},{"arrival_us",arrival},{"ack_us",nowUs},{"remaining",unfilled}});
        if(unfilled>0){
            any_resting=true;
            pending.push_back({id,leg,unfilled});
        }
        if(positions[0].units>0&&positions[1].units>0) both_once=true;
        if(both_once&&signed_size()==0&&pending.empty()) settled=true;
    }
    void Buy(double price,double size){ receipt(true,price,size); }
    void Sell(double price,double size){ receipt(false,price,size); }
} exchange;

void mark(uint64_t at){
    long double value=netCash();
    for(int i=0;i<2;i++) {
        const auto &p=positions[i];
        if(p.units==0) continue;
        auto *b=venueBook(i,at);
        if(!b) return;
        const auto fair=p.sign==1?b->depth.Bids[0].Price:b->depth.Asks[0].Price;
        value+=p.sign*(p.entry_btc-p.units*100.L/fair);
    }
    peak=max(peak,value);
    max_dd=max(max_dd,peak-value);
}

#include "hedge.inc"

int main(int argc,char **argv) {
    if(argc!=3) return 2;
    private_lat_us=std::stoull(argv[1])*1000;
    ifstream in("frames5.tsv");
    if(!in) return 3;
    Frame f;
    f.depth=Depth{true,vector<DepthLevel>(5),vector<DepthLevel>(5)};
    while(in>>f.receive>>f.leg>>f.venue){
        for(int j=0;j<5;j++) {
            auto &bid=f.depth.Bids[j],&ask=f.depth.Asks[j];
            if(!(in>>bid.Price>>bid.Amount>>ask.Price>>ask.Amount)) return 7;
            f.remaining[0][j]=bid.Amount;
            f.remaining[1][j]=ask.Amount;
        }
        venue_order[f.leg].push_back(frames.size());
        frames.push_back(f);
    }
    for(auto &idx:venue_order) std::stable_sort(idx.begin(),idx.end(),[](size_t a,size_t b){return frames[a].venue<frames[b].venue;});
    string leg_name[2]={names[0],names[1]};
    Depth observed[2];
    uint64_t seen=0,admitted=0,stale=0,age[2]={};
    Hedge strategy;
    string abort_reason;
    try {
        for(const auto &event:frames) {
            seen++;
            nowUs=max(nowUs,event.receive);
            observed[event.leg]=event.depth;
            age[event.leg]=event.venue;
            if(!age[0]||!age[1]) continue;
            if(nowUs/1000-age[0]/1000>500||nowUs/1000-age[1]/1000>500){stale++;continue;}
            admitted++;
            strategy.Loop(leg_name[0],observed[0],leg_name[1],observed[1]);
            if(!order_log.empty()) mark(nowUs);
            if(settled) break;
        }
    } catch (const std::exception &e) { abort_reason=e.what(); }
    if(seen<5000 || admitted<1000) return 5;
    const json report={{"latency_ms_per_hop",private_lat_us/1000},{"input_events",seen},
        {"causal_gate_passes",admitted},{"causal_gate_skips",stale},{"orders",order_log},{"fills",fill_log},
        {"cancels",cancel_log},{"source_flags",flag_log},{"aborted",abort_reason},{"settled",settled},{"had_passive_or_unsupported",any_resting},
        {"open_units",{positions[0].units,positions[1].units}},{"gross_btc",gross},{"fees_btc",fees},{"net_btc",gross-fees},
        {"marked_dd_btc_observed",max_dd},{"min_cash_btc",minimum_cash},{"last_clock_us",nowUs}};
    ofstream(argv[2]) << report.dump(2)<<"\n";
}
