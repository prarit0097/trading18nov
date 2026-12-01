# FMZ #5092 OKCoin BTC/CNY

The original Groovy client requests two order-book levels and reads the third level during startup. A two-level response fails. The separately published FMZ port guards the depth count and polls at a lower-bound interval of 10.28 seconds for balanced inventory. Exact synchronized historical books and financing evidence remain missing.

Stage the pinned public inputs with `python collect_5092_verifier_inputs.py <scratch>`. Run `node verify_5092_port.cjs <scratch>` and `java -cp "groovy-3.0.24.jar;groovy-json-3.0.24.jar" groovy.ui.GroovyMain verify_5092_original.groovy <scratch>` on Windows. The classpath separator is a colon on Unix. [Evidence and input digests](../fmz-native-round79-5092-okcoin-polling-scope.json)
