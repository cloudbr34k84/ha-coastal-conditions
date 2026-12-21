"""Fail unless every integration Python file has unrounded full coverage."""

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def main():
    report_path, junit_path = map(Path, sys.argv[1:])
    report = json.loads(report_path.read_text())
    root = Path("custom_components/ha_coastal_conditions").resolve()
    expected = set(root.rglob("*.py"))
    recorded = {Path(path).resolve(): data for path, data in report["files"].items()}
    errors = []
    if not expected:
        errors.append("No integration files discovered.")
    if not report["meta"]["branch_coverage"]:
        errors.append("Branch coverage not enabled.")
    for path in sorted(expected):
        if path not in recorded:
            errors.append(f"{path.name}: no coverage data")
            continue
        data = recorded[path]
        summary = data["summary"]
        if (summary["covered_lines"] != summary["num_statements"]
                or summary["covered_branches"] != summary["num_branches"]
                or data.get("excluded_lines")):
            errors.append(
                f"{path.name}: missing lines {data['missing_lines']}, "
                f"missing branches {data['missing_branches']}, "
                f"excluded lines {data.get('excluded_lines', [])}"
            )
        print(f"{path.name}: {summary['covered_lines']}/{summary['num_statements']} lines, "
              f"{summary['covered_branches']}/{summary['num_branches']} branches")
    junit = ET.parse(junit_path)
    cases = junit.findall(".//testcase")
    if not cases or junit.findall(".//skipped"):
        errors.append("No collected tests, or skipped/expected-failure tests present.")
    if junit.findall(".//failure") or junit.findall(".//error"):
        errors.append("Test failures or errors present.")
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"PASS: {len(expected)} modules, {len(cases)} tests, "
          "100% lines and branches, no skips or failures.")


if __name__ == "__main__":
    main()
