"""离线汇总一次导航的启动请求。只输出固定字段，避免回显 HAR 内的私密数据。"""

import argparse
import json
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import SplitResult, urlsplit


class InvalidSample(Exception):
    """只允许填入固定的诊断文字，禁止插入 HAR 内容或文件名。"""


class PrivateParser(argparse.ArgumentParser):
    def error(self, message):
        """参数错误也可能含有文件名或 URL，统一隐藏。"""
        super().error("Invalid arguments. See --help.")


def select_page(log, page_id):
    """仅允许选定一个页面，避免将未归属的请求误算到任意页面。"""
    entries = log["entries"]
    refs = {entry.get("pageref") for entry in entries}
    pages = [page["id"] for page in log.get("pages", [])]
    if len(pages) != len(set(pages)) or (None in refs and len(refs) > 1):
        raise InvalidSample("Ambiguous page references. Export one navigation.")
    if page_id is None:
        if len((refs - {None}) | set(pages)) > 1:
            raise InvalidSample("Multiple pages. Select one with --page-id.")
        return entries
    if page_id not in refs:
        raise InvalidSample("No matching pageref. Check --page-id.")
    return [entry for entry in entries if entry.get("pageref") == page_id]


def resource_type(entry):
    """优先使用浏览器分类，避免把返回 JS 或图片的 fetch 当成静态加载。"""
    kind = entry.get("_resourceType", "").lower()
    if kind:
        return kind
    mime = entry["response"].get("content", {}).get("mimeType", "")
    mime = mime.partition(";")[0].strip().lower()
    if mime == "text/html":
        return "document"
    if mime == "text/css":
        return "stylesheet"
    if mime in {"text/javascript", "application/javascript", "application/ecmascript"}:
        return "script"
    if mime.startswith(("image/", "font/")):
        return mime.partition("/")[0]
    return "unclassified"


def start_time(entry):
    """带时区时间戳跨偏移量比较，拒绝猜测本地时区。"""
    stamp = entry["startedDateTime"]
    if stamp.endswith("Z"):
        stamp = stamp[:-1] + "+00:00"
    instant = datetime.fromisoformat(stamp)
    if instant.tzinfo is None:
        raise InvalidSample("A timestamp has no timezone.")
    return instant


def outcome(entry):
    """只认可显式取消信号。状态码零本身不足以解释失败原因。"""
    response = entry["response"]
    error = response.get("_error") or entry.get("_error") or ""
    if (
        entry.get("_cancelled") is True
        or entry.get("_canceled") is True
        or error.upper() in {"NET::ERR_ABORTED", "ERR_ABORTED", "CANCELED", "CANCELLED"}
    ):
        return "cancelled"
    status = response.get("status", 0)
    if error or status >= 400:
        return "failed"
    if status < 100:
        return "unknown"
    return "responded"


@dataclass(frozen=True)
class Record:
    """仅供内存筛选，不直接序列化请求或原始记录。"""

    start: datetime
    kind: str
    url: SplitResult
    method: str
    entry: dict


def collect_requests(entries):
    """筛掉预检和本地资源，保留开发环境导致采样干扰的线索。"""
    rows = []
    warnings = set()
    for entry in entries:
        request = entry["request"]
        url = urlsplit(request["url"])
        if url.scheme not in {"http", "https", "ws", "wss"}:
            continue
        method = request["method"].upper()
        kind = resource_type(entry)
        if method == "OPTIONS" or kind == "preflight":
            continue
        if not method or not url.hostname:
            raise InvalidSample("Missing request method or host.")
        if not entry.get("_resourceType"):
            warnings.add("mime_fallback")
        if url.path.endswith(("/@vite/client", "/@react-refresh", ".hot-update.js")):
            warnings.add("dev_client_or_hmr")
        if any(part.startswith("t=") for part in url.query.split("&")):
            warnings.add("possible_timestamp_reload")
        rows.append(Record(start_time(entry), kind, url, method, entry))
    return rows, warnings


def summarize(log, marker, page_id=None):
    """以首次发起为界，保留重试，绝不把加载完成时间当成业务可用时间。"""
    if not marker.startswith("/") or "?" in marker or "#" in marker:
        raise InvalidSample("Use an exact path without a query or fragment.")

    rows, warnings = collect_requests(select_page(log, page_id))
    documents = [row for row in rows if row.kind == "document"]
    if len(documents) != 1:
        raise InvalidSample("Need exactly one document. Isolate redirects or frames.")
    document_time = documents[0].start
    status = documents[0].entry["response"]["status"]
    usable = status == 304 or (200 <= status < 300 and status not in (204, 205))
    if not usable or outcome(documents[0].entry) != "responded":
        raise InvalidSample("Document has no usable HTTP response.")

    attempts = [
        row
        for row in rows
        if row.start >= document_time and row.kind != "document" and row.url.path == marker
    ]
    if not attempts:
        raise InvalidSample("No marker request at or after the document.")
    targets = {(row.url.scheme, row.url.netloc, row.method) for row in attempts}
    if len(targets) != 1:
        raise InvalidSample("Marker matches multiple origins or methods.")
    first = min(row.start for row in attempts)
    outcomes = Counter(outcome(row.entry) for row in attempts)

    counts = Counter()
    known_bytes = 0
    missing = 0
    for row in rows:
        if not document_time <= row.start < first:
            continue
        if row.kind not in {"script", "stylesheet", "image", "font"}:
            continue
        counts[row.kind] += 1
        # 只累计导出器记录的整笔传输量。正文大小、解压大小都不能补缺。
        size = row.entry["response"].get("_transferSize")
        if type(size) is int and size >= 0:
            known_bytes += size
        else:
            missing += 1
        if outcome(row.entry) != "responded":
            warnings.add("static_error_or_unknown")
    if missing:
        warnings.add("partial_transfer_bytes")
    return {
        "document_to_marker_ms": round((first - document_time).total_seconds() * 1000, 3),
        "static": {
            "count": sum(counts.values()),
            "by_type": dict(counts),
            "transfer_bytes": known_bytes,
            "missing_transfer_count": missing,
        },
        "marker": {
            "attempts": len(attempts),
            "cancelled": outcomes["cancelled"],
            "failed": outcomes["failed"],
            "unknown": outcomes["unknown"],
            "responded": outcomes["responded"],
        },
        "warnings": sorted(warnings),
    }


def main():
    """输入文件只读，失败时不输出原异常、路径或原始行。"""
    parser = PrivateParser(
        description="Summarize one HAR navigation offline without printing URLs.",
        allow_abbrev=False,
    )
    parser.add_argument("file", metavar="FILE", type=Path)
    parser.add_argument("--marker", required=True, help="Exact URL path, e.g. /api/ready")
    parser.add_argument("--page-id", help="Select one HAR pageref")
    args = parser.parse_args()
    try:
        with args.file.open(encoding="utf-8-sig") as source:
            result = summarize(json.load(source)["log"], args.marker, args.page_id)
    except InvalidSample as error:
        parser.exit(2, f"{error}\n")
    except (
        OSError,
        ValueError,
        LookupError,
        TypeError,
        AttributeError,
        OverflowError,
        RecursionError,
    ):
        parser.exit(2, "Cannot read HAR or invalid HAR fields.\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    sys.exit(main())
