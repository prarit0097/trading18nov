'use strict'
const assert = require('node:assert/strict')
const fs = require('node:fs')
const vm = require('node:vm')
const crypto = require('node:crypto')
const inputFile = process.argv[2]
const outputFile = process.argv[3]
const input = fs.readFileSync(inputFile)
const sha = block => crypto.createHash('sha256').update(block).digest('hex')
assert.equal(sha(input), '15796d64a8ac503d51cc215f13c64e8ac0201746b10817f1b7e3133625634f6f')
const js = input.toString('utf8').match(/\x60{3} javascript\r?\n([\s\S]*?)\r?\n\x60{3}/)[1]
const normalized = js.split(/\r?\n/).map(line => line.trimEnd()).join('\n').trim()
assert.equal(sha(normalized), '89881d651795063dcd41ddeb2289c588cc115fe679cb98878bf0b8ba5d29d4df')
const route = 'https://api.coinmarketcap.com/v2/ticker/825/'
const priceBody = price => JSON.stringify({ data: { quotes: { USD: { price } } } })
const tested = [
  { scenario: 'historical_FMZ_native_Dummy_Data', actualResponses: ['Dummy Data'], poll: 'work', expectedError: 'SyntaxError' },
  { scenario: 'FMZ_transport_empty_string', actualResponses: [''], poll: 'work', expectedError: 'SyntaxError' },
  { scenario: 'http_error_HTML_body', actualResponses: ['<html>unavailable</html>'], poll: 'work', expectedError: 'SyntaxError' },
  { scenario: 'wrong_schema_JSON_body', actualResponses: ['{"status":{"error_code":1002}}'], poll: 'work', expectedError: 'TypeError' },
  { scenario: 'current_FMZ_native_same_url_cache', actualResponses: [priceBody(1.002), priceBody(1.012)], cache: true, poll: 'ratio' },
  { scenario: 'explicit_timed_recorded_responses_positive_control', actualResponses: [priceBody(1.002), priceBody(1.012)], cache: false, poll: 'ratio' },
]
const results = tested.map(test => {
  let network = 0, httpCalls = 0, completedMarketRead = 0
  let value
  const sandbox = vm.createContext({
    A: { GetAccount: () => { completedMarketRead++; return null } },
    B: {},
    _CDelay: () => null,
    _C: (fn, ...args) => {
      for (let i = 0; i < 3; ++i) {
        const result = fn(...args)
        if (result !== null && result !== undefined && result !== false) return result
      }
      throw new Error('finite test retry boundary')
    },
    HttpQuery: url => {
      assert.equal(url, route)
      httpCalls++
      if (test.cache && value !== undefined) return value
      assert.ok(network < test.actualResponses.length)
      value = test.actualResponses[network++]
      return value
    },
  }, { codeGeneration: { strings: false, wasm: false } })
  const evaluate = command => vm.runInContext(command, sandbox, { timeout: 1000 })
  evaluate(normalized)
  evaluate('var p = ExchangProcessor.createNew(A,B); p.init_obj();')
  if (test.poll === 'work') {
    assert.throws(() => evaluate('p.work()'), error => error.name === test.expectedError)
    assert.equal(completedMarketRead, 0)
    assert.equal(network, 1)
    return { scenario: test.scenario, source_exception: test.expectedError, market_calls: completedMarketRead, physical_reads: network }
  }
  const values = [evaluate('p.getUSDTratio()'), evaluate('p.getUSDTratio()')]
  assert.deepEqual(values, [1.002, test.cache ? 1.002 : 1.012])
  assert.equal(httpCalls, 2)
  assert.equal(network, test.cache ? 1 : 2)
  return { scenario: test.scenario, source_ratios: values, http_calls: httpCalls, physical_reads: network }
})
const report = {
  source_pin: sha(input), normalized_strategy_pin: sha(normalized), original_cmc_url: route,
  controls: results, scopes: 'Original source VM with explicit host behavior fixtures. No order adapter or network exposed to the VM.'
}
fs.writeFileSync(outputFile, JSON.stringify(report, null, 2) + '\n')
console.log('Pinned source CMC fixtures passed: four failure paths stopped before spot reads, native fixed URL cache held one FX value, archived-response fixture could vary it.')

