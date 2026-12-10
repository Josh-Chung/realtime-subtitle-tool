import pytest
from PySide6.QtWidgets import QApplication


@pytest.fixture(scope="session")
def qapp():
    """One Qt application for every window test, on the real Windows platform (the flags are read back from it)."""
    return QApplication.instance() or QApplication([])
