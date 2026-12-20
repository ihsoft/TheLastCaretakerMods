"""Run in Unreal's Python interpreter against the disposable project's Tests."""

import io
import json
from pathlib import Path
import sys
import traceback
import unittest


class _Result(unittest.TextTestResult):
    # testsRun includes skipped cases. A suite must actually exercise something.
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.checks = []

    def addSuccess(self, test):
        self.checks.append(test.id())
        super().addSuccess(test)


def run_suite(directory: Path) -> dict:
    suite = unittest.TestLoader().discover(str(directory), pattern="test_*.py")
    output = io.StringIO()
    result = unittest.TextTestRunner(stream=output, verbosity=0, resultclass=_Result).run(suite)
    report = dict(status="passed", checks=result.checks)
    if result.skipped:
        report["skipped"] = {test.id(): reason for test, reason in result.skipped}
    if not result.wasSuccessful():
        report.update(status="failed", output=output.getvalue())
    elif not result.checks:
        report.update(status="failed", output=f"No test completed in {directory}. Check discovery and skips.")
    return report


def main():
    import unreal

    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    project = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
    try:
        report = run_suite(project / "Tests")
    except Exception:
        report = dict(status="failed", output=traceback.format_exc())
    (project.parent / "editor-validation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
