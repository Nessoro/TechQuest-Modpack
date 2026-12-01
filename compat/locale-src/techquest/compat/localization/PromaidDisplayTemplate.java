package techquest.compat.localization;

import java.util.regex.Pattern;

record PromaidDisplayTemplate(String key, Pattern pattern, String[] screens) {}
