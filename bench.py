import argparse
import re
import sys
import time
from typing import List, Dict, Any
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed

'''ПРИМЕРЫ ИСПОЛЬЗОВАНИЯ'''
# python bench.py -F hosts.txt -C 10 -O output.txt
# python bench.py -H https://ya.ru,https://google.com -C 5
# Регулярное выражение для проверки URL
URL_REGEX = re.compile(
    r'^https?://'
    r'(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+[A-Z]{2,6}\.?|'
    r'localhost|'
    r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})'
    r'(?::\d+)?'
    r'(?:/?|[/?]\S+)$', re.IGNORECASE
)


def is_valid_url(url: str) -> bool:
    return re.match(URL_REGEX, url) is not None


def fetch(host: str) -> Dict[str, Any]:
    start = time.time()
    try:
        response = requests.get(host, timeout=10)
        elapsed = time.time() - start
        if 400 <= response.status_code < 600:
            return {"status": "failed", "elapsed": elapsed}
        else:
            return {"status": "success", "elapsed": elapsed}
    except requests.RequestException:
        elapsed = time.time() - start
        return {"status": "error", "elapsed": elapsed}


def run_benchmark(hosts: List[str], count: int) -> Dict[str, Dict]:
    results = {host: {"success": 0, "failed": 0, "errors": 0, "times": []} for host in hosts}

    with ThreadPoolExecutor(max_workers=10) as executor:
        future_to_host = {
            executor.submit(fetch, host): host
            for host in hosts for _ in range(count)
        }

        for future in as_completed(future_to_host):
            host = future_to_host[future]
            try:
                result = future.result()
                status = result["status"]
                elapsed = result["elapsed"]

                if status == "success":
                    results[host]["success"] += 1
                    results[host]["times"].append(elapsed)
                elif status == "failed":
                    results[host]["failed"] += 1
                elif status == "error":
                    results[host]["errors"] += 1
            except Exception as e:
                print(f"Unexpected error during request to {host}: {e}", file=sys.stderr)
                results[host]["errors"] += 1

    # Вычисляем Min/Max/Avg
    for host, data in results.items():
        times = data["times"]
        if times:
            data["min"] = min(times)
            data["max"] = max(times)
            data["avg"] = sum(times) / len(times)
        else:
            data["min"] = data["max"] = data["avg"] = 0.0

    return results


def format_output(results: Dict[str, Dict]) -> str:
    output_lines = []
    for host, stats in results.items():
        output_lines.append(f"Host: {host}")
        output_lines.append(f"Success: {stats['success']}")
        output_lines.append(f"Failed: {stats['failed']}")
        output_lines.append(f"Errors: {stats['errors']}")
        if stats["times"]:
            output_lines.append(f"Min: {stats['min']:.3f}s")
            output_lines.append(f"Max: {stats['max']:.3f}s")
            output_lines.append(f"Avg: {stats['avg']:.3f}s")
        else:
            output_lines.append("Min: N/A")
            output_lines.append("Max: N/A")
            output_lines.append("Avg: N/A")
        output_lines.append("-" * 40)
    return "\n".join(output_lines)


def main():
    parser = argparse.ArgumentParser(description="HTTP benchmark tool")
    group = parser.add_mutually_exclusive_group(required=True)
    """КЛЮЧИ ДЛЯ ПОЛЬЗОВАНИЯ ПРОГРАММОЙ"""
    group.add_argument("-H", "--hosts", type=str,
                       help="Comma-separated list of hosts (e.g., https://ya.ru,https://google.com)")
    group.add_argument("-F", "--file", type=str, help="Path to file with one host per line")
    parser.add_argument("-C", "--count", type=int, default=1, help="Number of requests per host (default: 1)")
    parser.add_argument("-O", "--output", type=str, help="Output file path (default: stdout)")

    args = parser.parse_args()

    # Валидация count
    if args.count < 1:
        print("Error: --count must be a positive integer.", file=sys.stderr)
        sys.exit(1)

    # Получаем список хостов
    if args.hosts:
        hosts = [h.strip() for h in args.hosts.split(",")]
    else:
        try:
            with open(args.file, "r", encoding="utf-8") as f:
                hosts = [line.strip() for line in f if line.strip()]
        except FileNotFoundError:
            print(f"Error: File '{args.file}' not found.", file=sys.stderr)
            sys.exit(1)
        except Exception as e:
            print(f"Error reading file '{args.file}': {e}", file=sys.stderr)
            sys.exit(1)

    # Валидация URL
    invalid_hosts = [h for h in hosts if not is_valid_url(h)]
    if invalid_hosts:
        print("Error: Invalid URLs detected:", file=sys.stderr)
        for h in invalid_hosts:
            print(f"  - {h}", file=sys.stderr)
        sys.exit(1)

    # Запуск бенчмарка
    try:
        results = run_benchmark(hosts, args.count)
        output_text = format_output(results)
    except KeyboardInterrupt:
        print("\nInterrupted by user.", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Unexpected error: {e}", file=sys.stderr)
        sys.exit(1)

    # Вывод результата
    if args.output:
        try:
            with open(args.output, "w", encoding="utf-8") as f:
                f.write(output_text)
        except Exception as e:
            print(f"Error writing to output file '{args.output}': {e}", file=sys.stderr)
            sys.exit(1)
    else:
        print(output_text)


if __name__ == "__main__":
    main()
