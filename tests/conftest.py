"""Shared pytest setup: let Home Assistant load custom_components from this repo."""
import pytest


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield
