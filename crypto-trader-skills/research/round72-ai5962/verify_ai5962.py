"""Check the published prediction producer and controller using archived candles."""
import ast
import asyncio
from collections import Counter
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
from zipfile import ZipFile
from types import SimpleNamespace
from decimal import Decimal

import numpy as np
import pandas as pd
import pandas_ta  # Registers DataFrame.ta for the unmodified notebook cell.
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report

ROOT = Path(__file__).resolve().parent
MANIFEST = json.loads((ROOT / 'input-manifest.json').read_bytes())
for name, evidence in MANIFEST.items():
    assert sha256((ROOT / name).read_bytes()).hexdigest() == evidence['sha256'], name

from triple_barrier_method import triple_barrier_method

DAY = 86_400
TRAIN_DAYS = ('2025-02-26','2025-02-27','2025-02-28')
TEST_DAY = '2025-03-01'
COLS = ('timestamp','open','high','low','close','volume','close_time_us','quote_asset_volume',
        'n_trades','taker_buy_base_volume','taker_buy_quote_volume','ignore')


def load_day(day):
    zip_file = ROOT / f'BTCUSDT-1s-{day}.zip'
    source_sha = sha256(zip_file.read_bytes()).hexdigest()
    assert source_sha == zip_file.with_suffix('.zip.CHECKSUM').read_text().split()[0]
    with ZipFile(zip_file) as archive:
        df = pd.read_csv(archive.open(archive.namelist()[0]), names=COLS)
    start_us = int(pd.Timestamp(day,tz='UTC').timestamp()) * 1_000_000
    expected = np.arange(start_us,start_us+DAY*1_000_000,1_000_000,dtype=np.int64)
    assert np.array_equal(df.timestamp.to_numpy(),expected)
    assert np.array_equal(df.close_time_us.to_numpy(),expected+999_999)
    assert (df[['open','high','low','close']] > 0).all().all()
    df.timestamp /= 1_000_000
    return df.drop(columns=['close_time_us','ignore']).astype(float), source_sha


def cell(name,index):
    contents=json.loads((ROOT/name).read_bytes())
    return ''.join(contents['cells'][index]['source'])


def label(data):
    # Same comparisons, path boundaries and 300s timeout as the author's loop.
    df=data.copy()
    df.index=pd.to_datetime(df.timestamp,unit='s')
    df['side']=1
    df['target']=df.close.rolling(200).std()/df.close
    df.dropna(subset='target',inplace=True)
    prices=df.close.to_numpy()
    target=df.target.to_numpy()
    horizon=300
    n=len(df)
    offsets=np.arange(horizon+1,dtype=np.int32)
    stops=[]
    profits=[]
    for start in range(0,n,8192):
        i=np.arange(start,min(start+8192,n))
        path_id=i[:,None]+offsets
        valid=path_id<n
        returns=prices[np.minimum(path_id,n-1)]/prices[i,None]-1
        lower=valid & (returns < -3.5*target[i,None])
        upper=valid & (returns > 3.5*target[i,None])
        stops.extend(np.where(lower.any(axis=1),lower.argmax(axis=1),horizon+1))
        profits.extend(np.where(upper.any(axis=1),upper.argmax(axis=1),horizon+1))
    stops=np.array(stops)
    profits=np.array(profits)
    nsec=df.index.to_numpy(dtype='datetime64[ns]')
    sl_time=nsec+stops.astype('timedelta64[s]')
    tp_time=nsec+profits.astype('timedelta64[s]')
    sl_time[stops>horizon]=np.datetime64('NaT')
    tp_time[profits>horizon]=np.datetime64('NaT')
    best=np.minimum(horizon,np.minimum(stops,profits))
    df['tl']=df.index+pd.Timedelta(seconds=horizon)
    df['stop_loss_time']=sl_time
    df['take_profit_time']=tp_time
    df['close_time']=nsec+best.astype('timedelta64[s]')
    # Source idxmin breaks exact deadline ties in take-profit then stop-loss order.
    df['close_type']=np.where((profits<=stops)&(profits<=horizon),1,np.where(stops<=horizon,-1,0))
    df['ret']=prices[np.minimum(np.arange(n)+best,n-1)]/prices-1
    df['real_class']=np.sign(df.ret)
    df['tp']=df.close*(1+3.5*df.target)
    df['sl']=df.close*(1-3.5*df.target)
    return df


def source_method(file,cls,name,namespace):
    tree=ast.parse((ROOT/file).read_bytes())
    parent=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name==cls)
    method=next(n for n in parent.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name)
    code=compile(ast.Module(body=[method],type_ignores=[]),str(file),'exec')
    exec(code,namespace)
    return namespace[name]


class StopWitness(Exception):
    pass


def run_service(model,scaler,window,service_handler):
    raw=[]
    cand=SimpleNamespace(ready=True,candles_df=window)
    def receive(prediction,pair,target):
        raw.append((prediction.tolist(),float(target)))
        raise StopWitness
    obj=SimpleNamespace(candles=cand,model=model,scaler=scaler,
                        publish_prediction=receive,candles_config=SimpleNamespace(trading_pair='BTC-USDT'))
    try:
        asyncio.run(service_handler(obj))
    except StopWitness:
        pass
    assert len(raw)==1
    return raw[0]


def main():
    chunks=[]
    inputs={}
    for day in (*TRAIN_DAYS,TEST_DAY):
        frame,h=load_day(day)
        chunks.append(frame)
        inputs[day]=h
    training=pd.concat(chunks[:3],ignore_index=True)
    validation=training.iloc[:1800].copy();validation['side']=1
    literal=triple_barrier_method(validation.copy(),tp=3.5,sl=3.5,tl=300,std_span=200,trade_cost=0.0)
    literal_label_types=sorted({type(x).__name__ for x in literal.close_type})
    with pd.option_context('mode.copy_on_write',False):
        exact=triple_barrier_method(validation,tp=3.5,sl=3.5,tl=300,std_span=200,trade_cost=0.0)
    reference=label(training.iloc[:1800])
    for col in ('close_type','close_time','stop_loss_time','take_profit_time','target','ret'):
        pd.testing.assert_series_equal(reference[col],exact[col],check_dtype=False)
    generated=label(training)
    days_len=len(training)
    assert days_len==3*DAY and generated.index[-1]==pd.Timestamp('2025-02-28 23:59:59')
    features={'df_with_tbm':generated,'warnings':__import__('warnings')}
    exec(compile(cell('1_feature_engineering.ipynb',9),'published_feature_cell','exec'),features)
    processed=features['df_processed']
    scaler=features['scaler']
    model_lines=cell('2_modelling.ipynb',1)
    # Use embedded sklearn stages. The removed opening is only notebook parquet IO.
    fit='\n'.join(model_lines.splitlines()[model_lines.splitlines().index('# Prepare features and target'):])
    fit=fit.split('# Save the model and scaler',1)[0]
    env=globals().copy();env['df_with_features']=processed
    exec(compile(fit,'published_random_forest_cell','exec'),env)
    model=env['model']
    assert list(model.classes_)==[-1,0,1]
    assert list(scaler.feature_names_in_)==list(model.feature_names_in_)
    service=source_method('prediction_service.py','PredictionService','prediction_loop',{'asyncio':asyncio,'time':__import__('time')})
    handle=source_method('ai_livestream.py','AILivestreamController','_handle_ml_signal',{})
    sample=pd.concat([training.iloc[-999:],chunks[3].iloc[:240]],ignore_index=True)
    outputs=[]
    for end in range(999,len(sample)):
        window=sample.iloc[end-999:end+1].copy()
        probabilities,target=run_service(model,scaler,window,service)
        obs=int(window.timestamp.iloc[-1])+1
        payload={'probabilities':probabilities,'target_pct':target,'timestamp':obs}
        control=SimpleNamespace(config=SimpleNamespace(short_threshold=0.5,long_threshold=0.5),processed_data={})
        handle(control,payload,'hbot/predictions/btc_usdt/ML_SIGNALS')
        decision=control.processed_data['signal']
        assert decision==(-1 if probabilities[0]>0.5 else 1 if probabilities[2]>0.5 else 0)
        assert abs(sum(probabilities)-1)<1e-12
        # Canonical rounding below suppresses last-bit parallel RF sum differences.
        outputs.append({'closed_candle_observed_epoch':obs,'probabilities':[round(p,12) for p in probabilities],
                        'target_pct':round(target,14),'controller_signal':decision,
                        'last_raw_candle_volume_quote':float(window.quote_asset_volume.iloc[-1])})
    assertion={'input_range_seconds_training':days_len,'first_and_last_utc_training':['2025-02-26T00:00:00Z','2025-02-28T23:59:59Z'],
               'data_checksums_by_day':inputs,'literal_control_label_types':literal_label_types,'exact_label_witness_rows':len(reference),'feature_rows':len(processed),'n_fit':len(env['X_train']),
               'n_in_sample_holdout':len(env['X_test']),'classes':['short','neutral','long'],
               'features':list(model.feature_names_in_),'test_service_batches':len(outputs),
               'test_signals':dict(Counter(x['controller_signal'] for x in outputs)),
               'test_rows_without_volume':sum(x['last_raw_candle_volume_quote']==0 for x in outputs),
               'live_signal_decode_outputs':outputs,
               'dependency_versions':{p:version(p) for p in ('pandas-ta','pandas','numpy','scikit-learn')},
              }
    # A causal expanding-window pass locates candidates. Its EMA warmup can differ
    # from the publisher's trailing 1,000 rows, so verify every reported crossing
    # in the exact trailing-window callback before treating it as a native signal.
    static = pd.concat([training.iloc[-999:],chunks[3]],ignore_index=True)
    batch = []
    class Monitor:
        def predict_proba(self,frame):
            out=model.predict_proba(frame)
            batch.append((frame.index.to_numpy(),out))
            return out
    run_service(Monitor(),scaler,static,service)
    indices,probabilities=batch[0]
    keep=indices>=999
    opportunities={}
    for name,col in [('short',0),('long',2)]:
        candidate=indices[keep & (probabilities[:,col]>0.5)]
        first=candidate[np.r_[True,np.diff(candidate)>1]] if len(candidate) else candidate
        verified=[]
        for index in first[:3]:
            position=int(index)
            window=static.iloc[position-999:position+1]
            out,target=run_service(model,scaler,window,service)
            payload={'probabilities':out,'target_pct':target,'timestamp':int(window.timestamp.iloc[-1])+1}
            control=SimpleNamespace(config=SimpleNamespace(short_threshold=0.5,long_threshold=0.5),processed_data={})
            handle(control,payload,'hbot/predictions/btc_usdt/ML_SIGNALS')
            verified.append({'closed_candle_observed_epoch':payload['timestamp'], 'signal':control.processed_data['signal'],
                             'probabilities':[round(x,12) for x in out], 'target_pct':round(target,14)})
        opportunities[name]={'expanding_pass_rows_over_threshold':len(candidate),
                            'separate_contiguous_runs':len(first), 'exact_trailing_confirmations_checked':verified}
    assertion['expanding_pass']={'day':TEST_DAY,'causally_visible_feature_rows':int(keep.sum()),'candidates':opportunities}
    Path('ai5962-closed-candle-witness.json').write_text(json.dumps(assertion,indent=2)+'\n',encoding='utf8',newline='\n')
    print('Verified native prediction loop and controller',len(outputs),assertion['test_signals'],flush=True)


if __name__=='__main__':
    main()
