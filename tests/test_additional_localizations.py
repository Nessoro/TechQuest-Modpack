"""Offline checks for TechQuest's client localization overlays."""
import importlib.util
import io
import json
import re
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPAT = ROOT / "compat" / "techquest-compat"
SPEC = importlib.util.spec_from_file_location("techquest_build", ROOT / "build_pack.py")
builder = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(builder)

LOCALE_COUNTS = {
    "maid_smart": 744,
    "touhou_little_maid": 4,
    "ae2": 7,
    "aether": 163,
    "apothic_enchanting": 19,
    "apothic_spawners": 5,
    "apotheosis": 63,
    "apothic_attributes": 11,
    "aquamirae": 30,
    "appleskin": 10,
    "artifacts": 59,
    "balm": 36,
    "betterzoom": 49,
    "cataclysm": 60,
    "betterstrongholds": 5,
    "bosses_of_mass_destruction": 2,
    "betterblockz": 1748,
    "bookshelf": 200,
    "create": 21,
    "controlling": 2,
    "curios": 4,
    "deeperdarker": 62,
    "dimstorage": 9,
    "dynamic_fps": 23,
    "dungeons_arise": 14,
    "entityculling": 7,
    "critical_strike": 18,
    "ftbultimine": 20,
    "ftblibrary": 4,
    "fragmentum": 17,
    "fluidic_tanks": 24,
    "ic2": 1336,
    "irons_patreon_lib": 2,
    "irons_lib": 77,
    "immersiveengineering": 899,
    "irons_spellbooks": 171,
    "jade": 129,
    "jei": 642,
    "lionfishapi": 4,
    "mekanism": 3239,
    "mekanismgenerators": 364,
    "minecraft": 1,
    "modernfix": 34,
    "moreculling": 4,
    "modern_industrialization": 49,
    "mowziesmobs": 478,
    "legendary_monsters": 162,
    "naturalist": 62,
    "guideme": 36,
    "oritech": 4,
    "wands": 207,
    "inventoryessentials": 49,
    "litematica": 1,
    "openpartiesandclaims": 703,
    "patchouli": 3,
    "physicsmod": 19,
    "puffish_skills": 9,
    "prettypipes": 41,
    "refinedstorage": 10,
    "sophisticatedbackpacks": 2,
    "sophisticatedcore": 30,
    "sophisticatedstorage": 169,
    "supermartijn642corelib": 1,
    "superbwarfare": 52,
    "trashcans": 2,
    "xaeroworldmap": 338,
    "xaerobetterpvp": 1,
    "yungsapi": 2,
    "xaerominimap": 77,
    "waystones": 269,
    "twisted_mobs": 113,
    "techquest_compat": 379,
}


class AdditionalTranslationTests(unittest.TestCase):
    def test_small_locale_patches_have_expected_coverage_and_valid_strings(self):
        for namespace, expected in LOCALE_COUNTS.items():
            with self.subTest(namespace=namespace):
                path = COMPAT / "assets" / namespace / "lang" / "ru_ru.json"
                with path.open(encoding="utf-8") as file:
                    data = json.load(file)
                self.assertEqual(len(data), expected)
                self.assertTrue(all(
                    isinstance(key, str) and isinstance(text, str)
                    for key, text in data.items()))
                self.assertFalse(any(
                    "\x00" in text or "\r" in text for text in data.values()))

    def test_original_brand_names_and_placeholders_are_preserved(self):
        betterzoom = json.loads((COMPAT / "assets/betterzoom/lang/ru_ru.json").read_text(encoding="utf-8"))
        ftb = json.loads((COMPAT / "assets/ftbultimine/lang/ru_ru.json").read_text(encoding="utf-8"))
        guideme = json.loads((COMPAT / "assets/guideme/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertEqual(betterzoom["key.categories.betterzoom"], "Better Zoom")
        self.assertIn("Better Zoom", betterzoom["betterzoom.hint.settings"])
        self.assertIn("%s", betterzoom["betterzoom.hint.settings"])
        self.assertIn("FTB Ultimine", ftb["ftbultimine.modifier.cooldown"])
        self.assertIn("%s", guideme["guideme.guidebook.HoldToShow"])
        ic2 = json.loads((COMPAT / "assets/ic2/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertEqual(ic2["block.ic2.advanced_machine"], "Корпус усовершенствованного механизма")
        self.assertEqual(ic2["block.ic2.generator"], "Генератор")
        self.assertIn("EU/t", ic2["ic2.NuclearReactor.gui.info.EUoutput"])
        self.assertEqual(ic2["ic2.crop.seed_bag.plant"], "Растение: %s")
        self.assertEqual(ic2["ic2.generic.text.amount"], "Объём жидкости: %s mB")
        self.assertEqual(ic2["ic2.tooltip.upgrade.overclocker.power"], "Повысить энергопотребление до %1$s%%")
        self.assertIn("3 × 3", ic2["ic2.gravi.drill.mode.3"])
        jei = json.loads((COMPAT / "assets/jei/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertIn("JEI", jei["jei.tooltip.config"])
        self.assertEqual(jei["jei.config.client.bookmarkList.bookmarkPreviewMode.value.DISABLED"], "Выключено")
        blockz = json.loads((COMPAT / "assets/betterblockz/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertEqual(blockz["block.betterblockz.agon_blockz_0"], "Agon — цвет: белый")
        self.assertIn("§e[Shift]§7", blockz["item.betterblockz.auto_placer.tooltip"])
        self.assertIn("%s", blockz["item.betterblockz.omni_spade.shift.line4"])
        mekanism = json.loads((COMPAT / "assets/mekanism/lang/ru_ru.json").read_text(encoding="utf-8"))
        create = json.loads((COMPAT / "assets/create/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertEqual(create["create.schedule.condition.time_of_day.digital_format"],
                         "%1$s:%3$s %4$s")
        self.assertEqual(mekanism["constants.mekanism.mod_name"], "Mekanism")
        self.assertIn("MekaSuit", mekanism["configuration.mekanism.client.hud.mekasuit.energy_bar.tooltip"])
        self.assertIn("Vein Mining", mekanism["configuration.mekanism.gear.disassembler.vein_mining.tooltip"])
        self.assertIn("mB/t", mekanism["configuration.mekanism.gear.canteen.transfer_rate.tooltip"])
        self.assertIn("MekaSuit", mekanism["configuration.mekanism.gear.meka_suit.capacity.energy.tooltip"])
        self.assertIn("mB/t", mekanism["configuration.mekanism.gear.meka_suit.jetpack.transfer_rate.tooltip"])
        self.assertIn("mekanism:mekasuit_absorption", mekanism["configuration.mekanism.gear.meka_suit.damage_absorption.unspecified.tooltip"])
        generators = json.loads((COMPAT / "assets/mekanismgenerators/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertEqual(generators["configuration.mekanismgenerators.server.fission.meltdowns.enabled"],
                         "Включено")
        self.assertIn("mB/t", generators["configuration.mekanismgenerators.server.hohlraum.fill_rate.tooltip"])
        self.assertIn("%2$s", generators["death.attack.mekanismgenerators.fusion.player"])
        self.assertIn("Mekanism: Generators", generators["mekanismgenerators.configuration.title"])
        self.assertIn("Extended Vein Mining", mekanism["configuration.mekanism.gear.meka_tool.extended_vein.tooltip"])
        self.assertIn("mB/t", mekanism["configuration.mekanism.gear.scuba_tank.fill_rate.tooltip"])
        self.assertEqual(mekanism["configuration.mekanism.gear.meka_tool.energy_usage.silk"],
                         "Шёлковое касание")
        self.assertIn("FE/RF", mekanism["configuration.mekanism.general.energy_conversion.blacklist.fluxnetworks.tooltip"])
        self.assertIn("mB/t", mekanism["configuration.mekanism.general.fill_rate.chemical.tooltip"])
        self.assertIn("mekanism", mekanism["configuration.mekanism.general.cardboard.mod_blacklist.tooltip"])
        immersive = json.loads((COMPAT / "assets/immersiveengineering/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertEqual(immersive["block.minecraft.banner.immersiveengineering.hammer.black"],
                         "Молот (чёрный)")
        self.assertEqual(immersive["advancement.immersiveengineering.mb_cokeoven.desc"],
                         "Постройте коксовую печь")
        self.assertIn("%1$s", immersive["gui.immersiveengineering.config.radio_tower.range_m"])
        self.assertEqual(immersive["manual.immersiveengineering.electrical_grids"],
                         "Электрические сети")
        self.assertEqual(immersive["block.immersiveengineering.concrete_reinforced"],
                         "Армированный бетон")
        self.assertEqual(immersive["ie.manual.entry.minerals_desc"].count("%"), 3)
        self.assertIn("%3$s", immersive["ie.manual.entry.minerals_desc"])
        self.assertEqual(immersive["desc.immersiveengineering.info.coresample.noTimestamp"],
                         "Время взятия образца неизвестно")
        self.assertEqual(immersive["desc.immersiveengineering.info.colour"], "Цвет: ")
        self.assertEqual(immersive["desc.immersiveengineering.info.durability"], "Прочность:")
        self.assertEqual(immersive["desc.immersiveengineering.info.bullet.flareColour"],
                         "Цвет сигнального огня: ")
        oritech = json.loads((COMPAT / "assets/oritech/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertEqual(oritech["tooltip.oritech.mode_sided_top"], ": только ввод\\n".replace("\\n", "\n"))
        self.assertEqual(oritech["tooltip.oritech.mode_sided_bottom"], ": только вывод\\n".replace("\\n", "\n"))
        self.assertEqual(immersive["item.immersiveengineering.bullet_armor_piercing"],
                         "Бронебойный патрон")
        self.assertEqual(immersive["chat.immersiveengineering.info.conveyor.stacksize"],
                         "Извлекать %1$s предметов в секунду")
        self.assertIn("%2$s", immersive["ie.manual.entry.minerals.biomes"])
        self.assertIn("§m6§r", immersive["desc.immersiveengineering.flavour.revolver.einhorn"])
        open_claims = json.loads((COMPAT / "assets/openpartiesandclaims/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertIn("%3$s", open_claims["gui.xaero_claims_claimed_at"])
        self.assertIn("%3$s", open_claims["gui.xaero_claims_anchored_at"])
        self.assertIn("%7$s", open_claims["gui.xaero_claims_claim_command_area_start"])
        self.assertIn("/oclaims anchor", open_claims["gui.xaero_claims_claim_not_within_anchor_range"])
        self.assertIn("%6$s", open_claims["gui.xaero_claims_forceload_command_area_start"])
        self.assertIn("%3$s", open_claims["gui.xaero_claims_transfer_target_message"])
        self.assertIn("%1$d", open_claims["gui.xaero_pac_config_create_sub_id_rules"])
        self.assertIn("confirm", open_claims["gui.xaero_pac_config_delete_group_confirmation_request"])
        self.assertIn("%3$s", open_claims["gui.xaero_claims_transfer_target_anchor_limit"])
        self.assertIn("%1$s", open_claims["gui.xaero_pac_player_config_playerConfig.claims.protection.exceptions.groups.entity.entityAttackAccess"])
        self.assertEqual(open_claims["gui.xaero_pac_ui_player_config_player_groups_group_id_allowed_chars2"],
                         "a-z, A-Z, 0-9, - или _, без пробелов")
        pipes = json.loads((COMPAT / "assets/prettypipes/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertEqual(pipes["dir.prettypipes.all"], "Все стороны")
        self.assertIn("§o", pipes["info.prettypipes.insert_unstacked.description"])
        self.assertEqual(pipes["info.prettypipes.million"], "%sM")
        self.assertEqual(pipes["item_group.prettypipes.tab"], "Pretty Pipes")
        bookshelf = json.loads((COMPAT / "assets/bookshelf/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertEqual(bookshelf["day.bookshelf.monday"], "Понедельник")
        xaero = json.loads((COMPAT / "assets/xaeroworldmap/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertIn("карты", xaero["effect.xaeroworldmap.no_cave_maps"])
        self.assertIn("%1$s", xaero["gui.xaero_wm_ceiling"])
        self.assertIn("%1$s", xaero["gui.xaero_pac_requested_large_claim"])
        self.assertIn("Enter", xaero["gui.xaero_hop_field_tooltip"])
        minimap = json.loads((COMPAT / "assets/xaerominimap/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertEqual(minimap["gui.xaero_default_waystone_name"], "Камень пути")
        self.assertIn("%1$s", minimap["gui.xaero_minimap_redirect_item"])
        self.assertIn("%3$s", minimap["gui.xaero_waypoint_shared_dimension2"])
        self.assertIn("Waystones", minimap["gui.xaero_box_discovered_waystone_waypoints"])
        self.assertEqual(minimap["gui.xaero_unit_ms"], "мс")
        waystones = json.loads((COMPAT / "assets/waystones/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertEqual(waystones["gui.waystones.waystone_selection.item_requirement"],
                         "Стоимость предметами: %d %s")
        self.assertEqual(waystones["commands.waystones.cooldown.set.success.multiple"],
                         "Перезарядка %s установлена на %d секунд для %d игроков")
        self.assertIn("{Biome}", waystones["waystones.configuration.worldGen.nameGenerationTemplate.tooltip"])
        self.assertIn("BlueMap", waystones["waystones.configuration.blueMap.enabled.tooltip"])
        self.assertEqual(waystones["chat.waystones.teleport_failed"],
                         "Телепортация не удалась.")
        sc = json.loads((COMPAT / "assets/sophisticatedcore/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertEqual(sc["sophisticatedcore.configuration.sortButtonsPosition.hidden"], "Скрыть")
        self.assertEqual(sc["tooltip.sophisticatedcore.linked_storage.primary_named"], "%s (%s)")
        self.assertIn("sophisticatedbackpacks:smelting_upgrade|true",
                      sc["sophisticatedcore.configuration.enabledItems.tooltip"])
        ss = json.loads((COMPAT / "assets/sophisticatedstorage/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertEqual(ss["gui.sophisticatedstorage.upgrades.buttons.refill_input"], "Пополнять входные слоты")
        for name in ("barrel", "chest", "copper_barrel", "iron_chest",
                     "limited_barrel_1", "limited_netherite_barrel_4"):
            label = ss[f"block.sophisticatedstorage.{name}"]
            self.assertEqual(label.count("%s"), 2, (name, label))
        self.assertEqual(ss["block.sophisticatedstorage.barrel"], "%s%sбочка")
        self.assertEqual(ss["block.sophisticatedstorage.limited_netherite_barrel_4"],
                         "Ограниченная %s%sнезеритовая бочка IV")
        self.assertEqual(ss["sophisticatedstorage.configuration.limitedNetheriteBarrel4"],
                         "Ограниченная незеритовая бочка IV")
        self.assertEqual(ss["item.sophisticatedstorage.stack_upgrade_tier_1_to_tier_5_conversion"],
                         "Преобразование улучшения стопки: I → V")
        artifacts = json.loads((COMPAT / "assets/artifacts/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertEqual(artifacts["artifacts.tooltip.plus_mob_effect_chance"], "+%s (%s%%)")
        self.assertIn("Curios", artifacts["artifacts.tooltip.missing_dependency"])
        dynamic = json.loads((COMPAT / "assets/dynamic_fps/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertIn("F3", dynamic["config.dynamic_fps.battery_indicator_debug"])
        deeper = json.loads((COMPAT / "assets/deeperdarker/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertEqual(deeper["tooltips.deeperdarker.sculk_transmitter.location_level"], "Измерение: %s")
        modern = json.loads((COMPAT / "assets/modernfix/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertIn("Redirector", modern["modernfix.redirector_installed"])
        self.assertIn("JVM", modern["modernfix.option.mixin.bugfix.buffer_builder_leak"])
        jade = json.loads((COMPAT / "assets/jade/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertEqual(jade["jade.access.block.facing"], "Направление: %s")
        self.assertEqual(jade["config.jade.key_name_n_bind_2"], "[%s] (сейчас %s, %s)")
        self.assertIn("${SHOW_OVERLAY}", jade["config.jade.display_mode_toggle_desc"])
        self.assertIn("{1,choice,", jade["jade.access.slime.size"])
        self.assertEqual(jade["jade.fluid.with_capacity"], "%s / %s")

        irons = json.loads((COMPAT / "assets/irons_lib/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertEqual(irons["attribute.name.irons_lib.crit_damage"], "Критический урон")
        self.assertIn("%s", irons["tooltip.irons_lib.transmog_title"])
        self.assertIn("Patreon", irons["block.irons_lib.transmog_table"])
        twisted = json.loads((COMPAT / "assets/twisted_mobs/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertEqual(twisted["entity.twisted_mobs.goliath"], "Голиаф")
        self.assertEqual(twisted["item.twisted_mobs.goliath_egg"], "Яйцо призыва: Голиаф")
        self.assertEqual(twisted["block.twisted_mobs.infested_tnt"], "Заражённый динамит")
        fragmentum = json.loads((COMPAT / "assets/fragmentum/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertEqual(fragmentum["config.fragmentum.format.percentage"], "%s%%")
        self.assertIn("/reload", fragmentum["config.fragmentum.anyReloadWrapper"])
        self.assertEqual(fragmentum["config.fragmentum.format.potency.3"], "VI")
        lionfish = json.loads((COMPAT / "assets/lionfishapi/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertIn("OptiFine", lionfish["gui.lionfishapi.optifine.message"])
        self.assertIn("Oculus", lionfish["gui.lionfishapi.optifine.oculussuggestions"])
        mowzie = json.loads((COMPAT / "assets/mowziesmobs/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertEqual(mowzie["itemGroup.mowziesmobs.creativeTab"], "Mowzie's Mobs")
        self.assertIn("LudoCrypt", mowzie["jukebox_song.mowziesmobs.14"])
        patchouli = json.loads((COMPAT / "assets/patchouli/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertEqual(patchouli["patchouli.networking.reload_contents.failed"],
                         "Не удалось перезагрузить содержимое %S")
        ae2 = json.loads((COMPAT / "assets/ae2/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertEqual(ae2["gui.ae2.Resume"], "Возобновить")
        yungs = json.loads((COMPAT / "assets/yungsapi/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertIn("YUNG", yungs["dataPack.yungsapi.locate_replacer.name"])
        backpack = json.loads((COMPAT / "assets/sophisticatedbackpacks/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertIn("рюкзаком", backpack["commands.sophisticatedbackpacks.template.unsupported_host"])
        self.assertIn("%1$s", mekanism["constants.mekanism.error.packet.invalid"])
        self.assertIn("waterSourceConversion",
                      mekanism["configuration.mekanism.general.pump.infinite_fluids.tooltip"])
        self.assertIn("mB/t", mekanism["configuration.mekanism.tier.transmitter.chemical.basic.rate.tooltip"])
        self.assertIn("чанках", mekanism["configuration.mekanism.world.retrogen.tooltip"])
        self.assertEqual(mekanism["mekanism.configuration.title"], "Настройки Mekanism")
        self.assertIn("джоулях", mekanism["configuration.mekanism.storage.teleporter.energy.tooltip"])
        self.assertIn("джоулях", mekanism["configuration.mekanism.usage.stabilizer.energy.tooltip"])

        aether = json.loads((COMPAT / "assets/aether/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertIn("%s", aether["aether.banned_item"])
        self.assertIn("Солнечный дух", aether["lore.block.aether.hellfire_stone"])
        self.assertIn("восемь прыжков", aether["lore.item.aether.black_moa_egg"])
        cataclysm = json.loads((COMPAT / "assets/cataclysm/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertEqual(cataclysm["death.attack.cataclysm.storm_bringer"], "%s был настигнут %s")
        self.assertIn("[SHIFT]", cataclysm["item.cataclysm.shift_desc"])
        warfare = json.loads((COMPAT / "assets/superbwarfare/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertEqual(warfare["item.superbwarfare.ammo_supplier.supply"], "%1$s +%2$s")
        self.assertIn("%1$s", warfare["tips.superbwarfare.modify_result.entity_tag"])
        self.assertEqual(warfare["item.superbwarfare.ak_47"], "AK-47")
        enchanting = json.loads((COMPAT / "assets/apothic_enchanting/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertIn("%s", enchanting["gui.apothic_enchanting.enchant.eterna.limited"])
        self.assertEqual(enchanting["text.apothic_enchanting.star_prefix"], "🌟 ")
        spawners = json.loads((COMPAT / "assets/apothic_spawners/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertEqual(spawners["misc.apothic_spawners.on"], "%s: вкл.")
        dimstorage = json.loads((COMPAT / "assets/dimstorage/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertIn("DimChest", dimstorage["message.dimstorage.bind_dimchest"])
        self.assertEqual(jei["jei.config.client.advanced.lowMemorySlowSearchEnabled"],
                         "Уменьшить расход памяти при поиске")
        self.assertIn("mekanism.bypass_security",
                      mekanism["configuration.mekanism.general.security.ops_bypass.tooltip"])
        self.assertIn("mB/t", mekanism["configuration.mekanism.general.misc.rate.sna.tooltip"])
        self.assertIn("waterSourceConversion",
                      mekanism["configuration.mekanism.general.pump.infinite_fluids.tooltip"])

        iron_spells = json.loads((COMPAT / "assets/irons_spellbooks/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertIn("%3$s", iron_spells["death.attack.irons_spellbooks.summon_swords.item"])
        self.assertIn("override", iron_spells["commands.irons_spellbooks.config.cant_override"])
        self.assertEqual(iron_spells["potion.potency.8"], "XIII")
        self.assertIn("чёрную дыру", iron_spells["spell.irons_spellbooks.gravity_fissure.guide"].lower())
        apotheosis = json.loads((COMPAT / "assets/apotheosis/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertIn("%s", apotheosis["affix.apotheosis:boots/ability/unhurried.desc"])
        self.assertEqual(apotheosis["tier_augment.apotheosis.damage_reduction"], "+%s%% сопротивление: %s")
        aquamirae = json.loads((COMPAT / "assets/aquamirae/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertIn("§fVANILLA§7", aquamirae["config.aquamirae.option.difficulty.desc"])
        self.assertIn("/reload", aquamirae["config.aquamirae.descWithAnyReload"])
        skills = json.loads((COMPAT / "assets/puffish_skills/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertIn("%3$s", skills["command.puffish_skills.level.get.success"])
        curios = json.loads((COMPAT / "assets/curios/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertEqual(curios["gui.curios.page"], "Страница %d / %d")
        self.assertIn("§6", aquamirae["config.aquamirae.descWithWorldReload"])
        legendary = json.loads((COMPAT / "assets/legendary_monsters/lang/ru_ru.json").read_text(encoding="utf-8"))
        self.assertEqual(legendary["entity.legendary_monsters.the_obliterator"], "Уничтожитель")
        self.assertIn("§7", legendary["item.legendary_monsters.atom_splitter1"])
        self.assertIn("%s", legendary["death.attack.legendary_monsters.shadow"])
        self.assertEqual(iron_spells["death.attack.blood_magic"],
                         "%1$s был убит магией крови %2$s")
        self.assertEqual(iron_spells["death.attack.irons_spellbooks.divine_smite"],
                         "%1$s был поражён божественной карой %2$s")
        self.assertIn("%s", apotheosis["text.apotheosis.touched_by_malice"])
        self.assertIn("%s", artifacts["artifacts.tooltip.ability.retaliation_effects.thorns.chance"])
        self.assertIn("%s", skills["command.puffish_skills.no_experience"])

        self.assertIn("%s", dimstorage["gui.dimstorage.amount"])
        self.assertIn("%s", warfare["weapon.superbwarfare.30mm_cannon"])
        self.assertIn("%s", warfare["weapon.superbwarfare.fim_92_missile"])
        self.assertIn("%s", ae2["chat.ae2.ChannelModeCurrent"])
        self.assertEqual(ae2["theoneprobe.ae2.channels"], "Каналы: %d")
        self.assertIn("%s", spawners["info.apothic_spawners.capturing"])
        self.assertIn("%s", waystones["container.waystones.waystone_settings"])
        self.assertEqual(mekanism["multiblock.mekanism.invalid_inner"],
                         "Недопустимое внутреннее пространство: %1$s; обнаружено %2$s")




    def test_compatibility_jar_contains_every_localization(self):
        with zipfile.ZipFile(io.BytesIO(builder.compatibility_jar())) as jar:
            self.assertIsNone(jar.testzip())
            for namespace, expected in LOCALE_COUNTS.items():
                with self.subTest(namespace=namespace):
                    path = f"assets/{namespace}/lang/ru_ru.json"
                    self.assertIn(path, jar.namelist())
                    self.assertEqual(len(json.loads(jar.read(path))), expected)


    def test_localization_source_licenses_are_embedded(self):
        expected = {
            "THIRD_PARTY_LICENSES/MOWZIES_MOBS_LICENSE.txt",
            "THIRD_PARTY_LICENSES/MINWIX_MIT.txt",
            "THIRD_PARTY_LICENSES/PROMAID_MIT.txt",
            "THIRD_PARTY_LICENSES/XAERO_RU_CC-BY-SA-4.0.txt",
            "THIRD_PARTY_LICENSES/README.md",
        }
        with zipfile.ZipFile(io.BytesIO(builder.compatibility_jar())) as jar:
            self.assertTrue(expected.issubset(set(jar.namelist())))
            self.assertIn(b"Creative Commons", jar.read("THIRD_PARTY_LICENSES/XAERO_RU_CC-BY-SA-4.0.txt"))


if __name__ == "__main__":
    unittest.main()
