import argparse
import calendar
import hashlib
import json
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPORT = 'nonpine-round61-luxor-hashprice-6175.json'
SIDECAR = 'luxor-hashprice-6175-evidence.json'
STATUS = 'Protocol history and rules needed'

SOURCES = {
    'jan': 'https://hashrateindex.com/blog/january-luxor-hashrate-derivatives-recap/',
    'manager': 'https://hashrateindex.com/blog/luxors-position-manager/',
    'upgrade': 'https://hashrateindex.com/blog/luxor-now-offers-6-month-forward-contracts-bullet-monthlies-daily-settlement-and-dynamic-margin/',
    'standard': 'https://hashrateindex.com/blog/luxor-launches-standardized-monthly-btc-denominated-hashprice-forwards/',
    'may_weekly': 'https://blog.derivatives.luxor.tech/content/files/2023/05/Weekly-Hashrate-Market-Update--01-May-23-.pdf#page=1',
    'may_roundup': 'https://hashrateindex.com/blog/hashrate-index-roundup-june-4-2023/',
    'dpo': 'https://luxor.tech/news/corporate-news/article/luxor-and-digital-power-optimization-execute-first-btc-denominated-hashprice-ndf',
    'contract_api': 'https://docs.luxor.tech/platform/api/derivatives/get-contract-details',
    'legal_disclosure': 'https://luxor.tech/mining/derivatives/disclosure',
    'bitmine': 'https://www.sec.gov/Archives/edgar/data/1829311/000168316825004278/bitmine_424b4.htm',
    'terms_2026': 'https://luxor.tech/mining/mining-pool/tos',
    'current_terms': 'https://docs.luxor.tech/platform/derivatives/luxor-contract-and-market-details/luxors-nondeliverable-bitcoin-hashrate-forward',
}

EXPECTED = {
    'jan': ['$63.00', '$62.00', 'December 30', 'December 27', '$70.69', '$7.69', 'cash or stablecoin'],
    'manager': ['daily average hashprice', 'daily Reference Hashprice', 'Expired Contract tab', 'Final Settlement Amount'],
    'upgrade': ['remaining Initial Margin is returned', '15-second prints', '10 Jul 2023'],
    'standard': ['December 19', 'commence on January 1st', '1, 2, and 3 month expiration periods'],
    'may_roundup': ['$82.23/PH/day', '$77.87/PH/day'],
    'dpo': ['first bitcoin-denominated hashprice non-deliverable forward', 'capture upside'],
    'bitmine': ['$706,833', '8.1576 bitcoins', 'remaining hashrate we were obligated to deliver'],
    'terms_2026': ['applicable ISDA documentation'],
}


class PlainTextParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def text(self):
        return ' '.join(' '.join(self.parts).split()).casefold()


def write_json(filename, document):
    (ROOT / filename).write_text(json.dumps(document, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def read_json(filename):
    return json.loads((ROOT / filename).read_text(encoding='utf-8'))


def gross_buy(executed_rate, benchmark_rate, year, month):
    return (Decimal(benchmark_rate) - Decimal(executed_rate)) * calendar.monthrange(year, month)[1]


def make_evidence():
    artifacts = {}
    for name in SOURCES:
        path = ROOT / f'{name}.source.html'
        if path.is_file():
            artifacts[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    probes = ROOT / 'public-source-probes.json'
    archive = {
        'may_weekly_available_snapshot': 'https://web.archive.org/web/20240229154516/https://blog.derivatives.luxor.tech/content/files/2023/05/Weekly-Hashrate-Market-Update--01-May-23-.pdf',
        'may_weekly_source_scope': 'May execution and April fixing only. The June 4 official roundup gives the May calendar mean without calling it the contract settlement.',
    }
    if probes.exists():
        source_probes = read_json(probes.name)
        for key in ('q2', 'may_weekly'):
            if key in source_probes:
                public = source_probes[key]
                archive[key] = {k: public[k] for k in ('url', 'status', 'sha256', 'bytes', 'pages', 'error', 'parse_error') if k in public}
                if key == 'q2' and public.get('pages'):
                    archive[key]['relevant_pages'] = sorted({hit['page'] for hit in public['hits']})
    weekly_pdf = ROOT / 'luxor-may-2023-weekly.archived.pdf'
    if weekly_pdf.is_file():
        artifacts[weekly_pdf.name] = hashlib.sha256(weekly_pdf.read_bytes()).hexdigest()
    january_trades = []
    for date, execution in [('2022-12-27', '62.00'), ('2022-12-30', '63.00')]:
        buyer_gross = gross_buy(execution, '70.69', 2023, 1)
        january_trades.append({
            'trade_date': date,
            'execution_time': None,
            'quoted_execution_rate': execution,
            'buyer_gross_per_ph_s_day': format(Decimal('70.69') - Decimal(execution), '.2f'),
            'seller_gross_per_ph_s_day': format(Decimal(execution) - Decimal('70.69'), '.2f'),
            'normalized_buyer_gross_usd': format(buyer_gross, '.2f'),
            'normalized_seller_gross_usd': format(-buyer_gross, '.2f'),
            'participant_daily_hashrate_ph_s': None,
            'participant_fee_usd': None,
            'participant_collateral': None,
            'participant_final_cashflow': None,
        })
    return {
        'strategy_id': 6175,
        'market': 'Luxor OTC USD-denominated monthly Bitcoin hashprice NDF',
        'sources': SOURCES,
        'local_primary_source_sha256': artifacts,
        'january_2023': {
            'term_date_start_inclusive': '2023-01-01',
            'term_date_end_exclusive': '2023-02-01',
            'calendar_days': calendar.monthrange(2023, 1)[1],
            'source_reported_final_fixing': '70.69',
            'rate_units': 'USD per PH/s per day',
            'rate_at_display_precision': True,
            'normalization_ph_s': 1,
            'trades': january_trades,
            'scope': 'Venue-reported execution cohorts and common January fixing. $7.69 gross buyer unit difference for the $63 cohort is printed by the venue. Cash amounts for hypothetical flat 1 PH/s scale the monthly rate difference across 31 days. No account-level cash was inferred.',
        },
        'may_2023': {
            'reported_last_trade_rate': '78.00',
            'trade_report_cutoff_utc': '2023-05-01T00:00:00Z',
            'trade_date': None,
            'published_may_calendar_index_mean': '82.23',
            'direct_named_contract_fixing': None,
            'normalized_buyer_gross_benchmark_difference_usd': format(gross_buy('78.00', '82.23', 2023, 5), '.2f'),
            'normalized_seller_gross_benchmark_difference_usd': format(-gross_buy('78.00', '82.23', 2023, 5), '.2f'),
            'prior_april_venue_reported_fixing': '77.87',
            'prior_april_calendar_index_mean': '77.87',
            'scope': 'May executed price and rounded month benchmark differ by $4.23 per PH/s-day. April agreement is a corroboration of the benchmark, with no direct named May fixing or participant payment in those two May sources.',
        },
        'dated_settlement': {
            'original_model': 'Initial margin at trade. Final P&L in cash or stablecoin and remaining initial margin returned at expiry. A daily average and daily mark data do not establish an interim cash disbursement.',
            'fixing_basis': 'The contemporaneous Position Manager averages daily Hashprice Index references across the contract. Month length uses the published January standardized term. An exact buyer or seller agreement and any rounding or collateral-specific clauses remain unavailable.',
            'daily_model_change_announcement': '2023-07-10',
            'later_model': 'Luxor announced daily 15-second observation averaging for settlements, dynamic daily margin release and a bullet-monthly change. Current advertised margin or cashflow assumptions were not applied to early 2023.',
        },
        'other_public_evidence': {
            'DPO': 'Named BTC-denominated execution and qualitative benefit on 2023-02-08. No exact executed rate, quantity, term, expiry fixing, fee or cashflow disclosed.',
            'BitMine': 'SEC prospectus reports $706,833 cash to discharge 8.1576 BTC gross referenced obligation less margin. This was a delivery obligation under a deliverable hashrate agreement, outside the NDF scope.',
            'authentication': 'The published expired-position fields can bind final amounts to a client position; trade confirmations and ISDA materials are in the authenticated account. No authenticated access was attempted.',
            'costs': 'No fee schedule or collateral receipts tied to the January and May executions were found in the public venue recaps, documents or filings checked. The Bitcoin network transaction fee is an index input. Dated platform, trading, financing or collateral cash flows require distinct evidence.',
        },
        'source_archive': archive,
        'remaining': [
            'Dated participant or anonymized execution confirmation linking actual side and daily size to one of the matched fills.',
            'Same contract final ledger or an attributable cleared cashflow, exact costs and collateral terms. Monthly day count and realized gross unit difference are already established for January.',
            'Verified trade-level portfolio series and sufficient dated marks to measure after-cost win rate and drawdown.',
        ],
    }


def build():
    evidence = make_evidence()
    write_json(SIDECAR, evidence)
    report = {
        'coverage': [[6175, STATUS, 'Luxor reports actual January USD NDF execution cohorts at $62 and $63 with its $70.69 final fixing and expiration cash settlement. The $63 cohort returned +$7.69 gross per PH/s-day to a buyer or -$7.69 to a seller. Trade-specific size, fee, collateral and credited final cashflows remain unverified. May $78 execution and $82.23 calendar index average remain a benchmark comparison.']],
        'results': [],
        'market': evidence['market'],
        'january_2023': evidence['january_2023'],
        'may_2023': evidence['may_2023'],
        'dated_settlement': evidence['dated_settlement'],
        'sources': SOURCES,
        'evidence_file': SIDECAR,
        'evidence_sha256': hashlib.sha256((ROOT / SIDECAR).read_bytes()).hexdigest(),
        'remaining': evidence['remaining'],
    }
    write_json(REPORT, report)


def verify(require_snapshots):
    evidence = read_json(SIDECAR)
    report = read_json(REPORT)
    assert report['coverage'][0][:2] == [6175, STATUS]
    assert report['results'] == []
    assert report['evidence_sha256'] == hashlib.sha256((ROOT / SIDECAR).read_bytes()).hexdigest()
    assert evidence['sources'] == report['sources'] == SOURCES
    assert evidence['january_2023'] == report['january_2023']
    assert evidence['may_2023'] == report['may_2023']
    assert evidence['dated_settlement'] == report['dated_settlement']
    assert calendar.monthrange(2023, 1)[1] == evidence['january_2023']['calendar_days'] == 31
    january = evidence['january_2023']['trades']
    for trade, (day, execution, gross) in zip(january, [('2022-12-27', '62.00', '269.39'), ('2022-12-30', '63.00', '238.39')], strict=True):
        assert trade['trade_date'] == day
        assert trade['quoted_execution_rate'] == execution
        assert trade['normalized_buyer_gross_usd'] == gross
        assert Decimal(trade['normalized_buyer_gross_usd']) == gross_buy(execution, '70.69', 2023, 1)
        assert Decimal(trade['normalized_seller_gross_usd']) == -Decimal(gross)
        assert all(trade[key] is None for key in ('participant_daily_hashrate_ph_s', 'participant_fee_usd', 'participant_collateral', 'participant_final_cashflow'))
    assert Decimal(evidence['may_2023']['normalized_seller_gross_benchmark_difference_usd']) == -gross_buy('78.00', '82.23', 2023, 5) == Decimal('-131.13')
    assert evidence['may_2023']['direct_named_contract_fixing'] is None
    assert evidence['dated_settlement']['daily_model_change_announcement'] == '2023-07-10'
    actual_snapshots = 0
    for name, expected in evidence['local_primary_source_sha256'].items():
        path = ROOT / name
        if not path.exists():
            assert not require_snapshots, f'Missing source snapshot {name}'
            continue
        actual_snapshots += 1
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected, name
        source_key = name.removesuffix('.source.html')
        if source_key in EXPECTED:
            parser = PlainTextParser()
            parser.feed(path.read_text(encoding='utf-8'))
            plain = parser.text()
            for term in EXPECTED[source_key]:
                assert term.casefold() in plain, (name, term)
    print(f'Verified two actual January entry cohorts, monthly fixing and normalized benchmark math, {actual_snapshots} primary snapshots, and pending net results')


def main():
    parser = argparse.ArgumentParser(description='Build and independently verify the Luxor BTC hashprice NDF evidence.')
    parser.add_argument('--build', action='store_true')
    parser.add_argument('--require-snapshots', action='store_true')
    args = parser.parse_args()
    if args.build:
        build()
    verify(args.require_snapshots)


if __name__ == '__main__':
    main()
