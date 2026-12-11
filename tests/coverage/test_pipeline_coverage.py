"""Coverage gates must fail closed on weak or incomplete reports."""

import pytest

from scripts.check_pipeline_coverage import SCOPES, summarize


def report(lines):
    return {
        "files": {
            required: {"summary": {"covered_lines": covered, "missing_lines": missed}, "functions": {}}
            for (_, required), (covered, missed) in zip(SCOPES.values(), lines)
        }
    }


def test_each_scope_must_independently_meet_threshold():
    strong = report([(7, 3)] * 4)
    assert summarize(strong)["passes"] is True
    weak = report([(7, 3), (6, 4), (7, 3), (7, 3)])
    result = summarize(weak)
    assert result["passes"] is False
    assert result["scopes"]["preparation"]["line_coverage_percent"] == 60


def test_missing_scope_cannot_be_hidden_by_other_coverage():
    with pytest.raises(ValueError, match="ml-workflow/component_runner.py"):
        summarize(report([(9, 1)] * 3))
