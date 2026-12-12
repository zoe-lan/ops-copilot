import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from copilot.service import CopilotService  # noqa: E402


@pytest.fixture(scope="session")
def svc(tmp_path_factory):
    return CopilotService(db_path=tmp_path_factory.mktemp("db") / "test.db")
