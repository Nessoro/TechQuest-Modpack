package net.minecraft.locale;

public abstract class Language {
    public static Language getInstance() { return null; }
    public abstract String getOrDefault(String key, String fallback);
}
