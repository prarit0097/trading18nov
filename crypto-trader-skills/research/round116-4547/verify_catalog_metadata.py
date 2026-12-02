from hashlib import sha256
from pathlib import Path
import json

root = Path(__file__).resolve().parent
receipt_bytes = (root / 'tardis-daily-range-metadata.json').read_bytes()
assert sha256(receipt_bytes).hexdigest() == 'a07884e91d020c239d9792262fbb47e8406531492354c0bf7bbfd049b5d051d6'
rows = json.loads(receipt_bytes)
assert len(rows) == 24
assert all(row['status'] == 206 and row['body_bytes_read'] == 0 and row['content_length'] == '1' for row in rows)
assert all(row['content_range'] == f"bytes 0-0/{row['object_bytes']}" for row in rows)
lengths = {
    name: {row['symbol']: row['object_bytes'] for row in rows if row['format'] == name}
    for name in sorted({row['format'] for row in rows})
}
assert all(set(sizes) == {'AXSUSDT', 'KSMUSDT', 'ENSUSDT', 'PEOPLEUSDT'} for sizes in lengths.values())
totals = {name: sum(sizes.values()) for name, sizes in lengths.items()}
docs = {
    'csv_api': 'https://docs.tardis.dev/downloadable-csv-files/api',
    'data_types': 'https://docs.tardis.dev/downloadable-csv-files/data-types',
    'reconstruction': 'https://docs.tardis.dev/faq/order-books',
    'native_replay': 'https://docs.tardis.dev/api/http-api-reference',
    'binance_feed': 'https://docs.tardis.dev/historical-data-details/binance-futures',
}
report = {
    'strategy_id': 4547,
    'date_utc': '2022-06-01',
    'purpose': 'Metadata-only comparison of compressed normalized daily and native-slice order-book routes.',
    'response_count': len(rows),
    'range_receipts_sha256': sha256(receipt_bytes).hexdigest(),
    'archive_payload_bytes_read': sum(row['body_bytes_read'] for row in rows),
    'compressed_object_bytes_by_format_and_symbol': lengths,
    'four_symbol_format_totals_bytes': totals,
    'head_boundary': 'Tardis documents HTTP 404 for HEAD. One-byte Range GET returned HTTP 206 and the total size from object storage. Each response was closed without reading the body.',
    'normalized_incremental': 'UTC exchange and receipt clocks are integer microseconds. Group multi-level messages by local_timestamp, use file order, clear the book on a new snapshot batch, and apply absolute quantity with zero deleting the level. The provider supplies snapshots at day start and after reconnect and merges buffered updates into each snapshot.',
    'normalized_snapshot': 'Top-5 and top-25 snapshots are emitted whenever a tracked level changes. They show decimal price and amount, suppress crossed levels, cap depth, and omit native predecessor sequence.',
    'exactness_boundary': 'Decimal price and amount are documented as exchange-level values. Read them as decimals and check each venue tick and quantity grid. Metadata alone does not establish equality at specific decisions. Normalized CSV omits Binance U/u/pu fields and sub-microsecond receive timestamps.',
    'strict_fallback': 'Use the public first-day native stream with depth and depthSnapshot, and trade and bookTicker where needed. Fetch filtered gzip slices of one to ten contiguous minutes. Verify native identifiers across files and rebuild after reconnect using the native snapshot and its ordered buffer. Stream each compressed slice through the parser to bound storage.',
    'documentation': docs,
}
out = root / 'round116-4547-daily-native-archive-metadata.json'
payload = (json.dumps(report, indent=2) + '\n').encode()
out.write_bytes(payload)
print(sha256(payload).hexdigest(), totals)
