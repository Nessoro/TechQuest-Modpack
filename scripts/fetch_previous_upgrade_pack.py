"""Retrieve the exact immutable .16 artifact for isolated successor upgrade tests."""
import hashlib
import io
import os
import subprocess
import zipfile
from pathlib import Path


def main():
    archive = subprocess.check_output(["gh", "api",
        f"repos/{os.environ['GITHUB_REPOSITORY']}/actions/artifacts/15290902724/zip"])
    if hashlib.sha256(archive).hexdigest() != "0ca0737168b0e558559484422952491f44d5785849629bae723a4cbd973805e9":
        raise ValueError("Historical pack artifact hash mismatch")
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        matches = [n for n in z.namelist() if n.rsplit("/", 1)[-1] == "TechQuest_0.3.3.16.mrpack"]
        if len(matches) != 1:
            raise ValueError("Missing unique historical pack")
        root = Path("previous-upgrade")
        root.mkdir(exist_ok=True)
        (root / "TechQuest_0.3.3.16.mrpack").write_bytes(z.read(matches[0]))


if __name__ == "__main__":
    main()
