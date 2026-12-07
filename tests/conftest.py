from __future__ import annotations

import pytest

from altyazi.translate.base import TranslationError
from fakes import FakeClock, FakeTranslator


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def broken_translator() -> FakeTranslator:
    return FakeTranslator("broken", fail_with=TranslationError("boom"))
