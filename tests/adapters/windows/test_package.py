from sahh.adapters.windows.package import has_package_identity

FULL_NAME = "Shishtawy.Sahh_0.1.0.0_x64__he0xfcvnwrxk6"


class FakePackageIdentityApi:
    def __init__(self, full_name: str | None) -> None:
        self.full_name = full_name

    def current_package_full_name(self) -> str | None:
        return self.full_name


def test_a_process_with_a_package_full_name_has_identity() -> None:
    assert has_package_identity(FakePackageIdentityApi(FULL_NAME))


def test_a_process_without_a_package_has_no_identity() -> None:
    assert not has_package_identity(FakePackageIdentityApi(None))


def test_an_empty_name_is_no_identity() -> None:
    assert not has_package_identity(FakePackageIdentityApi(""))
