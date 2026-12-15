import pytest

from routing.services import providers


@pytest.fixture
def demo_mode(settings):
    """Run against the synthetic providers (no network)."""
    settings.DEMO_MODE = True
    providers.reset()
    yield
    providers.reset()
