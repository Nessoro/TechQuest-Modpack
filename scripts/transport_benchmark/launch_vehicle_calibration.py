#!/usr/bin/env python3
"""Run the stock NeoForge graphical client and an unpublished local test world."""

import argparse
import ctypes
import hashlib
import json
import mmap
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from smoke_client_runtime import allowed, arguments

MINECRAFT = "1.21.1"
NEOFORGE = "neoforge-21.1.264"
PROBE = "techquest_vehicle_calibration"


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_payload(payload, mrpack):
    if (payload / "saves").exists():
        raise ValueError("the source payload must be a clean client without saves")
    mods = payload / "mods"
    with zipfile.ZipFile(mrpack) as archive:
        index = json.loads(archive.read("modrinth.index.json"))
        if (index["versionId"] != "0.3.3.29"
            or index["dependencies"] != {"minecraft": MINECRAFT, "neoforge": "21.1.264"}):
            raise ValueError("expected the accepted 0.3.3.29 Minecraft/NeoForge manifest")
        expected = set()
        for item in index["files"]:
            if item.get("env", {}).get("client") == "unsupported":
                continue
            name = Path(item["path"]).name
            jar = mods / name
            expected.add(name)
            with jar.open("rb") as stream:
                if (jar.stat().st_size != item["fileSize"]
                    or hashlib.file_digest(stream, "sha512").hexdigest() != item["hashes"]["sha512"]):
                    raise ValueError(f"client JAR identity changed for {name}")
        for entry in archive.namelist():
            if entry.startswith("overrides/mods/") and entry.endswith(".jar"):
                name = Path(entry).name
                expected.add(name)
                if (mods / name).read_bytes() != archive.read(entry):
                    raise ValueError(f"first-party client JAR identity changed for {name}")
    if {path.name for path in mods.glob("*.jar")} != expected:
        raise ValueError("client contains extra JARs outside the accepted manifest")
    return len(expected)


def version(cache, name):
    info = json.loads((cache / "versions" / name / f"{name}.json").read_text())
    if info.get("id") != name:
        raise ValueError(f"incorrect metadata identity for {name}")
    return info


def verified(cache, info):
    path = (cache / info["path"]).resolve()
    if not path.is_relative_to(cache.resolve()):
        raise ValueError("library path escapes cache")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha1").hexdigest() != info["sha1"]:
            raise ValueError(f"runtime dependency digest mismatch for {path.name}")
    return path


def libraries(cache, profiles, native_dir):
    selected = {}
    for profile in profiles:
        for item in profile["libraries"]:
            parts = item["name"].split(":")
            selected[tuple(parts[:2] + parts[3:])] = item
    classpath = []
    natives = []
    for item in selected.values():
        if not allowed(item.get("rules", [])):
            continue
        downloads = item.get("downloads", {})
        if "artifact" in downloads:
            path = verified(cache, downloads["artifact"])
            classpath.append(path)
            if "natives-linux" in path.name:
                natives.append(path)
        classifier = item.get("natives", {}).get("linux")
        if classifier:
            natives.append(verified(cache, downloads["classifiers"][classifier.replace("${arch}", "64")]))
    for jar in natives:
        with zipfile.ZipFile(jar) as archive:
            for name in archive.namelist():
                if name.endswith(".so"):
                    (native_dir / Path(name).name).write_bytes(archive.read(name))
    return classpath


def build_probe(cache, classpath, game, classes):
    minecraft = list((cache / "libraries" / "net" / "minecraft" / "client").glob("*/*-srg.jar"))
    if len(minecraft) != 1:
        raise ValueError("the cache must contain one official patched 1.21.1 NeoForge client")
    library_files = sorted((cache / "libraries").rglob("*.jar"))
    mods = sorted((game / "mods").glob("*.jar"))
    subprocess.run(["javac", "-proc:none", "--release", "21", "-cp",
                    os.pathsep.join(map(str, minecraft + classpath + library_files + mods)),
                    "-d", str(classes), str(Path(__file__).with_name("VehicleCalibration.java"))],
                   check=True, timeout=120)
    with zipfile.ZipFile(game / "mods" / f"{PROBE}.jar", "w") as archive:
        archive.writestr("META-INF/neoforge.mods.toml", 'modLoader="javafml"\nloaderVersion="[4,)"\n'
                         f'license="MIT"\n[[mods]]\nmodId="{PROBE}"\nversion="1.0.0"\n'
                         'displayName="TechQuest local controlled transport calibration"\n')
        for path in sorted(classes.rglob("*.class")):
            archive.write(path, path.relative_to(classes).as_posix())


def click_backup(display):
    # The exact experimental-world confirmation in the fixed-size Xvfb display.
    x11 = ctypes.CDLL("libX11.so.6")
    xtest = ctypes.CDLL("libXtst.so.6")
    x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x11.XOpenDisplay.restype = ctypes.c_void_p
    x11.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
    x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
    xtest.XTestFakeMotionEvent.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                                          ctypes.c_int, ctypes.c_ulong]
    xtest.XTestFakeButtonEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int,
                                          ctypes.c_ulong]
    session = x11.XOpenDisplay(display.encode())
    if not session:
        raise RuntimeError("could not open the disposable display")
    try:
        xtest.XTestFakeMotionEvent(session, 0, 480, 409, 0)
        xtest.XTestFakeButtonEvent(session, 1, 1, 0)
        xtest.XTestFakeButtonEvent(session, 1, 0, 120)
        x11.XSync(session, 0)
    finally:
        x11.XCloseDisplay(session)


def capture(command, game, report, xvfb):
    with subprocess.Popen([xvfb, "-displayfd", "1", "-screen", "0", "1280x800x24", "-nolisten", "tcp"],
                          stdout=subprocess.PIPE, text=True) as display:
        try:
            number = display.stdout.readline().strip()
            if not number.isdigit():
                raise RuntimeError("Xvfb did not open a display")
            env = dict(os.environ, DISPLAY=f":{number}", LIBGL_ALWAYS_SOFTWARE="true", LP_NUM_THREADS="2",
                       ALSOFT_DRIVERS="null")
            console = report / "console.log"
            with console.open("w") as log:
                with subprocess.Popen(command, cwd=game, env=env, stdout=log, stderr=subprocess.STDOUT) as client:
                    deadline = time.monotonic() + 720
                    clicked = False
                    try:
                        while client.poll() is None and time.monotonic() < deadline:
                            text = console.read_text(errors="replace")
                            if "Game took " in text and not clicked:
                                time.sleep(8)
                                if "Starting integrated minecraft server" not in console.read_text(errors="replace"):
                                    click_backup(env["DISPLAY"])
                                clicked = True
                            if ("TECHQUEST VEHICLE CALIBRATION FINISHED" in text
                                    and "Profiler stopped & save complete!" in text):
                                (report / "stop").touch()
                            time.sleep(2)
                        if client.poll() != 0:
                            raise RuntimeError("client calibration did not exit normally")
                    finally:
                        if client.poll() is None:
                            client.terminate()
                            try:
                                client.wait(timeout=20)
                            except subprocess.TimeoutExpired:
                                client.kill()
                                client.wait()
        finally:
            display.terminate()
            display.wait()


def route_origins(origin, case, terrain):
    x, z = origin
    offsets = (0, 1024, 2048) if case == "all" and terrain != "legacy" else (0,)
    return [(x + offset, z) for offset in offsets]


def has_chunk(regions, x, z):
    path = regions / f"r.{x >> 5}.{z >> 5}.mca"
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        stream.seek(4 * ((x & 31) + 32 * (z & 31)))
        return int.from_bytes(stream.read(4), "big") != 0


def resident_file_pages(stream):
    size = os.fstat(stream.fileno()).st_size
    if not size:
        return 0, 0
    pages = (size + mmap.PAGESIZE - 1) // mmap.PAGESIZE
    vector = (ctypes.c_ubyte * pages)()
    mincore = ctypes.CDLL(None, use_errno=True).mincore
    mincore.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_ubyte)]
    with mmap.mmap(stream.fileno(), size, access=mmap.ACCESS_COPY) as mapping:
        marker = ctypes.c_char.from_buffer(mapping)
        try:
            if mincore(ctypes.addressof(marker), size, vector):
                error = ctypes.get_errno()
                raise OSError(error, os.strerror(error))
        finally:
            del marker
    return sum(value & 1 for value in vector), pages


def prepare_route_cache(world, origins, terrain):
    regions = world / "region"
    anchors = [has_chunk(regions, x >> 4, z >> 4) for x, z in origins]
    if any(present != (terrain != "fresh") for present in anchors):
        raise ValueError(f"route anchors do not match {terrain} snapshot: {anchors}")
    if terrain == "fresh":
        return {"anchor_chunks_on_disk": anchors, "file_cache": "no route anchors on disk"}
    selected = {(rx, rz) for x, z in origins
                for rx in range((x - 288) // 512, (x + 288) // 512 + 1)
                for rz in range((z - 288) // 512, (z + 640) // 512 + 1)}
    files = {}
    for rx, rz in sorted(selected):
        path = regions / f"r.{rx}.{rz}.mca"
        if not path.is_file():
            continue
        with path.open("rb") as stream:
            if terrain == "warm":
                while stream.read(1024 * 1024):
                    pass
            else:
                os.fsync(stream.fileno())
                os.posix_fadvise(stream.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
            files[path.name] = resident_file_pages(stream)
    resident = sum(value[0] for value in files.values())
    total = sum(value[1] for value in files.values())
    fraction = resident / total if total else None
    verified = fraction is not None and (fraction >= 0.95 if terrain == "warm" else fraction <= 0.05)
    return {"anchor_chunks_on_disk": anchors, "file_cache": "PASS" if verified else "BLOCKED",
            "resident_fraction_at_launch": fraction, "region_pages_resident_total": files}


def run(cache, payload, mrpack, world, report, case, xvfb, origin, repeat, terrain):
    if not (world / "level.dat").is_file() or world.name != "transport-baseline":
        raise ValueError("expected a closed, disposable transport-baseline snapshot")
    if any(report == path or report.is_relative_to(path) for path in (cache, payload, world)):
        raise ValueError("report must be outside the input directories")
    verified_jars = verify_payload(payload, mrpack)
    report.mkdir(parents=True, exist_ok=False)
    inputs = {
        "case": case, "version": "0.3.3.29", "mrpack_sha256": sha256(mrpack),
        "verified_client_jars": verified_jars, "level_dat_sha256": sha256(world / "level.dat"),
        "origin": origin, "repetitions": repeat,
        "options_sha256": sha256(payload / "options.txt"), "java_heap": ["1G", "4G"],
        "java_active_processors": 2, "software_renderer_workers": 2,
        "cpu_quota": Path("/sys/fs/cgroup/cpu.max").read_text().strip(),
        "cgroup_memory_limit": Path("/sys/fs/cgroup/memory.max").read_text().strip(),
        "terrain": terrain,
    }
    inputs_path = report / "inputs.json"
    inputs_path.write_text(json.dumps(inputs, indent=2) + "\n")
    metadata = (version(cache, MINECRAFT), version(cache, NEOFORGE))
    parent, profile = metadata
    assets = cache / "assets"
    index = parent["assetIndex"]
    if not (assets / "objects").is_dir():
        raise ValueError("missing official asset cache")
    verified(assets, dict(index, path=f"indexes/{index['id']}.json"))
    with tempfile.TemporaryDirectory(prefix="techquest-control-", dir=report.parent) as temp:
        isolated = Path(temp)
        game = isolated / "client"
        native_dir = isolated / "natives"
        native_dir.mkdir()
        shutil.copytree(payload, game)
        shutil.copytree(world, game / "saves" / "transport-baseline")
        (game / ".techquest-vehicle-calibration").touch()
        options = game / "options.txt"
        lines = [line for line in options.read_text().splitlines()
                 if not line.startswith(("onboardAccessibility:", "pauseOnLostFocus:"))]
        options.write_text("\n".join([*lines, "onboardAccessibility:false", "pauseOnLostFocus:false"]) + "\n")
        classpath = libraries(cache / "libraries", metadata, native_dir)
        build_probe(cache, classpath, game, isolated / "classes")
        variables = {
            "natives_directory": str(native_dir), "launcher_name": "TechQuest-local-calibration",
            "launcher_version": "1", "classpath": os.pathsep.join(map(str, classpath)),
            "library_directory": str(cache / "libraries"), "classpath_separator": os.pathsep,
            "auth_player_name": "TechQuestCI", "version_name": NEOFORGE, "game_directory": str(game),
            "assets_root": str(assets), "assets_index_name": index["id"],
            "auth_uuid": "00000000000000000000000000000000", "auth_access_token": "0", "clientid": "",
            "auth_xuid": "", "user_type": "legacy", "version_type": "CI",
            "resolution_width": "960", "resolution_height": "600",
        }
        jvm = arguments(parent["arguments"]["jvm"] + profile["arguments"]["jvm"], variables)
        game_args = arguments(parent["arguments"]["game"] + profile["arguments"]["game"], variables)
        settings = [f"-Dtechquest.vehicleCalibration.output={report}", f"-Dtechquest.vehicleCalibration.case={case}",
                    f"-Dtechquest.vehicleCalibration.terrain={terrain}",
                    f"-Dtechquest.vehicleCalibration.repetitions={repeat}"]
        if origin is not None:
            settings.append(f"-Dtechquest.vehicleCalibration.origin={origin[0]},{origin[1]}")
        command = ["java", "-Xms1G", "-Xmx4G", "-XX:ActiveProcessorCount=2", *settings,
                   *jvm, profile["mainClass"], *game_args, "--width", "960", "--height", "600",
                   "--quickPlaySingleplayer", "transport-baseline"]
        if terrain != "legacy":
            inputs["route_origins"] = route_origins(origin, case, terrain)
            inputs["cache_at_launch"] = prepare_route_cache(game / "saves" / "transport-baseline",
                                                          inputs["route_origins"], terrain)
            inputs_path.write_text(json.dumps(inputs, indent=2) + "\n")
        try:
            capture(command, game, report, xvfb)
        finally:
            for suffix in ("jfr", "sparkprofile"):
                for path in game.rglob(f"*.{suffix}"):
                    shutil.copy2(path, report / path.name)
    if not (report / "trace.json").is_file():
        raise RuntimeError("control calibration produced no trace")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for path in ("cache", "payload", "mrpack", "world", "report"):
        parser.add_argument("--" + path, type=lambda value: Path(value).resolve(), required=True)
    parser.add_argument("--case", choices=("all", "GROUND", "AIR", "PROMAID"), default="all")
    parser.add_argument("--origin", nargs=2, type=int, metavar=("X", "Z"))
    parser.add_argument("--repeat", type=int, choices=(1, 2, 3), default=1)
    parser.add_argument("--terrain", choices=("legacy", "fresh", "cold", "warm"), default="legacy")
    parser.add_argument("--xvfb", default="Xvfb")
    args = parser.parse_args()
    if args.repeat > 1 and args.case == "all":
        parser.error("--repeat requires one explicit case")
    if args.terrain != "legacy" and (args.origin is None or args.repeat != 1):
        parser.error("terrain qualification needs explicit --origin and one run per JVM")
    if args.origin and any(abs(coordinate) > 20_000 for coordinate in args.origin):
        parser.error("route origin must be within 20,000 blocks of world center")
    run(args.cache, args.payload, args.mrpack, args.world, args.report, args.case, args.xvfb,
        args.origin, args.repeat, args.terrain)


if __name__ == "__main__":
    main()
