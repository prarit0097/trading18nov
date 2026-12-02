from datetime import UTC, datetime
from pathlib import Path
import sys

sys.dont_write_bytecode = True
import verify_4629_auto as replay

replay.QUOTES = Path(__file__).resolve().parent / "extended-quotes"
replay.prior.MANIFEST_SHA = "d57932b126418588688b99d3bbc990e21f103c7e74272c398e72e5ab8b3254cb"
replay.prior.STOP = int(datetime(2021, 11, 1, 2, tzinfo=UTC).timestamp()) * 1_000_000
replay.main()

