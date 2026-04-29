"""Smoke test — confirms package imports and config loads."""

from collision_detection import __version__
from collision_detection.config import settings


def test_version() -> None:
    assert __version__


def test_settings_loads() -> None:
    assert settings.project_name
    assert settings.log_level
