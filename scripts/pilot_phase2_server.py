"""Branch-only Phase 2 dedicated server startup probe; no gameplay claims."""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import time
import tomllib
import zipfile
from pathlib import Path

def inspect_dist_warnings(data):
    """Recognize only the observed optional Legendary Monsters camera mixin warning.

    The three adjacent lines identify the exact source and target. Other invalid
    distribution warnings, including Superb Warfare regressions, remain failures.
    Preserve the original log and record the known warning explicitly.
    """
    lines = re.sub(r"\x1b\[[0-9;]*m", "", data).splitlines()
    known = []
    unexpected = []
    camera = "Attempted to load class net/minecraft/client/Camera for invalid dist DEDICATED_SERVER"
    i = 0
    while i < len(lines):
        line = lines[i]
        if (camera in line and "[main/ERROR]" in line
                and "RuntimeDistCleaner/DISTXFORM" in line
                and i + 2 < len(lines)
                and camera in lines[i+1] and "Error loading class: net/minecraft/client/Camera" in lines[i+1]
                and "@Mixin target net.minecraft.client.Camera was not found legendary_monsters.mixins.json:CameraInvoker from mod legendary_monsters" in lines[i+2]):
            known.extend(lines[i:i+3])
            i += 3
            continue
        if "invalid dist DEDICATED_SERVER" in line or "ClientLevelMixin from mod superbwarfare" in line:
            unexpected.append(line)
        i += 1
    return known, unexpected


def boot(server, report, label):
    log = report / (label + ".log")
    start = time.monotonic()
    result = {"case": label, "ready": False, "clean_shutdown": False}
    with log.open("wb") as out:
        proc = subprocess.Popen(["bash", "./run.sh", "nogui"], cwd=server,
                                stdin=subprocess.PIPE, stdout=out, stderr=subprocess.STDOUT)
        try:
            while time.monotonic() - start < 600:
                data = log.read_text(encoding="utf-8", errors="replace")
                if "Done (" in data and "! For help" in data:
                    result["ready"] = True
                    result["startup_seconds"] = round(time.monotonic() - start, 2)
                    # Idle only, no players or aircraft, not a TPS benchmark.
                    time.sleep(20)
                    if proc.poll() is None:
                        proc.stdin.write(b"stop\n")
                        proc.stdin.flush()
                        proc.wait(timeout=120)
                        result["clean_shutdown"] = proc.returncode == 0
                    break
                if proc.poll() is not None:
                    break
                time.sleep(2)
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
    result["exit_code"] = proc.returncode
    data = log.read_text(encoding="utf-8", errors="replace")
    known, unexpected = inspect_dist_warnings(data)
    result["observed_legendary_monsters_camera_warning"] = known
    result["unexpected_dist_errors"] = unexpected
    result["known_server_regression"] = bool(unexpected)
    (report / (label + ".json")).write_text(json.dumps(result, indent=2)+"\n")
    print(json.dumps(result), flush=True)
    if not result["ready"] or not result["clean_shutdown"] or result["known_server_regression"]:
        raise RuntimeError("Server smoke failed: " + label)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--server", type=Path, required=True)
    p.add_argument("--dragonrise", type=Path, required=True)
    p.add_argument("--report", type=Path, required=True)
    a = p.parse_args()
    a.report.mkdir(parents=True, exist_ok=True)
    mods = a.server / "mods"
    assert len(list(mods.glob("touhoulittlemaid-1.5.3-*.jar"))) == 1
    assert len(list(mods.glob("*Promaid-1.21.1-neoforge-1.3.4.1.jar"))) == 1
    assert not list(mods.glob("*dragonrise*.jar"))
    assert not any("doggie" in f.name.lower() for f in mods.glob("*.jar"))
    properties = a.server / "server.properties"
    lines = properties.read_text().splitlines()
    lines = [line for line in lines if not line.startswith(("server-ip=", "level-type=", "level-name="))]
    lines += ["server-ip=127.0.0.1", "level-type=minecraft:flat"]
    (a.server / "eula.txt").write_text("eula=true\n")
    properties.write_text("\n".join(lines+["level-name=pilot_baseline"])+"\n")
    failures = []
    try:
        boot(a.server, a.report, "without-dragonrise")
    except RuntimeError as exc:
        failures.append(str(exc))
    with zipfile.ZipFile(a.dragonrise) as z:
        assert z.testzip() is None
        metadata = tomllib.loads(z.read("META-INF/neoforge.mods.toml").decode())
        assert any(m.get("modId") == "dragonrise_reforge" for m in metadata["mods"])
    (a.report / "dragonrise-original-sha512.txt").write_text(hashlib.sha512(a.dragonrise.read_bytes()).hexdigest()+"\n")
    shutil.copyfile(a.dragonrise, mods / "dragonrise_reforge-1.5.1-release.jar")
    properties.write_text("\n".join(lines+["level-name=pilot_dragonrise"])+"\n")
    try:
        boot(a.server, a.report, "with-dragonrise")
    except RuntimeError as exc:
        failures.append(str(exc))
    if failures:
        raise RuntimeError("; ".join(failures))

if __name__ == "__main__":
    main()
