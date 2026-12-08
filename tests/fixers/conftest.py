import pytest

from sahh.core.language_pack import LanguagePack
from sahh.core.pack_registry import LanguagePackRegistry, entry_point_pack_sources
from sahh.core.script import Script


@pytest.fixture(scope="session")
def arabic_pack() -> LanguagePack:
    return LanguagePackRegistry.load(entry_point_pack_sources()).get("ar")


@pytest.fixture(scope="session")
def arabic_script(arabic_pack: LanguagePack) -> Script:
    return arabic_pack.script
