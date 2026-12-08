import importlib.metadata
from pathlib import Path

from sahh.bootstrap import build_services

PACK_TOML = """\
schema_version = 1
id = "zz"
script = "Arab"
capabilities = ["baked_repair"]

[names]
en = "Test"
"""


def test_services_discover_built_in_packs_and_fixers() -> None:
    services = build_services()
    assert services.packs.rejected == ()
    assert services.fixers.rejected == ()
    assert "baked_repair" in services.fixers.fixer_ids
    assert services.packs.get("ar").script.script_id == "Arab"


def test_pack_directories_add_packs_using_built_in_scripts(tmp_path: Path) -> None:
    (tmp_path / "languages" / "zz").mkdir(parents=True)
    (tmp_path / "languages" / "zz" / "pack.toml").write_text(PACK_TOML, encoding="utf-8")
    services = build_services([tmp_path])
    assert services.packs.get("zz").name_in("en") == "Test"


def test_distribution_installs_the_command_and_plugin_groups() -> None:
    installed = importlib.metadata.entry_points()
    assert installed.select(group="console_scripts", name="sahh")
    fixers = {entry_point.name for entry_point in installed.select(group="sahh.fixers")}
    assert {"baked_repair", "layout_swap", "preshape"} <= fixers
    assert installed.select(group="sahh.language_packs", name="builtin")
