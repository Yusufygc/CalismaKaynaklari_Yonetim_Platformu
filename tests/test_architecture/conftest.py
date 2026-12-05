import importlib.util
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "code_metrics", Path(__file__).resolve().parents[2] / "scripts" / "code_metrics.py")
_metrics = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_metrics)


@pytest.fixture(scope="session")
def code_metrics():
    return _metrics
