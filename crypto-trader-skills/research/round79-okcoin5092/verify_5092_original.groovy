import java.nio.file.Files
import java.security.MessageDigest
import java.util.zip.ZipFile
import groovy.json.JsonOutput
import groovy.json.JsonSlurper

String sha256(byte[] bytes) {
    MessageDigest.getInstance('SHA-256').digest(bytes).encodeHex().toString()
}

File root = args.size() ? new File(args[0]) : new File('.')
File upstream = new File(root,'author-upstream.groovy')
assert sha256(upstream.bytes) == 'c32e2e3b042d9d0a2ee0f92c93a74cd2394233ae5af669898d7a6c2b2c55ee30'
String source = upstream.getText('UTF-8')
assert source.contains('@Grab("org.oxerr:okcoin-client-rest:3.0.0")')
String marker = 'def updateOrderBook = '
int start = source.indexOf(marker) + marker.length()
int end = source.indexOf('\n        updateOrderBook()',start)
String closure = source.substring(start,end).trim()
assert closure.startsWith('{') && closure.endsWith('}')
assert source.indexOf('\n        updateOrderBook()') < source.indexOf('// main loop')

File jar = new File(root,'org-oxerr-sources.jar')
assert sha256(jar.bytes) == '48451011919b667f69909366fb11041ee7e17cc606231a72be0d296aca59e6f6'
new ZipFile(jar).withCloseable { zip ->
    def javaText = { String name ->
        def entry = zip.entries().find { it.name.endsWith('/' + name + '.java') }
        def data = zip.getInputStream(entry).withCloseable { it.bytes }
        if (name in ['OKCoin','OKCoinAdapters','OKCoinMarketDataService']) {
            assert data == new File(root,"original-client-${name}.java").bytes
        }
        new String(data,'UTF-8')
    }
    String adapter = javaText('OKCoinMarketDataService')
    assert adapter.contains('args.length > 0 ? ((Number) args[0]).intValue() : null')
    assert adapter.contains('getDepth(')
    String endpoint = javaText('OKCoin')
    assert endpoint.contains('@Path("/api/v1/")') && endpoint.contains('@Path("depth.do")')
    assert endpoint.contains('@QueryParam("size") Integer size')
    assert javaText('OKCoinExchange').contains('setSslUri("https://www.okcoin.cn")')
    String adapt = javaText('OKCoinAdapters')
    assert adapt.contains('Collections.reverse(asks)') && adapt.contains('return new OrderBook(null, asks, bids);')
}

File sampledDepth = new File(root,'original-client-depth.json')
assert sha256(sampledDepth.bytes) == '727ab4eb6c9dac7f7b31c65b09315ca71268f1924ae50a3e3e5804949b9678db'
def sample = new JsonSlurper().parse(sampledDepth)
assert sample.keySet() as Set == ['bids','asks'] as Set
assert sample.bids.size() == 7 && sample.asks.size()==5

def exercise = { Integer responseLevels ->
    def history = [(787.27G)] * 15
    def calls = []
    Binding binding = new Binding([prices:history])
    binding.market = new Expando(getOrderBook : { symbol, size ->
        calls << [symbol:symbol, size:size, response_levels_each_side:responseLevels]
        [bids:sample.bids.take(responseLevels).collect { [limitPrice:it[0]] },
         asks:sample.asks.reverse().take(responseLevels).collect { [limitPrice:it[0]] }]
    })
    def lifecycle = [calls:calls]
    try {
        def program = 'class CurrencyPair { static final String BTC_CNY = "BTC_CNY" }\n' + marker + closure + '\nupdateOrderBook()\n'
        new GroovyShell(binding).evaluate(program)
        lifecycle.failure = null
        lifecycle.last_weighted_price = binding.prices[-1].toPlainString()
    } catch (NullPointerException ex) {
        lifecycle.failure = ex.class.simpleName
        lifecycle.message = ex.message
    }
    lifecycle
}

def two = exercise(2)
def three = exercise(3)
assert two.calls == [[symbol:'BTC_CNY',size:2,response_levels_each_side:2]]
assert two.failure == 'NullPointerException' && two.message.contains('limitPrice')
assert three.calls == [[symbol:'BTC_CNY',size:2,response_levels_each_side:3]]
assert three.failure == null && new BigDecimal(three.last_weighted_price) == 787.347G

def out = [source_sha256:sha256(upstream.bytes),extracted_closure_sha256:sha256(closure.getBytes('UTF-8')),adapter_source_jar_sha256:sha256(jar.bytes),local_fixture_sha256:sha256(sampledDepth.bytes), runtime:GroovySystem.version, requested_url:'https://www.okcoin.cn/api/v1/depth.do?symbol=btc_cny&size=2', response_with_two_levels:two,response_with_three_levels:three]
File report = new File(root,'original_5092_groovy_diagnostic.json')
report.setText(JsonOutput.prettyPrint(JsonOutput.toJson(out)) + '\n','UTF-8')
println "Verified actual original Groovy closure and exact 3.0.0 client. Proof SHA-256 ${sha256(report.bytes)}"
