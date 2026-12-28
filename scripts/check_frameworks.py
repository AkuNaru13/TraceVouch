"""Require all offline framework tests, including optional imports."""

import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree


def main():
    with tempfile.TemporaryDirectory() as folder:
        report = Path(folder) / "frameworks.xml"
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "tests/integration/test_langchain.py",
                "tests/integration/test_openai_agents.py",
                f"--junitxml={report}",
            ],
            check=True,
        )
        if ElementTree.parse(report).find(".//skipped") is not None:
            raise SystemExit(
                "Framework tests skipped. Install requirements-frameworks.txt."
            )


if __name__ == "__main__":
    main()
