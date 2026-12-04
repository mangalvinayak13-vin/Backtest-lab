import csv
import sys
from collections import Counter
from pathlib import Path


# count which asset and period each return win over holding came from, and print the totals
def main() -> int:
    wins: Counter[str] = Counter()
    total: Counter[str] = Counter()
    with Path(sys.argv[1]).open(encoding="utf-8") as file:
        for row in csv.DictReader(file):
            if row["status"] != "ok":
                continue
            key = f"{row['asset']} {row['period']}"
            total[key] += 1
            if float(row["totalReturn"]) > float(row["holdReturn"]):
                wins[key] += 1
    for key in sorted(total):
        sys.stdout.write(f"{key:24s} {wins[key]:3d} of {total[key]} strategies beat holding\n")
    return 0


sys.exit(main())
