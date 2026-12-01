"""Preserve an installed original DragonRise on update, including older packs."""
import hashlib
import shutil
from pathlib import Path

from scripts import dragonrise_delivery

DRAGONRISE_NAME = dragonrise_delivery.NAME
DRAGONRISE_SHA256 = dragonrise_delivery.SHA256
SBW_SHA256 = dragonrise_delivery.SBW_SHA256


def _matches(path, expected):
    if path.is_symlink() or not path.is_file():
        return False
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest() == expected


def stage_installed_dragonrise(active, staging):
    """Reuse the reviewed original before acquisition of managed files."""
    active, staging = Path(active), Path(staging)
    if active.is_symlink() or staging.is_symlink():
        raise OSError("Refusing DragonRise retention through a symlink")
    source = active / DRAGONRISE_NAME
    if not source.exists() and not source.is_symlink():
        return False
    if not _matches(source, DRAGONRISE_SHA256):
        raise ValueError("Installed DragonRise does not match the pinned original; update cancelled")
    destination = staging / DRAGONRISE_NAME
    if destination.exists() or destination.is_symlink():
        raise ValueError("DragonRise staging collision; update cancelled")
    with source.open("rb") as reader, destination.open("xb") as writer:
        shutil.copyfileobj(reader, writer)
    if not _matches(destination, DRAGONRISE_SHA256):
        raise ValueError("Copied DragonRise failed integrity verification; update cancelled")
    return True


def retain_dragonrise(active, staging):
    """Validate compatibility before staging or activating the optional original."""
    active, staging = Path(active), Path(staging)
    source = active / DRAGONRISE_NAME
    if not source.exists() and not source.is_symlink():
        return False
    if active.is_symlink() or staging.is_symlink():
        raise OSError("Refusing DragonRise retention through a symlink")
    dragonrise_delivery.check_superb_warfare(staging, SBW_SHA256)
    return stage_installed_dragonrise(active, staging)


def stage_required_dragonrise(active, staging, records, download):
    """Download a missing original or reuse the verified local JAR."""
    if Path(active).is_symlink():
        raise OSError("Refusing DragonRise installation through a symlink")
    required = any(item["file"]["filename"] == DRAGONRISE_NAME for item in records)
    if required and Path(active).is_dir() and any(
            p.suffix.casefold() == ".jar" and dragonrise_delivery.is_dragonrise(p.name) and p.name != DRAGONRISE_NAME
            for p in Path(active).iterdir()):
        raise ValueError("A different DragonRise JAR is present; update cancelled")
    staged = stage_installed_dragonrise(active, staging) if required else False
    for i, item in enumerate(records, 1):
        print(f"[{i}/{len(records)}] {item['file']['filename']}", flush=True)
        if staged and item["file"]["filename"] == DRAGONRISE_NAME:
            continue
        download(item, staging)
    if required:
        dragonrise_delivery.check_superb_warfare(staging, SBW_SHA256)
    else:
        retain_dragonrise(active, staging)
