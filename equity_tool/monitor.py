import argparse
import json
import time
from datetime import datetime, timezone

import psutil

from equity_tool.config import METRICS_FILE



def read_latest_metrics(metrics_file=METRICS_FILE):
    try:
        with open(metrics_file, "r", encoding="utf-8") as file:
            lines = file.readlines()
    except FileNotFoundError:
        return None

    for line in reversed(lines):
        if line.strip():
            return json.loads(line)
    return None


def find_uvicorn_processes():
    processes = []
    for process in psutil.process_iter(["pid", "name", "cmdline"]):
        command = " ".join(process.info["cmdline"] or []).lower()
        if "uvicorn" in command:
            processes.append(process)
    return processes


def process_snapshot(process):
    with process.oneshot():
        memory = process.memory_info()
        cpu_times = process.cpu_times()
        return {
            "pid": process.pid,
            "name": process.name(),
            "cpu_percent": process.cpu_percent(interval=None),
            "rss_mb": round(memory.rss / (1024 * 1024), 2),
            "threads": process.num_threads(),
            "cpu_seconds": round(cpu_times.user + cpu_times.system, 2),
            "elapsed_seconds": round(time.time() - process.create_time(), 2),
        }


def format_metrics(metrics):
    if metrics is None:
        return "No processing metrics have been recorded."

    fields = [
        "timestamp",
        "status",
        "url_count",
        "document_count",
        "chunk_count",
        "scraping_seconds",
        "document_load_seconds",
        "document_split_seconds",
        "embedding_seconds",
        "vectorstore_save_seconds",
        "total_seconds",
        "error_type",
        "error_message",
    ]
    values = [
        f"{field}: {metrics[field]}"
        for field in fields
        if field in metrics
    ]
    return "\n".join(values)


def print_snapshot(metrics_file, pid=None):
    print(f"\n[{datetime.now(timezone.utc).isoformat()}]")
    print(format_metrics(read_latest_metrics(metrics_file)))

    if pid is not None:
        processes = [psutil.Process(pid)]
    else:
        processes = find_uvicorn_processes()

    if not processes:
        print("Uvicorn process: not found")
        return

    for process in processes:
        try:
            snapshot = process_snapshot(process)
        except psutil.NoSuchProcess:
            print(f"Process {process.pid}: exited")
            continue

        print(
            "Process "
            f"{snapshot['pid']} ({snapshot['name']}): "
            f"CPU {snapshot['cpu_percent']}%, "
            f"RSS {snapshot['rss_mb']} MB, "
            f"threads {snapshot['threads']}, "
            f"CPU time {snapshot['cpu_seconds']} s, "
            f"elapsed {snapshot['elapsed_seconds']} s"
        )


def main():
    parser = argparse.ArgumentParser(
        description="Monitor Equity Research Tool processing and resources."
    )
    parser.add_argument(
        "--metrics-file",
        default=METRICS_FILE,
        help="Path to metrics.jsonl.",
    )
    parser.add_argument(
        "--pid",
        type=int,
        help="Monitor a specific process ID instead of all Uvicorn processes.",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=5.0,
        help="Seconds between snapshots.",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Print one snapshot and exit.",
    )
    args = parser.parse_args()

    while True:
        print_snapshot(args.metrics_file, args.pid)
        if args.once:
            break
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
