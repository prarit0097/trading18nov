"use strict";

// Run the exact published source in an offline, capture-only FMZ interface fixture.
const fs = require("node:fs");
const vm = require("node:vm");

const source = fs.readFileSync(process.argv[2], "utf8");
const fixture = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));

function run(scenario) {
  const events = [];
  const registry = new Map();
  const memory = new Map();
  const stop = Symbol("scope complete");
  const originMillis = fixture.startUs / 1000;
  let elapsed = 0;

  function trace(kind, ...properties) {
    events.push({ elapsed, kind, properties });
  }

  function market(currency) {
    const exchange = {
      currency,
      SetContractType: (name) => trace("contract", currency, name),
      SetMarginLevel: (value) => trace("leverage", currency, value),
      SetMaxBarLen: (_value) => {},
      GetCurrency: () => currency,
      GetOrders: () => scenario.order ? [{ Id: 70, Info: { time: originMillis - 60000 } }] : [],
      GetAccount: () => ({ Info: { assets: [{ asset: "BTC", walletBalance: "1", unrealizedProfit: "0", marginBalance: "1", availableBalance: "1" }] } }),
      GetTicker: () => {
        const family = currency === "BTC_USD" ? "coin" : "linear";
        const asofPrice = fixture.tickerByTime[family][elapsed];
        if (asofPrice === undefined) throw Error("actual ticker missing for selected clock");
        trace("tickerLast", currency, asofPrice);
        return { Last: Number(asofPrice) };
      },
      SetDirection: (side) => trace("direction", currency, side),
      Buy: (price, amount) => trace("buyIntent", currency, price, amount),
      Sell: (price, amount) => trace("sellIntent", currency, price, amount),
      CancelOrder: (id) => trace("cancelIntent", currency, id),
    };
    registry.set(currency, exchange);
    return exchange;
  }

  function bindDial(uri) {
    trace("dial", uri);
    // The only valid BTC endpoint the unmodified source can emit is USD-M.
    const data = uri === "wss://fstream.binance.com/ws/btcusdt@forceOrder|reconnect=true" ? fixture.linearMessages : [];
    let done = 0;
    return {
      read: (mode) => {
        if (mode !== -2) throw Error(`unexpected Dial.read mode ${mode}`);
        const begin = done;
        const now = fixture.startUs + elapsed * 1000000;
        while (done < data.length && data[done].arrival_us <= now) done += 1;
        if (done === begin) return null;
        const latest = data[done - 1];
        trace("receivedNewest", latest.side, latest.arrival_us, done - begin - 1);
        return JSON.stringify({ o: { S: latest.side } });
      },
    };
  }

  class ClockDate extends Date {
    constructor() {
      super(originMillis + elapsed * 1000);
    }
  }

  const exchanges = scenario.currencies.map(market);
  const context = vm.createContext({
    ...fixture.renderedDefaults,
    xbtApi: scenario.xbtApi,
    cancelOrderTime: scenario.cancelOrderTime ?? fixture.renderedDefaults.cancelOrderTime,
    exchange: registry.get(scenario.accountMarket),
    exchanges,
    Date: ClockDate,
    Unix: () => originMillis / 1000 + elapsed,
    Sleep: (milliseconds) => {
      if (milliseconds !== 1000) throw Error("unexpected polling clock");
      elapsed += 1;
      if (elapsed > scenario.maxSeconds) throw stop;
    },
    _G: (...args) => args.length === 2 ? memory.set(args[0], args[1]) : memory.get(args[0]),
    _C: (fn, ...args) => fn(...args),
    _N: (value, decimals) => Math.trunc(value * 10 ** decimals) / 10 ** decimals,
    Dial: bindDial,
    Log: () => {},
    LogProfit: () => {},
    LogStatus: () => {},
    PD_LONG: 0,
    PD_SHORT: 1,
    PERIOD_M1: 60,
    $: {
      GetPrecision: (exchange) => trace("templatePrecision", exchange.currency),
      GetPricePrecision: () => 1,
      GetAmountPrecision: () => 3,
      GetPosByDirection: (direction, exchange) =>
        scenario.existingShort && exchange.currency === "BTC_USD" && direction === 1 ? { Amount: 3 } : null,
      CloseAmount: (direction, amount, _pos, exchange) => {
        trace("templateCloseIntent", exchange.currency, direction, amount);
        return false;
      },
      CancelAllOrder: (exchange) => trace("templateCancelAll", exchange.currency),
    },
  });
  new vm.Script(source, { filename: "4756.md:javascript" }).runInContext(context, { timeout: 1500 });
  try {
    vm.runInContext("main()", context, { timeout: 1500 });
  } catch (error) {
    if (error !== stop) throw error;
  }
  if (scenario.onExitProbe) {
    trace("exitProbe");
    vm.runInContext("onexit()", context, { timeout: 1000 });
  }
  return events;
}

const output = {};
for (const [name, scenario] of Object.entries(fixture.scenarios)) output[name] = run(scenario);
process.stdout.write(JSON.stringify(output));
