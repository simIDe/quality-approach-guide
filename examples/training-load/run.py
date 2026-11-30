"""Single entry point: data, pipeline, checks, report.

From the repository root: uv run python examples/training-load/run.py
The report is written to output/report.md and printed. Options: --help.
"""
import argparse
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from checks import run_checks
from generate import END_DATE, first_monday, generate_sessions, write_csv
from pipeline import load, transform

FOLDER = Path(__file__).resolve().parent  # paths do not depend on the current directory


def build_report(checks, connection):
    lines = ["# Weekly training load", "",
             f"Sessions from {first_monday()} to {END_DATE}. Synthetic data, fictional athletes.",
             "Load = perceived exertion (0 to 10) × duration in minutes, in arbitrary units (AU).",
             "", "## Quality checks", "",
             "| Dimension | Rule | Result | Handling |", "| --- | --- | --- | --- |"]
    for c in checks:
        result = "pass" if c.ok else f"{len(c.anomalies)} anomaly(ies)"
        handling = "nothing to handle" if c.ok else c.handling
        lines.append(f"| {c.dimension} | {c.rule} | {result} | {handling} |")
    lines += ["", "## Anomalies found", ""]
    lines += [f"- {c.dimension}: {a}" for c in checks for a in c.anomalies]
    lines += ["", "## Load per athlete per week", "",
              "| Athlete | Week of | Sessions | Minutes | Load (AU) |",
              "| --- | --- | --- | --- | --- |"]
    for athlete, week, n, minutes, load_au in connection.execute("SELECT * FROM weekly_load"):
        lines.append(f"| {athlete} | {week} | {n} | {minutes:.0f} | {load_au:.0f} |")
    return "\n".join(lines) + "\n"


def execute(folder=FOLDER):
    """Chain the four steps; return the report path, its text and the checks."""
    csv_path = write_csv(generate_sessions(), folder / "data" / "sessions.csv")
    database = folder / "output" / "training_load.sqlite"  # open it to explore the tables
    database.parent.mkdir(parents=True, exist_ok=True)
    database.unlink(missing_ok=True)
    with closing(sqlite3.connect(database)) as connection:
        load(csv_path, connection)
        checks = run_checks(connection, END_DATE)
        transform(connection)
        text = build_report(checks, connection)
    path = folder / "output" / "report.md"
    path.write_text(text, encoding="utf-8")
    return path, text, checks


def run(folder=FOLDER):
    """Chain the four steps and return the path of the report."""
    return execute(folder)[0]


def main(argv=None, folder=FOLDER):
    """Command line: the report goes to standard output, messages to standard error."""
    parser = argparse.ArgumentParser(description="Weekly training load: generate the data, "
                                     "check it, compute the weekly table, write the report.")
    parser.add_argument("-q", "--quiet", action="store_true",
                        help="write the report file without printing it")
    parser.add_argument("--strict", action="store_true",
                        help="exit with code 1 if a check finds an anomaly")
    args = parser.parse_args(argv)
    path, text, checks = execute(folder)
    if not args.quiet:
        print(text, end="")  # the result: can be piped or redirected
    failed = [c.dimension for c in checks if not c.ok]
    summary = f"{len(checks) - len(failed)} passed, {len(failed)} with anomalies"
    print(f"Checks: {summary}. Report written: {path}", file=sys.stderr)
    return 1 if args.strict and failed else 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):  # same characters when redirected on Windows
        stream.reconfigure(encoding="utf-8")
    sys.exit(main())
