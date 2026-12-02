import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
SSE = "https://static.sse.com.cn/disclosure/listedinfo/announcement/c/"
SOURCES = {
    "sse-2020-09-05": SSE + "2020-09-05/600588_20200905_16.pdf",
    "sse-2020-09-26": SSE + "2020-09-26/600588_20200926_2.pdf",
    "sse-2021-04-24": SSE + "new/2021-04-24/600588_20210424_2.pdf",
    "sse-2021-07-22": SSE + "new/2021-07-22/600588_20210722_2_tTA72EFn.pdf",
    "sse-2021-09-04": SSE + "new/2021-09-04/600588_20210904_6_oRCzoa8L.pdf",
    "sina-2020-09-05": "https://vip.stock.finance.sina.com.cn/corp/view/vCB_AllBulletinDetail.php?id=6592796&stockid=600588",
    "sina-2021-04-24": "https://money.finance.sina.com.cn/corp/view/vCB_AllBulletinDetail.php?id=7111567&stockid=600588",
    "sina-pdf-2020-09-05": "https://file.finance.sina.com.cn/211.154.219.97:9494/MRGG/CNSESH_STOCK/2020/2020-9/2020-09-05/6592796.PDF",
    "sina-pdf-2021-04-24": "https://file.finance.sina.com.cn/211.154.219.97:9494/MRGG/CNSESH_STOCK/2021/2021-4/2021-04-24/7111567.PDF",
    "legal-report": "https://www.jiemian.com/article/4725154.html",
    "court-case-db": "https://rmfyalk.court.gov.cn/",
    "court-judgments-db": "https://wenshu.court.gov.cn/",
    "court-insolvency-db": "https://pccz.court.gov.cn/pcajxxw/index/xxwsy",
    "issuer-march-linked": "https://fcoin.zendesk.com/hc/zh-cn/articles/360044351974",
    "issuer-march-linked-capture-index": "https://archive.org/wayback/available?url=https%3A%2F%2Ffcoin.zendesk.com%2Fhc%2Fzh-cn%2Farticles%2F360044351974&timestamp=20200312",
    "issuer-march-recovery-republication": "https://www.odaily.news/zh-CN/newsflash/185231",
    "issuer-disclosure-capture": "https://web.archive.org/web/20201126211242id_/https://fnotice.zendesk.com/hc/zh-cn/articles/360044154214-FCoin-FMex%E6%95%B0%E6%8D%AE%E6%8A%AB%E9%9C%B2%E5%8F%8A%E9%87%8D%E5%90%AF%E8%BF%9B%E5%B1%95%E5%85%AC%E5%91%8A",
    "court-disclosure-announcement": "https://static.cninfo.com.cn/finalpage/2020-09-26/1208497480.PDF",
    "issuer-interview-2019-10-18": "https://www.xsgou.com/coin/2019/1018/165691.html",
}

def fetch(item):
    key, url = item
    try:
        response = requests.get(url, timeout=(8, 20), headers={"User-Agent": "Mozilla/5.0"})
    except requests.RequestException as exc:
        return key, {"url": url, "error_type": type(exc).__name__}
    body = response.content
    (ROOT / f"{key}.body").write_bytes(body)
    return key, {
        "url": url, "final_url": response.url, "status": response.status_code,
        "content_type": response.headers.get("Content-Type", ""),
        "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(),
        "pdf_signature": body.startswith(b"%PDF-"),
    }

def main():
    with ThreadPoolExecutor(max_workers=8) as pool:
        receipts = dict(pool.map(fetch, SOURCES.items()))
    (ROOT / "fmex-source-receipts.json").write_text(json.dumps(receipts, indent=2) + "\n", encoding="utf-8")
    for key, receipt in receipts.items():
        print(key, receipt.get("status", receipt.get("error_type")), receipt.get("bytes"), receipt.get("pdf_signature"))

if __name__ == "__main__":
    main()


