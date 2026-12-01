"use strict";

const { readFileSync, writeFileSync } = require("node:fs");
const assert = require("node:assert/strict");
const { runInNewContext } = require("node:vm");

const [input, output] = process.argv.slice(2);
const source = JSON.parse(readFileSync(input, "utf8"));
const states = [false, true].map(withDiagnosticBalance => {
  const calls = [];
  const exchange = {
    SetPrecision(price, amount) { assert.equal(price, 2); assert.equal(amount, 3); },
    GetOrders() { return []; },
    GetAccount() { return { Balance: 10_000, Stocks: 0 }; },
    GetTicker() { return { Buy: source.bestBid, Sell: source.bestAsk }; },
    Buy(price, amount) {
      assert(price >= source.bestAsk);
      assert.equal(Math.trunc(amount * 1000) / 1000, source.executed);
      assert(source.executed <= source.observedAskAmount);
      calls.push(["buy", price, amount]);
      return "archive-control";
    },
    GetOrder(id) {
      assert.equal(id, "archive-control");
      calls.push(["closed", source.bestAsk, source.executed]);
      return { Status: 1, Price: source.bestAsk, Amount: source.executed };
    },
    Sell(price, amount) { calls.push(["sell", price, amount]); },
  };
  const args = {
    ...source.parameters, startpricex: source.start, exchange, _C: fn => fn(),
    ORDER_STATE_CLOSED: 1, Log() {}, Sleep() {},
  };
  if (withDiagnosticBalance) args.leftStocks = source.executed;
  let failure;
  try {
    runInNewContext(source.code + "\nmain()", args, {
      timeout: 1500, contextCodeGeneration: { strings: false, wasm: false },
    });
  } catch (error) {
    failure = error.name + ": " + error.message;
  }
  assert.deepEqual(calls.map(x => x[0]), ["buy", "closed"]);
  assert.equal(failure, withDiagnosticBalance ?
    "ReferenceError: orderList is not defined" : "ReferenceError: leftStocks is not defined");
  return { supplied_balance_for_diagnostic_only: withDiagnosticBalance, calls, failure };
});
writeFileSync(output, JSON.stringify(states) + "\n");
