# Dated FMZ Python host check

The local FMZ Python module on October 13, 2021 imports Python json and its own example uses a wildcard import. Its Go wrapper calls IO with every supplied raw argument. IO accepts just two arguments after self. The unchanged strategy passes four through that wrapper, so the local backtest interface fails at argument binding. The production adapter and original account are still pending. [FMZ revision](https://github.com/fmzquant/backtest_python/commit/2cee715cd7ffd31ab9ebf77ba88132e96cb7bfc1)

Save the pinned Markdown referenced in the [Round 110 reproduction steps](../round110-4629/reproduce4629.md). Run verify_4629_local_python.py with --scratch, --source, --out and --fetch. The check downloads pinned public sources and reads their syntax trees. It does not import the engine.
