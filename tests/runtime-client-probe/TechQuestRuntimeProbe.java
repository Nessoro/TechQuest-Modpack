package org.techquest.ci;

import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Map;
import java.util.TreeMap;
import net.neoforged.api.distmarker.Dist;
import net.neoforged.fml.common.Mod;
import net.neoforged.neoforge.common.NeoForge;
import net.neoforged.neoforge.client.event.ClientTickEvent;

/** CI-only menu observer and tutorial input, excluded from the player pack. No world/server. */
@Mod(value = "techquest_runtime_probe", dist = Dist.CLIENT)
public final class TechQuestRuntimeProbe {
    private int stableTicks;
    private boolean recorded;
    private boolean skippedGuide;
    private boolean selectedVanilla;
    private String previousState = "";
    private final Path report = Path.of(System.getProperty("techquest.probe.dir"));

    public TechQuestRuntimeProbe() {
        NeoForge.EVENT_BUS.addListener(this::onTick);
    }

    private static String quote(Object value) {
        return "\"" + String.valueOf(value).replace("\\", "\\\\").replace("\"", "\\\"").replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t") + "\"";
    }

    private static Object option(Object options, String method) throws ReflectiveOperationException {
        Object instance = options.getClass().getMethod(method).invoke(options);
        return Class.forName("net.minecraft.client.OptionInstance").getMethod("get").invoke(instance);
    }

    private static Object configValue(Object config, String field) throws ReflectiveOperationException {
        Object value = config.getClass().getField(field).get(config);
        return value.getClass().getMethod("get").invoke(value);
    }

    private static int geometry(Object screen, String name) throws ReflectiveOperationException {
        var field = screen.getClass().getDeclaredField(name);
        field.setAccessible(true);
        return field.getInt(screen);
    }

    private static java.lang.reflect.Method mixedMethod(Class<?> type, String suffix) {
        var method = Arrays.stream(type.getDeclaredMethods())
            .filter(value -> value.getName().endsWith("$" + suffix))
            .findFirst().orElseThrow(() -> new IllegalStateException("Absent mixin method: " + suffix));
        method.setAccessible(true);
        return method;
    }

    private void observeHardcodedText() throws ReflectiveOperationException, java.io.IOException {
        var languageType = Class.forName("net.minecraft.locale.Language");
        var language = languageType.getMethod("getInstance").invoke(null);
        var templates = Class.forName("techquest.compat.localization.PromaidDisplayTemplates");
        var template = templates.getDeclaredMethod("translate", String.class, java.util.Set.class, languageType);
        template.setAccessible(true);
        var destination = "已让女仆飞往「家%1$s」";
        var patrol = java.util.Set.of("com.maidsmart.patrol.PatrolChartScreen");
        var values = new TreeMap<String, Object>();
        values.put("patrolTarget", template.invoke(null, destination, patrol, language));
        if (template.invoke(null, destination, java.util.Set.of("other.PlayerChat"), language) != null) {
            throw new IllegalStateException("Promaid screen template matched user chat");
        }
        var map = Class.forName("com.atsuishio.superbwarfare.client.map.SelectionBoxManager");
        var mapInstance = map.getField("INSTANCE").get(null);
        values.put("mapWidth", mixedMethod(map, "mapWidth").invoke(mapInstance, "宽: 12m"));
        values.put("mapLength", mixedMethod(map, "mapLength").invoke(mapInstance, "长: 34m"));
        var command = Class.forName("com.atsuishio.superbwarfare.command.LoiterCommandKt");
        var component = Class.forName("net.minecraft.network.chat.Component");
        var literal = component.getMethod("literal", String.class);
        var getString = component.getMethod("getString");
        values.put("loiterRaised", getString.invoke(mixedMethod(command, "appendRaised")
            .invoke(null, literal.invoke(null, ""), " §7(Y已自动抬升)")));
        values.put("loiterClearance", getString.invoke(mixedMethod(command, "appendTerrainClearance")
            .invoke(null, literal.invoke(null, ""), " §7(已自动抬升至地形+50)")));
        var ride = Class.forName("com.maidsmart.combat.RideBindManager");
        values.put("rideMounted", getString.invoke(mixedMethod(ride, "rideMounted")
            .invoke(null, "§a把她放上载具了～§f（家%1$s§f）")));
        values.put("rideUnbound", getString.invoke(mixedMethod(ride, "rideUnbound")
            .invoke(null, "家%1$s§7（已解除绑定，她留在座位上）§r")));
        var json = new StringBuilder("{");
        for (var entry : values.entrySet()) {
            if (json.length() > 1) json.append(',');
            json.append(quote(entry.getKey())).append(':').append(quote(entry.getValue()));
        }
        Files.writeString(report.resolve("hardcoded-values.json"), json.append("}\n"));
    }

    private void clickRectangle(Object screen, String x, String y, String width, String height, String action)
            throws ReflectiveOperationException, java.io.IOException {
        double px = geometry(screen, x) + geometry(screen, width) / 2.0;
        double py = geometry(screen, y) + geometry(screen, height) / 2.0;
        Object accepted = screen.getClass().getMethod("mouseClicked", double.class, double.class, int.class)
            .invoke(screen, px, py, 0);
        if (!Boolean.TRUE.equals(accepted)) throw new IllegalStateException("CI tutorial input was not accepted: " + action);
        Files.writeString(report.resolve("ui-actions.log"), action + "\n", StandardOpenOption.CREATE, StandardOpenOption.APPEND);
    }

    private void onTick(ClientTickEvent.Post event) {
        try {
            Class<?> type = Class.forName("net.minecraft.client.Minecraft");
            Object game = type.getMethod("getInstance").invoke(null);
            Object screen = type.getField("screen").get(game);
            boolean title = Class.forName("net.minecraft.client.gui.screens.TitleScreen").isInstance(screen);
            boolean overlay = type.getMethod("getOverlay").invoke(game) != null;
            String state = (screen == null ? "null" : screen.getClass().getName()) + ":overlay=" + overlay;
            if (!state.equals(previousState)) {
                Files.writeString(report.resolve("screen-state.txt"), state + "\n");
                System.out.println("TechQuest CI screen: " + state);
                previousState = state;
            }
            // Known non-license tutorial only, in the disposable CI profile. Geometry
            // was inspected in the hash-pinned Explosion Overhaul 0.2.3.0 JAR.
            if (!overlay && screen != null && screen.getClass().getName().equals("com.vinlanx.explosionoverhaul.client.GuideSlidesScreen")) {
                if (!skippedGuide && Files.exists(report.resolve("guide-before.png"))) {
                    clickRectangle(screen, "continueButtonX", "continueButtonY", "continueButtonWidth", "continueButtonHeight", "Explosion Overhaul: Skip Guide");
                    skippedGuide = true;
                }
                return;
            }
            if (!overlay && screen != null && screen.getClass().getName().equals("com.vinlanx.explosionoverhaul.client.FirstTimeScreen")) {
                if (!selectedVanilla && Files.exists(report.resolve("mode-before.png"))) {
                    clickRectangle(screen, "rightBoxX", "rightBoxY", "rightBoxW", "rightBoxH", "Explosion Overhaul: Vanilla-like (existing default, CI only)");
                    selectedVanilla = true;
                }
                return;
            }
            stableTicks = title && !overlay ? stableTicks + 1 : 0;
            if (!recorded && stableTicks >= 40) {
                Object options = type.getField("options").get(game);
                Class<?> keyMapping = Class.forName("net.minecraft.client.KeyMapping");
                var wanted = new HashSet<>(Arrays.asList(System.getProperty("techquest.probe.bindings").split(",")));
                var bindings = new TreeMap<String, String>();
                var modifiers = new TreeMap<String, String>();
                for (Object mapping : (Object[]) options.getClass().getField("keyMappings").get(options)) {
                    String name = (String) keyMapping.getMethod("getName").invoke(mapping);
                    if (wanted.contains(name)) {
                        Object key = keyMapping.getMethod("getKey").invoke(mapping);
                        bindings.put(name, (String) key.getClass().getMethod("getName").invoke(key));
                        modifiers.put(name, ((Enum<?>) keyMapping.getMethod("getKeyModifier").invoke(mapping)).name());
                    }
                }
                var entries = new StringBuilder();
                for (Map.Entry<String, String> entry : bindings.entrySet()) {
                    if (!entries.isEmpty()) entries.append(',');
                    entries.append(quote(entry.getKey())).append(':').append(quote(entry.getValue()));
                }
                var modifierEntries = new StringBuilder();
                for (Map.Entry<String, String> entry : modifiers.entrySet()) {
                    if (!modifierEntries.isEmpty()) modifierEntries.append(',');
                    modifierEntries.append(quote(entry.getKey())).append(':').append(quote(entry.getValue()));
                }
                String settings = "{\"renderDistance\":" + option(options, "renderDistance")
                    + ",\"simulationDistance\":" + option(options, "simulationDistance")
                    + ",\"maxFps\":" + option(options, "framerateLimit")
                    + ",\"graphics\":" + quote(option(options, "graphicsMode")) + "}";
                Class<?> physics = Class.forName("net.diebuddies.config.ConfigClient");
                String physicsSettings = "{\"maxPhysicsObjects\":" + physics.getField("maxPhysicsObjects").get(null)
                    + ",\"blockPhysicsRange\":" + physics.getField("blockPhysicsRange").get(null)
                    + ",\"cpuThreads\":" + physics.getField("cpuThreads").get(null)
                    + ",\"oceanPhysics\":" + physics.getField("oceanPhysics").get(null)
                    + ",\"liquidPhysics\":" + physics.getField("liquidPhysics").get(null)
                    + ",\"windPhysics\":" + physics.getField("windPhysics").get(null)
                    + ",\"showSetup\":" + physics.getMethod("shouldShowQuickSetup").invoke(null) + "}";
                Class<?> health = Class.forName("com.jahirtrap.healthindicator.init.ModConfig");
                Class<?> location = Class.forName("net.minecraft.resources.ResourceLocation");
                Class<?> plugins = Class.forName("snownee.jade.impl.config.PluginConfig");
                Object jade = plugins.getField("INSTANCE").get(null);
                Object healthId = location.getMethod("parse", String.class).invoke(null, "minecraft:entity_health");
                Object armorId = location.getMethod("parse", String.class).invoke(null, "minecraft:entity_armor");
                Object incoming = Class.forName("ua.zentix.incoming.IncomingConfig").getField("CLIENT").get(null);
                Object explosion = Class.forName("com.vinlanx.explosionoverhaul.Config").getField("CLIENT").get(null);
                String hud = "{\"position\":" + quote(health.getField("position").get(null))
                    + ",\"showHealth\":" + health.getField("showHealth").get(null)
                    + ",\"format\":" + quote(health.getField("healthTextFormat").get(null))
                    + ",\"jadeHealth\":" + plugins.getMethod("get", location).invoke(jade, healthId)
                    + ",\"jadeArmor\":" + plugins.getMethod("get", location).invoke(jade, armorId)
                    + ",\"concussionDuration\":" + configValue(explosion, "concussionDurationMultiplier")
                    + ",\"incomingScreenEffects\":" + configValue(incoming, "screenEffects")
                    + ",\"incomingCameraShake\":" + configValue(incoming, "cameraShake")
                    + ",\"incomingTinnitus\":" + configValue(incoming, "nukeTinnitus") + "}";
                String localeKeys = System.getProperty("techquest.probe.locale.keys", "");
                if (!localeKeys.isEmpty()) {
                    Class<?> languageType = Class.forName("net.minecraft.locale.Language");
                    Object language = languageType.getMethod("getInstance").invoke(null);
                    var values = new StringBuilder();
                    for (String key : localeKeys.split(",")) {
                        if (!values.isEmpty()) values.append(',');
                        Object translated = languageType.getMethod("getOrDefault", String.class, String.class).invoke(language, key, key);
                        if ("fml.menu.mods.info.description.promaid".equals(key)) {
                            var fml = Class.forName("net.neoforged.fml.i18n.FMLTranslations");
                            var fallback = (java.util.function.Supplier<String>) () -> key;
                            Object modListText = fml.getMethod("getPattern", String.class, java.util.function.Supplier.class)
                                    .invoke(null, key, fallback);
                            if (!translated.equals(modListText)) {
                                throw new IllegalStateException("Mod List did not load the Promaid description");
                            }
                        }
                        values.append(quote(key)).append(':').append(quote(translated));
                    }
                    Files.writeString(report.resolve("locale-values.json"), "{" + values + "}\n");
                }
                var literals = report.resolve("promaid-literal-inputs.txt");
                if (Files.exists(literals)) {
                    var gameLanguage = type.getMethod("getLanguageManager").invoke(game);
                    String selected = (String) gameLanguage.getClass().getMethod("getSelected").invoke(gameLanguage);
                    Files.writeString(report.resolve("selected-language.txt"), selected);
                    var translator = Class.forName("com.maidsmart.i18n.PromaidI18n").getMethod("tr", String.class);
                    var values = new StringBuilder();
                    for (String encoded : Files.readAllLines(literals)) {
                        String input = new String(java.util.Base64.getDecoder().decode(encoded),
                                java.nio.charset.StandardCharsets.UTF_8);
                        if (!values.isEmpty()) values.append(',');
                        values.append(quote(input)).append(':').append(quote(translator.invoke(null, input)));
                    }
                    Files.writeString(report.resolve("promaid-literal-values.json"), "{" + values + "}\n");
                    observeHardcodedText();
                }
                Files.writeString(report.resolve("ready.tmp"),
                    "{\"screen\":\"TitleScreen\",\"overlay\":false,\"stable_ticks\":40,"
                    + "\"world_loaded\":false,\"scope\":\"client main menu only\","
                    + "\"options\":" + settings + ",\"bindings\":{" + entries
                    + "},\"modifiers\":{" + modifierEntries + "},\"physics\":" + physicsSettings
                    + ",\"hudBlast\":" + hud + "}\n");
                Files.move(report.resolve("ready.tmp"), report.resolve("ready.json"), StandardCopyOption.ATOMIC_MOVE);
                recorded = true;
            }
            if (recorded && Files.exists(report.resolve("stop"))) {
                type.getMethod("stop").invoke(game);
            }
        } catch (ReflectiveOperationException | java.io.IOException failure) {
            throw new IllegalStateException("TechQuest CI runtime observer failed", failure);
        }
    }
}
