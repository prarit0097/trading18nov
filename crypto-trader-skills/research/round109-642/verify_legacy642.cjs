'use strict';
const fs = require('node:fs');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const {createHash} = require('node:crypto');

const hash = value => createHash('sha256').update(value).digest('hex');
const text = file => fs.readFileSync(file, 'utf8');
const pin = '89881d651795063dcd41ddeb2289c588cc115fe679cb98878bf0b8ba5d29d4df';
const source = text('642.md').match(/^\x60{3} javascript\r?\n([\s\S]*?)^\x60{3}/m)[1];
const normalize = source => source.split(/\r?\n/).map(line => line.trimEnd()).join('\n').trim();
assert.equal(hash(normalize(source)), pin);

const december = text('fmz-20191209-source.html');
const decoded = december.match(/<pre>([\s\S]*?)<\/pre>/)[1].replace(/&(#\d+|lt|gt|quot|amp|apos);/g, (_, entity) =>
  entity.startsWith('#') ? String.fromCodePoint(Number(entity.slice(1))) : ({lt:'<',gt:'>',quot:'"',amp:'&',apos:"'"})[entity]
);
assert.equal(hash(normalize(decoded)), pin);
assert.match(source, /BCH\/USDC, BCH\/USD/);
assert.doesNotMatch(source, /BCH_USDC/);
assert.doesNotMatch(source, /\/\*backtest\b/);
const group = label => source.match(new RegExp('var ' + label + '\\s*=\\s*(\\{[^}]+\\})'))[1];

const engines = [
  ['2019-10-18', 'acad022bdf5abd331f158aade61f9b7e7a0ea825'],
  ['2020-03-03', 'c7f44b96ec1ab800e2a61284169c7dbcae1ee5a9'],
].map(([day, commit]) => {
  const filename = 'fmz-engine-' + day.replaceAll('-', '') + '.js';
  const engine = text(filename);
  const exact = [
    engine.match(/function toNonExponential[^}]+}/)[0],
    ...['HttpQuery', '_C', '_CDelay', '_N'].map(name => engine.match(new RegExp('gApis\\.' + name + '=function[^}]+}'))[0]),
  ];
  let marketCalls = 0;
  let rests = 0;
  const disabled = new Proxy({}, { get() { marketCalls++; assert.fail('Market call attempted before parsing'); } });
  const scope = vm.createContext({ gApis:{ Sleep() { rests++; assert.fail('Unexpected retry'); } }, disabled },
    { codeGeneration:{strings:false, wasm:false} });
  vm.runInContext('var __cRetryDelay = 3000;\n' + exact.join(';\n') +
    '\nvar _C=gApis._C,_CDelay=gApis._CDelay,_N=gApis._N,HttpQuery=gApis.HttpQuery;\n' + source,
    scope, {timeout:1000});
  assert.equal(vm.runInContext('HttpQuery("https://api.coinmarketcap.com/v2/ticker/825/")', scope), 'dummy');
  let failure;
  try {
    vm.runInContext('var p=ExchangProcessor.createNew(disabled,disabled);p.init_obj();p.work();', scope, {timeout:1000});
  } catch (error) {
    failure = {name:error.name, message:error.message};
  }
  assert.equal(failure.name, 'SyntaxError');
  assert.equal(marketCalls, 0);
  assert.equal(rests, 0);

  const spotFormat = vm.runInContext('_N(0.498567, (' + group('num_n') + ').BCH_USDC)', scope);
  const existingFormat = vm.runInContext('_N(0.498567, (' + group('num_n') + ').BCH_USDT)', scope);
  const repriceConfig = vm.runInContext('(' + group('minestbuy') + ').BCH_USDC', scope);
  const quantityPassesMin = vm.runInContext('0.49 >= (' + group('minestbuy') + ').BCH_USDC', scope);
  assert.equal(spotFormat, 0.4985);
  assert.equal(existingFormat, 0.498);
  assert.equal(quantityPassesMin, false);
  assert.equal(repriceConfig, undefined);
  return {day,commit,filename,sha256:hash(fs.readFileSync(filename)), exact_functions_sha256:hash(exact.join(';\n')),
    httpQueryBody:'dummy',failure,marketCalls,rests,spotFormat,existingFormat,quantityPassesMin };
});
const spot = JSON.parse(text('tardis-okex-instruments.json')).datasets.symbols;
const futures = JSON.parse(text('tardis-okex-futures-instruments.json')).datasets.symbols;
const archive = [...['BCH-USDC','BCH-USDT'].map(id => spot.find(row => row.id===id)),
  ...['BCH-USD-191004','BCH-USD-191101','BCH-USD-200327','BCH-USD-200403'].map(id => futures.find(row => row.id===id))];
assert.equal(archive[0].availableSince,'2020-03-26T00:00:00.000Z');
assert.equal(archive[1].availableSince,'2019-03-30T00:00:00.000Z');
const arquivo = JSON.parse(text('arquivo-cmc.json'));
assert.equal(arquivo.estimated_nr_results,0);
assert.equal(arquivo.response_items.length,0);
const receipts = Object.fromEntries(['642.md','fmz-20191209-source.html','tardis-okex-instruments.json',
  'tardis-okex-futures-instruments.json','arquivo-cmc.json','commoncrawl-2019-35-cmc.json','guide-current.html'].map(
    name => [name,hash(fs.readFileSync(name))]
  ));
const report = {
  id:642,title:'Legacy CoinMarketCap and published BCH route',classification:'Pending',metrics:null,closed_replays:0,
  source_sha256:pin, receipts, engines, archive,
  source_urls:{
    published:'https://www.fmz.com/strategy/157269',
    dated:'https://web.archive.org/web/20191209132239id_/https://www.fmz.com/strategy/157269',
    contemporaneous_engine:'https://github.com/fmzquant/backtest_javascript/tree/acad022bdf5abd331f158aade61f9b7e7a0ea825',
    pre_retirement_engine:'https://github.com/fmzquant/backtest_javascript/tree/c7f44b96ec1ab800e2a61284169c7dbcae1ee5a9',
    spot_catalog:'https://api.tardis.dev/v1/exchanges/okex',
    futures_catalog:'https://api.tardis.dev/v1/exchanges/okex-futures',
    archived_single_ticker:'https://arquivo.pt/textsearch?versionHistory=api.coinmarketcap.com%2Fv2%2Fticker%2F825%2F&maxItems=50',
    legacy_endpoint:'https://api.coinmarketcap.com/v2/ticker/825/',
    author_guide:'https://www.pcclean.io/7w0e'
  },
  findings:[
    'Unchanged work method reproduced two contemporaneous FMZ local host implementations with exact extracted HttpQuery, _C, _CDelay and _N bodies. Both stop on parsing the truthy dummy string before any market call. The extraction does not run the full simulation engine or establish the behavior of a historical production bot.',
    'The published BCH/USDC spot example applies USDT/USD without using the detected quote currency. Its absent BCH_USDC precision falls back to four digits in these two dated local engines. A missing BCH_USDC minimum-quantity key disables either remaining-quantity reprice comparison. The explicitly configured BCH_USDT precision is three quantity digits.',
    'The observed public Tardis BCH/USDC coverage starts 21 days after the stated legacy CMC endpoint retirement. This is archive coverage and does not establish exchange listing date. The BCH-USDT archive already existed, but this bound does not supply the repeated author-time legacy CMC inputs.',
    'The exact endpoint had zero Arquivo.pt search results. One Common Crawl index query returned 502 and gives no coverage conclusion. The external guide returns 404. The new December publisher snapshot has identical normalized source and no embedded backtest block.'
  ],
  required:'Repeated timestamped single-token legacy CoinMarketCap responses linked to eligible source time, historically matching market and positions with executable order/cost evidence, and a paired unwind or exact attributable settlement.'
};
fs.writeFileSync('round109-642-native-host-boundary.json', JSON.stringify(report,null,2)+'\n');
