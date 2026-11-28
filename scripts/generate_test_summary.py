"""Parse JUnit XML test output and generate a Markdown summary for GitHub Actions."""

from __future__ import annotations

import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def generate_summary(xml_path: Path, output_file: Path | None = None) -> None:
    if not xml_path.is_file():
        print(f"Test report file not found: {xml_path}", file=sys.stderr)
        return

    try:
        tree = ET.parse(xml_path)
        root = tree.getroot()
    except Exception as exc:
        print(f"Error parsing XML report: {exc}", file=sys.stderr)
        return

    # Handle both <testsuites> and single <testsuite> root elements
    if root.tag == "testsuite":
        suites = [root]
    else:
        suites = root.findall("testsuite")

    total_tests = sum(int(s.attrib.get("tests", 0)) for s in suites)
    total_failures = sum(int(s.attrib.get("failures", 0)) for s in suites)
    total_errors = sum(int(s.attrib.get("errors", 0)) for s in suites)
    total_skipped = sum(int(s.attrib.get("skipped", 0)) for s in suites)
    total_time = sum(float(s.attrib.get("time", 0.0)) for s in suites)
    total_passed = total_tests - total_failures - total_errors - total_skipped

    status_icon = "PASS" if (total_failures == 0 and total_errors == 0) else "FAIL"
    status_emoji = "✅" if status_icon == "PASS" else "❌"

    lines = [
        f"## {status_emoji} Automated Test Results Summary",
        "",
        "| Metric | Count |",
        "| :--- | :--- |",
        f"| **Total Tests** | {total_tests} |",
        f"| **Passed** | {total_passed} ✅ |",
        f"| **Failed** | {total_failures} ❌ |",
        f"| **Errors** | {total_errors} ⚠️ |",
        f"| **Skipped** | {total_skipped} ⏸️ |",
        f"| **Duration** | {total_time:.2f}s |",
        "",
        "### Test Suite Breakdown",
        "",
        "| Test Suite | Tests | Passed | Failed | Errors | Time |",
        "| :--- | :---: | :---: | :---: | :---: | :---: |",
    ]

    for s in suites:
        name = s.attrib.get("name", "unnamed")
        tests = int(s.attrib.get("tests", 0))
        failures = int(s.attrib.get("failures", 0))
        errors = int(s.attrib.get("errors", 0))
        skipped = int(s.attrib.get("skipped", 0))
        time = float(s.attrib.get("time", 0.0))
        passed = tests - failures - errors - skipped
        suite_status = "✅" if (failures == 0 and errors == 0) else "❌"
        lines.append(f"| {suite_status} `{name}` | {tests} | {passed} | {failures} | {errors} | {time:.2f}s |")

    # If there are failures, list them with messages
    failed_cases = []
    for s in suites:
        for case in s.findall("testcase"):
            failure = case.find("failure")
            error = case.find("error")
            if failure is not None or error is not None:
                classname = case.attrib.get("classname", "")
                casename = case.attrib.get("name", "")
                elem = failure if failure is not None else error
                msg = elem.attrib.get("message", "No message provided")
                failed_cases.append(f"- **`{classname}.{casename}`**: {msg}")

    if failed_cases:
        lines.extend(["", "### ❌ Failure Details", ""] + failed_cases)

    summary_text = "\n".join(lines) + "\n"

    # Write to GitHub Step Summary if available, or print to stdout
    target = output_file or (
        Path(os.environ["GITHUB_STEP_SUMMARY"]) if "GITHUB_STEP_SUMMARY" in os.environ else None
    )
    if target:
        with open(target, "a", encoding="utf-8") as handle:
            handle.write(summary_text)
        print(f"Summary written to {target}")
    else:
        print(summary_text)


if __name__ == "__main__":
    report_file = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("reports/test-results.xml")
    generate_summary(report_file)

