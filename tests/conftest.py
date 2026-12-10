import subprocess
from pathlib import Path

import pytest

from cvtool.scaffold import init


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """Dépôt de CV d'exemple (cv init), initialisé en dépôt Git."""
    init(tmp_path)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    return tmp_path
