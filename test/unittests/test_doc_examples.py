"""The examples of the pages that people and coding assistants copy from run."""
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from ovoscope.cli import _build_parser

ROOT = Path(__file__).parents[2]


def code_blocks(page, language):
    text = (ROOT / page).read_text(encoding="utf-8")
    return re.findall(rf"^```{language}\n(.*?)^```", text, re.M | re.S)


@pytest.mark.timeout(180)
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="ovoscope#278")
@pytest.mark.parametrize("page", ["SKILL.md"])
def test_python_blocks_pass_as_one_test_file(page, tmp_path):
    test_file = tmp_path / "test_page.py"
    test_file.write_text("\n".join(code_blocks(page, "python")), encoding="utf-8")
    run = subprocess.run([sys.executable, "-m", "pytest", "-q", str(test_file)],
                         cwd=ROOT, capture_output=True, text=True)
    assert run.returncode == 0, run.stdout[-3000:]


@pytest.mark.xfail(strict=True, raises=SystemExit, reason="ovoscope#278")
@pytest.mark.parametrize("page", ["SKILL.md"])
def test_ovoscope_commands_parse(page):
    shell = "\n".join(code_blocks(page, "bash")).replace("\\\n", " ")
    commands = re.findall(r"^ovoscope (.+)$", shell, re.M)
    assert commands
    for command in commands:
        _build_parser().parse_args(shlex.split(command, comments=True))
