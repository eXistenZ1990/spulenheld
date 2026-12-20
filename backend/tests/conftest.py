# Share the API client fixture from test_api with other test modules.
import pytest

from app import auth
from tests.test_api import client  # noqa: F401


@pytest.fixture(autouse=True)
def fresh_sign_in_failures(monkeypatch):
    """Every test starts without failed sign-ins of earlier tests."""
    monkeypatch.setattr(auth, "failures", auth.Failures())
