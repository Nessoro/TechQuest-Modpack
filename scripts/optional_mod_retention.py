"""Retain only the independently pinned original DragonRise release on upgrades."""
import hashlib
import shutil
from pathlib import Path

DRAGONRISE_NAME = "dragonrise_reforge-1.5.1-release.jar"
DRAGONRISE_SHA256 = "80ef4546d78bd7e0d5733ace4aa32448dc3c899905aaedfa2cf0c706538397f9"
SBW_SHA256 = "c06b4da8258adbc7d623c5c8e36ffc642c28831ddf6c9aa9c05c10dd18997490"


def _matches(path, expected):
    if path.is_symlink() or not path.is_file():
        return False
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest() == expected


def retain_dragonrise(active, staging):
    """Copy before activation (and before the server-only SBW patch).

    Fail closed without touching active files if the original or dependency
    does not match the reviewed pins. Never copy other third-party JARs.
    """
    active, staging = Path(active), Path(staging)
    source = active / DRAGONRISE_NAME
    if not source.exists() and not source.is_symlink():
        return False
    if active.is_symlink() or staging.is_symlink():
        raise OSError("Refusing DragonRise retention through a symlink")
    if not _matches(source, DRAGONRISE_SHA256):
        raise ValueError("Installed DragonRise does not match the pinned original; update cancelled")
    dependencies = [p for p in staging.iterdir()
                    if p.name.lower().startswith("superbwarfare-") and p.suffix.lower() == ".jar"]
    if len(dependencies) != 1 or not _matches(dependencies[0], SBW_SHA256):
        raise ValueError("Staged Superb Warfare is not the compatible pinned original; update cancelled")
    destination = staging / DRAGONRISE_NAME
    if destination.exists() or destination.is_symlink():
        raise ValueError("DragonRise staging collision; update cancelled")
    with source.open("rb") as reader, destination.open("xb") as writer:
        shutil.copyfileobj(reader, writer)
    if not _matches(destination, DRAGONRISE_SHA256):
        raise ValueError("Copied DragonRise failed integrity verification; update cancelled")
    return True
