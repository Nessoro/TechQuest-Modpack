#!/usr/bin/env python3
"""Verify linkage and the relevant methods in the hash-pinned boss JARs."""
import argparse
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAT = "com.github.L_Ender.cataclysm.entity."
IA = CAT + "InternalAnimationMonster."
ANCESTOR = IA + "Internal_Animation_Monster"
PARENT = IA + "IABossMonsters.IABoss_monster"
MONSTROSITY = IA + "IABossMonsters.NewNetherite_Monstrosity.Netherite_Monstrosity_Entity"
PART = MONSTROSITY.removesuffix("_Entity") + "_Part"
ANIMATED = CAT + "AnimationMonster.BossMonsters."
LEGENDARY = "net.miauczel.legendary_monsters.entity.ModEntities"
HURT = "(Lnet/minecraft/world/damagesource/DamageSource;F)Z"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def disassemble(jar, name):
    return subprocess.check_output(
        ["javap", "-p", "-s", "-c", "-classpath", str(jar), name], text=True,
    )


def method(disassembly, signature):
    for block in disassembly.split("\n\n"):
        if any(line.startswith("  ") and signature in line for line in block.splitlines()[:2]):
            return block
    raise RuntimeError(f"Method not found: {signature}")


def audit(jars):
    locks = json.loads((ROOT / "modlist.json").read_text(encoding="utf-8"))["modrinth_lock"]
    cat, legendary = (jars[0] / locks[project]["filename"] for project in ("46KJle7n", "9d9Bkqva"))
    for project, version in (("46KJle7n", "PsPYpoCC"), ("9d9Bkqva", "zkH9rSlF")):
        pin = locks[project]
        require(pin["version_id"] == version, f"Re-audit bytecode for a new {project} pin")
        for directory in jars:
            jar = directory / pin["filename"]
            with jar.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha512").hexdigest()
            require(digest == pin["sha512"], f"Pinned hash mismatch: {jar}")
        print(f"{project} {version}: SHA-512 {digest} ({len(jars)} mod directories)")

    ancestor = disassemble(cat, ANCESTOR)
    parent = disassemble(cat, PARENT)
    boss = disassemble(cat, MONSTROSITY)
    part = disassemble(cat, PART)
    require("public int getAttackState();\n    descriptor: ()I" in ancestor,
            "Attack state getter must link to its public declaring class")
    require(f"extends {ANCESTOR} " in parent and "public int getAttackState();" not in parent,
            "Unexpected IA parent hierarchy or attack state declaration")
    require(f"extends {PARENT} " in boss, "Unexpected Netherite Monstrosity superclass")

    parent_hurt = method(parent, "boolean hurt(net.minecraft.world.damagesource.DamageSource, float);")
    require(f"descriptor: {HURT}" in parent_hurt
            and parent_hurt.count("java/lang/Math.min:(FF)F") == 1
            and "calculateRange:(Lnet/minecraft/world/damagesource/DamageSource;)D" in parent_hurt
            and "// double -1.0d" in parent_hurt,
            "Unexpected IA parent hurt cap or range injection sites")
    require("ModTag.BYPASSES_HURT_TIME:" in parent_hurt and "Field damageBucket:F" in parent_hurt,
            "Unexpected IA damage bucket gate")

    body = method(boss, "boolean hurt(net.minecraft.world.damagesource.DamageSource, float);")
    parts = method(boss, "boolean hurtParts(")
    delegation = PARENT.replace(".", "/") + ".hurt:" + HURT
    require(delegation in body and delegation in parts and "getAttackState:()I" in body
            and "iconst_4" in body and "BYPASSES_INVULNERABILITY:" in body,
            "Monstrosity body and part must reach the IA parent through their original paths")
    require("Field headPart:" in parts and "// float 1.5f" in parts
            and "hurtParts:" in method(part, "boolean hurt(net.minecraft.world.damagesource.DamageSource, float);"),
            "Unexpected multipart delegation or head damage multiplier")

    leviathan = disassemble(cat, ANIMATED + "The_Leviathan.The_Leviathan_Entity")
    leviathan_hurt = method(leviathan, "boolean hurt(net.minecraft.world.damagesource.DamageSource, float);")
    require(all(reference in leviathan_hurt for reference in
                ("ImmuneOutofWater:", "getEyeInFluidType:", "Field LEVIATHAN_PHASE2:", "LLibrary_Boss_Monster.hurt:")),
            "Unexpected Leviathan vulnerability checks")
    guardian = disassemble(cat, ANIMATED + "Ender_Guardian_Entity")
    require("getDeathAnimation();" in guardian and "onDeathAIUpdate();" in guardian,
            "Unexpected Ender Guardian death animation declarations")

    with zipfile.ZipFile(legendary) as jar:
        metadata = jar.read("META-INF/neoforge.mods.toml").decode("utf-8")
    require('modId="legendary_monsters"' in "".join(metadata.split())
            and any(line.endswith("// String the_obliterator")
                    for line in disassemble(legendary, LEGENDARY).splitlines()),
            "Expected exact legendary_monsters:the_obliterator registry ID")
    print("PASS: pinned IA linkage, Monstrosity cap/range and multipart, Leviathan gates, "
          "Ender Guardian death methods and Obliterator registry ID")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mod_directory", nargs="*", type=Path,
                        default=[ROOT / "output" / side / "mods" for side in ("client", "server")])
    audit(parser.parse_args().mod_directory)
