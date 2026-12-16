import subprocess
import sys

import pytest

from promptregress import __version__


def test_python_m_promptregress_runs_cli():
    result = subprocess.run(
        [sys.executable, "-m", "promptregress", "version"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == f"promptregress {__version__}"


def test_python_m_main_guard(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["promptregress", "version"])
    with pytest.raises(SystemExit) as excinfo:
        import runpy

        runpy.run_module("promptregress", run_name="__main__")
    assert excinfo.value.code == 0
    assert capsys.readouterr().out.strip() == f"promptregress {__version__}"
