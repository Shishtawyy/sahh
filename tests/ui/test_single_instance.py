from pathlib import Path

from sahh.ui.single_instance import (
    LOCK_FILENAME,
    SingleInstanceGuard,
    default_lock_candidates,
    default_lock_path,
)


def test_first_instance_acquires_lock_and_second_is_rejected(tmp_path: Path) -> None:
    lock_path = tmp_path / LOCK_FILENAME
    first = SingleInstanceGuard(lock_path)
    second = SingleInstanceGuard(lock_path)
    try:
        assert first.path == lock_path
        assert first.try_acquire()
        assert first.try_acquire()
        assert not second.try_acquire()
    finally:
        second.release()
        first.release()


def test_releasing_lock_allows_subsequent_instance_to_acquire(tmp_path: Path) -> None:
    lock_path = tmp_path / "nested" / LOCK_FILENAME
    first = SingleInstanceGuard(lock_path)
    assert first.try_acquire()
    first.release()
    first.release()

    with SingleInstanceGuard(lock_path) as second:
        assert second.acquired


def test_default_lock_path_uses_first_non_empty_directory(tmp_path: Path) -> None:
    assert default_lock_path(candidates=("", str(tmp_path))) == tmp_path / LOCK_FILENAME
    assert default_lock_path(candidates=("",)).name == LOCK_FILENAME
    assert default_lock_path().name == LOCK_FILENAME
    assert len(default_lock_candidates("win32")) == 2
    assert len(default_lock_candidates("linux")) == 3
