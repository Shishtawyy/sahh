import io
import sys
from importlib import metadata
from pathlib import Path

import arabic_reshaper
import pytest
from bidi import get_display

from sahh.cli.main import Streams, main, run

SENTENCE = "ذهب الطلاب إلى المكتبة لاستعارة الكتب"
BAKED = str(get_display(arabic_reshaper.reshape(SENTENCE)))
EXIT_OK = 0
EXIT_INVALID = 1
EXIT_USAGE = 2


class Console:
    def __init__(self, stdin: str | bytes = b"") -> None:
        data = stdin.encode("utf-8") if isinstance(stdin, str) else stdin
        self._output = io.BytesIO()
        self._errors = io.StringIO()
        self.streams = Streams(io.BytesIO(data), self._output, self._errors)

    def run(self, *argv: str) -> int:
        return run(list(argv), self.streams)

    @property
    def stdout(self) -> str:
        return self._output.getvalue().decode("utf-8")

    @property
    def stderr(self) -> str:
        return self._errors.getvalue()


def test_repair_reads_stdin_and_writes_repaired_text() -> None:
    console = Console(f"{BAKED}\r\n")
    assert console.run("repair") == EXIT_OK
    assert console.stdout == f"{SENTENCE}\r\n"


def test_repair_reads_a_file(tmp_path: Path) -> None:
    source = tmp_path / "extracted.txt"
    source.write_text(BAKED, encoding="utf-8")
    console = Console()
    assert console.run("repair", str(source)) == EXIT_OK
    assert console.stdout == SENTENCE


def test_repair_leaves_text_below_the_threshold_unchanged_and_says_why() -> None:
    text = f"{BAKED}\n{SENTENCE}\n{SENTENCE}\n"
    console = Console(text)
    assert console.run("repair", "--threshold", "0.9") == EXIT_OK
    assert console.stdout == text
    assert "below the threshold" in console.stderr


def test_repair_with_force_ignores_the_default_threshold() -> None:
    console = Console(f"{BAKED}\n{SENTENCE}\n{SENTENCE}\n")
    assert console.run("repair", "--force") == EXIT_OK
    assert console.stdout == f"{SENTENCE}\n{SENTENCE}\n{SENTENCE}\n"


def test_force_and_threshold_are_mutually_exclusive() -> None:
    console = Console(BAKED)
    with pytest.raises(SystemExit) as raised:
        console.run("repair", "--force", "--threshold", "0.9")
    assert raised.value.code == EXIT_USAGE


def test_text_without_evidence_is_passed_through_silently() -> None:
    console = Console("plain text\n")
    assert console.run("repair") == EXIT_OK
    assert console.stdout == "plain text\n"
    assert console.stderr == ""


def test_repair_writes_utf8_to_an_output_file(tmp_path: Path) -> None:
    target = tmp_path / "repaired.txt"
    console = Console(f"{BAKED}\n")
    assert console.run("repair", "--output", str(target)) == EXIT_OK
    assert target.read_bytes() == f"{SENTENCE}\n".encode()
    assert console.stdout == ""


def test_output_file_that_cannot_be_written_is_reported(tmp_path: Path) -> None:
    console = Console(BAKED)
    assert console.run("repair", "-o", str(tmp_path / "missing" / "out.txt")) == EXIT_USAGE
    assert "cannot write" in console.stderr


def test_byte_order_mark_stays_at_the_start() -> None:
    console = Console(f"\ufeff{BAKED}\n")
    assert console.run("repair") == EXIT_OK
    assert console.stdout == f"\ufeff{SENTENCE}\n"


def test_repair_accepts_an_explicit_pack() -> None:
    console = Console(BAKED)
    assert console.run("repair", "--pack", "ar") == EXIT_OK
    assert console.stdout == SENTENCE


def test_detect_reports_confidence_and_reason() -> None:
    console = Console(BAKED)
    assert console.run("detect") == EXIT_OK
    assert console.stdout.startswith("confidence: 1.00\nreason: 1 of 1 lines")


def test_verbose_logs_the_detection() -> None:
    console = Console(BAKED)
    assert console.run("--verbose", "repair") == EXIT_OK
    assert "confidence 1.00" in console.stderr


def test_packs_list_shows_built_in_packs() -> None:
    console = Console()
    assert console.run("packs", "list") == EXIT_OK
    assert console.stdout.splitlines() == [
        "ar\tArabic\tArab\tbaked_repair,layout_swap,letter_order,preshape"
    ]


def _write_pack(root: Path, pack_id: str, capabilities: str = "") -> None:
    (root / "languages" / pack_id).mkdir(parents=True)
    (root / "languages" / pack_id / "pack.toml").write_text(
        f'schema_version = 1\nid = "{pack_id}"\nscript = "Arab"\n'
        f'capabilities = [{capabilities}]\n\n[names]\nen = "Test"\n',
        encoding="utf-8",
    )


def test_packs_validate_accepts_a_valid_directory(tmp_path: Path) -> None:
    _write_pack(tmp_path, "zz")
    console = Console()
    assert console.run("packs", "validate", str(tmp_path)) == EXIT_OK
    assert "1 data file checked, no problems found" in console.stdout


@pytest.mark.parametrize("layout", ["missing", "file", "empty"])
def test_packs_validate_rejects_paths_without_pack_data(tmp_path: Path, layout: str) -> None:
    target = tmp_path / "packs"
    if layout == "file":
        target.write_text("", encoding="utf-8")
    elif layout == "empty":
        target.mkdir()
    console = Console()
    assert console.run("packs", "validate", str(target)) == EXIT_INVALID
    assert str(target) in console.stdout


def test_packs_validate_reports_only_problems_in_the_directory(tmp_path: Path) -> None:
    broken = tmp_path / "broken"
    (broken / "languages" / "zz").mkdir(parents=True)
    (broken / "languages" / "zz" / "pack.toml").write_text("id = 1\n", encoding="utf-8")
    checked = tmp_path / "checked"
    _write_pack(checked, "yy")
    console = Console()
    argv = ("--packs-dir", str(broken), "packs", "validate", str(checked))
    assert console.run(*argv) == EXIT_OK
    assert str(broken) not in console.stdout


def test_packs_validate_reports_invalid_packs(tmp_path: Path) -> None:
    (tmp_path / "languages" / "zz").mkdir(parents=True)
    (tmp_path / "languages" / "zz" / "pack.toml").write_text("id = 1\n", encoding="utf-8")
    console = Console()
    assert console.run("packs", "validate", str(tmp_path)) == EXIT_INVALID
    assert "pack.toml" in console.stdout


def test_fixers_list_shows_every_built_in_fixer_with_its_compatible_packs() -> None:
    console = Console()
    assert console.run("fixers", "list") == EXIT_OK
    assert console.stdout.splitlines() == [
        "baked_repair\tar",
        "layout_swap\tar",
        "preshape\tar",
    ]


def test_fixers_list_names_only_the_packs_that_satisfy_a_fixer(tmp_path: Path) -> None:
    _write_pack(tmp_path, "zz", '"baked_repair"')
    _write_pack(tmp_path, "yy")
    console = Console()
    assert console.run("--packs-dir", str(tmp_path), "fixers", "list") == EXIT_OK
    assert console.stdout.splitlines()[0] == "baked_repair\tar,zz"
    assert "yy" not in console.stdout


def test_packs_dir_option_adds_packs(tmp_path: Path) -> None:
    _write_pack(tmp_path, "zz")
    console = Console()
    assert console.run("--packs-dir", str(tmp_path), "packs", "list") == EXIT_OK
    assert "zz\tTest\tArab\t" in console.stdout


def test_repair_requires_a_pack_choice_when_several_are_compatible(tmp_path: Path) -> None:
    _write_pack(tmp_path, "zz", '"baked_repair"')
    console = Console(BAKED)
    assert console.run("--packs-dir", str(tmp_path), "repair") == EXIT_USAGE
    assert "--pack" in console.stderr


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["repair", "--pack", "xx"], "xx"),
        (["repair", "missing-file.txt"], "missing-file.txt"),
    ],
)
def test_errors_are_reported_without_a_traceback(argv: list[str], message: str) -> None:
    console = Console(BAKED)
    assert console.run(*argv) == EXIT_USAGE
    assert message in console.stderr
    assert "Traceback" not in console.stderr


def test_input_that_is_not_utf8_is_rejected() -> None:
    console = Console(b"\xff\xfe")
    assert console.run("repair") == EXIT_USAGE
    assert "UTF-8" in console.stderr


@pytest.mark.parametrize("threshold", ["1.5", "nan", "high"])
def test_threshold_outside_the_unit_interval_is_a_usage_error(threshold: str) -> None:
    console = Console(BAKED)
    with pytest.raises(SystemExit) as raised:
        console.run("repair", "--threshold", threshold)
    assert raised.value.code == EXIT_USAGE


def test_main_uses_the_process_streams(monkeypatch: pytest.MonkeyPatch) -> None:
    stdin = io.TextIOWrapper(io.BytesIO(BAKED.encode("utf-8")), encoding="utf-8")
    output = io.BytesIO()
    stdout = io.TextIOWrapper(output, encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["sahh", "repair"])
    monkeypatch.setattr(sys, "stdin", stdin)
    monkeypatch.setattr(sys, "stdout", stdout)
    with pytest.raises(SystemExit) as raised:
        main()
    assert raised.value.code == EXIT_OK
    assert output.getvalue().decode("utf-8") == SENTENCE


def test_help_names_the_sahh_command(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        Console().run("--help")
    assert capsys.readouterr().out.startswith("usage: sahh")


def test_version_prints_the_installed_package_version_and_exits_ok(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as raised:
        Console().run("--version")
    assert raised.value.code == EXIT_OK
    captured = capsys.readouterr()
    assert captured.out == f"sahh {metadata.version('sahh')}\n"
    assert captured.err == ""


def test_version_reads_from_package_metadata(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_version(distribution_name: str) -> str:
        assert distribution_name == "sahh"
        return "1.2.3"

    monkeypatch.setattr(metadata, "version", fake_version)
    with pytest.raises(SystemExit) as raised:
        Console().run("--version")
    assert raised.value.code == EXIT_OK
    assert capsys.readouterr().out == "sahh 1.2.3\n"


def test_other_commands_work_when_package_metadata_is_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def missing_version(distribution_name: str) -> str:
        raise metadata.PackageNotFoundError(distribution_name)

    monkeypatch.setattr(metadata, "version", missing_version)
    console = Console(BAKED)
    assert console.run("repair") == EXIT_OK
    assert console.stdout == SENTENCE


def test_version_falls_back_when_package_metadata_is_missing(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def missing_version(distribution_name: str) -> str:
        raise metadata.PackageNotFoundError(distribution_name)

    monkeypatch.setattr(metadata, "version", missing_version)
    with pytest.raises(SystemExit) as raised:
        Console().run("--version")
    assert raised.value.code == EXIT_OK
    captured = capsys.readouterr()
    assert captured.out == "sahh (version unknown)\n"
    assert captured.err == ""
