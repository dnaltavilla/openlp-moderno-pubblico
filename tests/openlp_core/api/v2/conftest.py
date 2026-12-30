import pytest


@pytest.fixture()
def settings(settings):
    """The tests of the login enable it, all the others are about what comes after it"""
    settings.setValue('api/authentication enabled', False)
    return settings
