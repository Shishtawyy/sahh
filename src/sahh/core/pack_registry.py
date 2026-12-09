"""Discovery and lookup of language packs."""

import dataclasses
import importlib.resources
import logging
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from importlib.metadata import EntryPoint, entry_points
from importlib.resources.abc import Traversable
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING, Protocol

from sahh.core.language_pack import LanguagePack
from sahh.core.letter_order import LetterOrderModel
from sahh.core.pack_loader import (
    load_language_pack,
    load_layout,
    load_letter_order,
    load_script,
    load_shaping,
)
from sahh.core.rejection import Rejection
from sahh.errors import LanguagePackError, PackNotFoundError, PackValidationError, PluginLoadError

if TYPE_CHECKING:
    from sahh.core.layout import KeyboardLayout
    from sahh.core.script import Script

LANGUAGE_PACK_ENTRY_POINT_GROUP = "sahh.language_packs"
SCRIPTS_DIRECTORY = "scripts"
SHAPING_DIRECTORY = "shaping"
LAYOUTS_DIRECTORY = "layouts"
LANGUAGES_DIRECTORY = "languages"
PACK_FILE = "pack.toml"
LETTER_ORDER_FILE = "letter-order.toml"
DATA_FILE_SUFFIX = ".toml"

logger = logging.getLogger(__name__)


class PackSource(Protocol):
    """Location of a pack root containing ``scripts/`` and ``languages/``."""

    @property
    def label(self) -> str:
        """Human-readable description used in log messages."""
        ...

    def root(self) -> Traversable:
        """Return the pack root.

        Raises:
            PluginLoadError: If the root cannot be resolved.
        """
        ...


@dataclass(frozen=True, slots=True)
class DirectoryPackSource:
    """Pack root on the file system, such as the user's drop-in folder."""

    path: Path

    @property
    def label(self) -> str:
        """Human-readable description used in log messages."""
        return f"directory '{self.path}'"

    def root(self) -> Traversable:
        """Return the pack root."""
        return self.path


@dataclass(frozen=True, slots=True)
class EntryPointPackSource:
    """Pack root shipped inside an installed package and advertised by an entry point."""

    entry_point: EntryPoint

    @property
    def label(self) -> str:
        """Human-readable description used in log messages."""
        return f"entry point '{self.entry_point.name}'"

    def root(self) -> Traversable:
        """Import the advertised package and return its directory.

        Raises:
            PluginLoadError: If the package cannot be imported or is not a package.
        """
        try:
            target = self.entry_point.load()
        except Exception as error:
            # Third-party packages may fail in any way at import; one faulty package must not
            # disable the others.
            message = f"{self.label} cannot be imported: {error}"
            raise PluginLoadError(message) from error
        if not isinstance(target, ModuleType):
            message = f"{self.label} is not a package"
            raise PluginLoadError(message)
        return importlib.resources.files(target)


def entry_point_pack_sources(
    group: str = LANGUAGE_PACK_ENTRY_POINT_GROUP,
) -> tuple[EntryPointPackSource, ...]:
    """Return a source for every installed entry point in ``group``."""
    return tuple(EntryPointPackSource(entry_point) for entry_point in entry_points(group=group))


def _data_files(root: Traversable, directory: str) -> Iterator[Traversable]:
    folder = root.joinpath(directory)
    if not folder.is_dir():
        return
    for entry in sorted(folder.iterdir(), key=lambda item: item.name):
        if entry.is_file() and entry.name.endswith(DATA_FILE_SUFFIX):
            yield entry


def _pack_directories(root: Traversable) -> Iterator[Traversable]:
    folder = root.joinpath(LANGUAGES_DIRECTORY)
    if not folder.is_dir():
        return
    for entry in sorted(folder.iterdir(), key=lambda item: item.name):
        if entry.is_dir() and entry.joinpath(PACK_FILE).is_file():
            yield entry


def _letter_order_file(pack_directory: Traversable) -> Traversable | None:
    letter_order_file = pack_directory.joinpath(LETTER_ORDER_FILE)
    return letter_order_file if letter_order_file.is_file() else None


def _language_files(root: Traversable) -> Iterator[Traversable]:
    for pack_directory in _pack_directories(root):
        yield pack_directory.joinpath(PACK_FILE)
        letter_order_file = _letter_order_file(pack_directory)
        if letter_order_file is not None:
            yield letter_order_file


def pack_data_files(root: Traversable) -> tuple[Traversable, ...]:
    """Return the script, shaping, layout and language files of a pack root, in loading order."""
    return (
        *_data_files(root, SCRIPTS_DIRECTORY),
        *_data_files(root, SHAPING_DIRECTORY),
        *_data_files(root, LAYOUTS_DIRECTORY),
        *_language_files(root),
    )


class _RegistryBuilder:
    """Accumulates scripts and packs across sources; later sources take precedence."""

    def __init__(self) -> None:
        self.scripts: dict[str, Script] = {}
        self.layouts: dict[str, KeyboardLayout] = {}
        self.packs: dict[str, LanguagePack] = {}
        self.rejected: list[Rejection] = []

    def reject(self, source: str, error: LanguagePackError | PluginLoadError) -> None:
        logger.warning("Language pack data rejected: %s", error)
        self.rejected.append(Rejection(source, str(error)))

    def resolve_roots(self, sources: Sequence[PackSource]) -> list[Traversable]:
        roots: list[Traversable] = []
        for source in sources:
            try:
                roots.append(source.root())
            except PluginLoadError as error:
                self.reject(source.label, error)
        return roots

    def add_scripts(self, root: Traversable) -> None:
        for data_file in _data_files(root, SCRIPTS_DIRECTORY):
            try:
                script = load_script(data_file)
            except LanguagePackError as error:
                self.reject(str(data_file), error)
                continue
            if script.script_id in self.scripts:
                logger.warning("%s overrides script %r", data_file, script.script_id)
            self.scripts[script.script_id] = script

    def add_shaping(self, root: Traversable) -> None:
        for data_file in _data_files(root, SHAPING_DIRECTORY):
            try:
                script_id, table = load_shaping(data_file)
                if script_id not in self.scripts:
                    raise PackValidationError(str(data_file), f"unknown script {script_id!r}")
            except LanguagePackError as error:
                self.reject(str(data_file), error)
                continue
            if self.scripts[script_id].shaping is not None:
                logger.warning("%s overrides the shaping data of %r", data_file, script_id)
            self.scripts[script_id] = dataclasses.replace(self.scripts[script_id], shaping=table)

    def add_layouts(self, root: Traversable) -> None:
        for data_file in _data_files(root, LAYOUTS_DIRECTORY):
            try:
                layout = load_layout(data_file)
            except LanguagePackError as error:
                self.reject(str(data_file), error)
                continue
            if layout.layout_id in self.layouts:
                logger.warning("%s overrides layout %r", data_file, layout.layout_id)
            self.layouts[layout.layout_id] = layout

    def add_packs(self, root: Traversable) -> None:
        for pack_directory in _pack_directories(root):
            pack_file = pack_directory.joinpath(PACK_FILE)
            letter_order_file = _letter_order_file(pack_directory)
            try:
                letter_order = self._letter_order(letter_order_file)
            except LanguagePackError as error:
                self.reject(str(letter_order_file), error)
                continue
            try:
                pack = load_language_pack(pack_file, self.scripts, self.layouts, letter_order)
            except LanguagePackError as error:
                self.reject(str(pack_file), error)
                continue
            if pack.pack_id in self.packs:
                logger.warning("%s overrides language pack %r", pack_file, pack.pack_id)
            self.packs[pack.pack_id] = pack

    @staticmethod
    def _letter_order(letter_order_file: Traversable | None) -> LetterOrderModel | None:
        return None if letter_order_file is None else load_letter_order(letter_order_file)


class LanguagePackRegistry:
    """Immutable set of loaded language packs and keyboard layouts."""

    def __init__(
        self,
        packs: Sequence[LanguagePack],
        rejected: Sequence[Rejection] = (),
        layouts: Sequence["KeyboardLayout"] = (),
    ) -> None:
        self._packs = {pack.pack_id: pack for pack in packs}
        self._layouts = {layout.layout_id: layout for layout in layouts}
        self._rejected = tuple(rejected)

    @classmethod
    def load(cls, sources: Sequence[PackSource]) -> "LanguagePackRegistry":
        """Load every pack from ``sources`` without failing on invalid data.

        Scripts and layouts from all sources are loaded before any shaping data, and shaping
        data before any pack, so each may reference data defined by another source. Invalid
        files are logged and listed in ``rejected``.

        Args:
            sources: Pack roots in increasing order of precedence.

        Returns:
            The populated registry.
        """
        builder = _RegistryBuilder()
        roots = builder.resolve_roots(sources)
        for root in roots:
            builder.add_scripts(root)
            builder.add_layouts(root)
        # Shaping data attaches to a script, which any source may define.
        for root in roots:
            builder.add_shaping(root)
        for root in roots:
            builder.add_packs(root)
        return cls(
            list(builder.packs.values()),
            builder.rejected,
            list(builder.layouts.values()),
        )

    @property
    def packs(self) -> tuple[LanguagePack, ...]:
        """Loaded packs ordered by identifier."""
        return tuple(self._packs[pack_id] for pack_id in sorted(self._packs))

    @property
    def layouts(self) -> tuple["KeyboardLayout", ...]:
        """Loaded keyboard layouts ordered by identifier."""
        return tuple(self._layouts[layout_id] for layout_id in sorted(self._layouts))

    @property
    def rejected(self) -> tuple[Rejection, ...]:
        """Data that failed to load, in discovery order."""
        return self._rejected

    def get(self, pack_id: str) -> LanguagePack:
        """Return the pack with identifier ``pack_id``.

        Raises:
            PackNotFoundError: If no loaded pack has that identifier.
        """
        try:
            return self._packs[pack_id]
        except KeyError as error:
            message = f"no language pack with identifier {pack_id!r}"
            raise PackNotFoundError(message) from error
