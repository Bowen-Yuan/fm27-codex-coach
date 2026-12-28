"""Print a spreadsheet-friendly match log from the active save, with no player records."""

import argparse
import csv
from datetime import date
import sys

from coach_bridge import Game


def safe_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def export(rows, start, end, stream):
    fields = ["date", "competition", "venue", "opponent", "formation", "goalsFor", "goalsAgainst",
              "expectedGoalsFor", "expectedGoalsAgainst", "shotsFor", "shotsAgainst",
              "shotsOnTargetFor", "shotsOnTargetAgainst", "possession"]
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow([*fields, "xGPerShot"])
    for row in rows:
        if not start <= date.fromisoformat(row["date"]) <= end:
            continue
        shots = row.get("shotsFor")
        xg = row.get("expectedGoalsFor")
        per_shot = round(xg / shots, 3) if shots and xg is not None else None
        writer.writerow([*[safe_cell(row.get(k)) for k in fields], per_shot])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("start", type=date.fromisoformat)
    parser.add_argument("end", type=date.fromisoformat)
    parser.add_argument("--friendlies", action="store_true")
    args = parser.parse_args()
    if args.end < args.start:
        parser.error("End must be on or after start")
    game = Game()
    try:
        result = game.call("get_matches", {"includeFriendlies": args.friendlies})
        sys.stdout.reconfigure(encoding="utf-8")
        export(result["played"], args.start, args.end, sys.stdout)
    finally:
        game.close()


if __name__ == "__main__":
    main()
