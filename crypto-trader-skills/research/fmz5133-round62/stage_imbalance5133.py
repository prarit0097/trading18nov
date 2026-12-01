"""Bind the unchanged imbalance strategy and its documented spot template."""

import json
import sys
from hashlib import file_digest, sha256
from pathlib import Path

ROOT = Path(__file__).parent


def sha(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def main(original_tape_job):
    source_doc = ROOT / "5133.md"
    source = (
        source_doc.read_bytes()
        .decode()
        .split("``` javascript\n", 1)[1]
        .split("\n```", 1)[0]
    )
    html = ROOT / "author-5133.html"
    encoded, _ = json.JSONDecoder().raw_decode(
        html.read_text(encoding="utf8").split(".streamController.enqueue(", 1)[1]
    )
    parts = json.loads(encoded)
    assert source in parts
    schema = next(
        json.loads(x)
        for x in parts
        if isinstance(x, str) and x.startswith('[["DepthLevel",')
    )
    params = {x[0]: x[3] for x in schema}
    assert params == {
        "DepthLevel": 5,
        "EnterPeriod": 2,
        "CalcInterval": 10,
        "DiffRatio": 2.1,
        "PositionRatio": 0.8,
        "StopProfit": 0.02,
        "StopLoss": 0.01,
        "Interval": 1,
    }
    archive = json.loads(Path(original_tape_job).read_bytes())["market"]
    tape = ROOT / archive["file"]
    assert sha(tape) == archive["sha256"]
    template = ROOT / "fmz-public-spot-template.js"
    work = {
        "source": source,
        "source_sha256": sha256(source.encode()).hexdigest(),
        "document_sha256": sha(source_doc),
        "publisher_sha256": sha(html),
        "publisher_parameters": params,
        "market": archive,
        "template_url": "https://www.fmz.com/bbs-topic/483",
        "template_sha256": sha(template),
        "template_config": {
            "OpMode": 0,
            "SlidePrice": 0.01,
            "MaxAmount": 1,
            "MaxSpace": 0,
            "RetryDelay": 1000,
        },
        "account": {
            "cash": 20000,
            "base": 0.1,
            "min_quantity": 0.00025,
            "lot": 0.00001,
            "fee_rate": 0.001,
        },
    }
    (ROOT / "imbalance5133-job.json").write_text(
        json.dumps(work, ensure_ascii=False) + "\n", encoding="utf8", newline="\n"
    )


if __name__ == "__main__":
    main(sys.argv[1])
