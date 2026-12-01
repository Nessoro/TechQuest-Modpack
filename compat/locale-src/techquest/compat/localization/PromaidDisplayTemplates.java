package techquest.compat.localization;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.IllegalFormatException;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.regex.Pattern;
import java.util.stream.Collectors;
import net.minecraft.locale.Language;

public final class PromaidDisplayTemplates {
    private static final StackWalker STACK = StackWalker.getInstance();
    private static final String PREFIX = "techquest_compat.promaid.template.";
    private static final String SOURCE = "/techquest/compat/promaid-templates.tsv";
    private static final int MAX_DISPLAY_LENGTH = 2048;

    private PromaidDisplayTemplates() {}

    // Called by the pinned display hook. A matching stock phrase in chat or in
    // a player-supplied name outside the stock screen does not use this table.
    public static String translate(String input) {
        if (input.length() > MAX_DISPLAY_LENGTH) return null;
        Set<String> screens = STACK.walk(frames -> frames.map(StackWalker.StackFrame::getClassName)
            .filter(name -> name.startsWith("com.maidsmart.") && !name.startsWith("com.maidsmart.i18n."))
            .collect(Collectors.toSet()));
        if (screens.isEmpty()) return null;
        return translate(input, screens, Language.getInstance());
    }

    static String translate(String input, Set<String> screens, Language language) {
        if (input.length() > MAX_DISPLAY_LENGTH) return null;
        for (PromaidDisplayTemplate template : TABLE) {
            if (!hasOrigin(template.screens(), screens)) continue;
            var match = template.pattern().matcher(input);
            if (!match.matches()) continue;
            String value = language.getOrDefault(template.key(), template.key());
            if (value.equals(template.key())) return null;
            var arguments = new Object[match.groupCount()];
            for (int index = 0; index < arguments.length; index++) {
                arguments[index] = match.group(index + 1);
            }
            try {
                return String.format(Locale.ROOT, value, arguments);
            } catch (IllegalFormatException invalidResourceOverride) {
                return null;
            }
        }
        return null;
    }

    private static boolean hasOrigin(String[] expected, Set<String> actual) {
        for (String screen : expected) {
            if (actual.contains(screen)) return true;
        }
        return false;
    }

    private static final List<PromaidDisplayTemplate> TABLE = load();

    private static List<PromaidDisplayTemplate> load() {
        var entries = new ArrayList<PromaidDisplayTemplate>();
        try (var stream = PromaidDisplayTemplates.class.getResourceAsStream(SOURCE)) {
            if (stream == null) return List.of();
            try (var reader = new BufferedReader(new InputStreamReader(stream, StandardCharsets.UTF_8))) {
                for (String row; (row = reader.readLine()) != null;) {
                    if (row.isBlank() || row.startsWith("#")) continue;
                    String[] fields = row.split("\t", 4);
                    StringBuilder regex = new StringBuilder();
                    String[] parts = fields[2].split("\\{\\}", -1);
                    for (int index = 0; index < parts.length; index++) {
                        if (index > 0) {
                            switch (fields[3].charAt(index - 1)) {
                                case 'n' -> regex.append("([0-9]+)");
                                case 'd' -> regex.append("([0-9]+(?:[.,][0-9]+)?)");
                                case 's' -> regex.append("([^\\r\\n]*?)");
                                default -> throw new IllegalArgumentException("Invalid Promaid display slot");
                            }
                        }
                        regex.append(Pattern.quote(parts[index]));
                    }
                    entries.add(new PromaidDisplayTemplate(PREFIX + fields[0], Pattern.compile(regex.toString()), fields[1].split(",")));
                }
            }
        } catch (IOException ignored) {
            // Missing resources keep the original translator active.
            return List.of();
        }
        return List.copyOf(entries);
    }
}
