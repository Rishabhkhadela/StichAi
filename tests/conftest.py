import sys
from pathlib import Path

import pytest

root = Path(__file__).resolve().parents[1]
for p in (
    "packages/embroidery-engine/src",
    "packages/shared-schemas/src",
    "services/api",
):
    sys.path.insert(0, str(root / p))
sys.path.insert(0, str(root / "scripts"))


@pytest.fixture
def directory_link():
    """Exercise a real directory redirect even without Windows symlink privilege."""

    def create(link, target):
        try:
            link.symlink_to(target, target_is_directory=True)
        except OSError as exc:
            if getattr(exc, "winerror", None) != 1314:
                raise
            import _winapi

            _winapi.CreateJunction(str(target), str(link))
            assert link.is_junction()

    return create
