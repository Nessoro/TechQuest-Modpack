package net.minecraft.network.chat;
public interface Component {
    static MutableComponent literal(String message) { return null; }
    static MutableComponent translatableWithFallback(String key, String fallback, Object... args) { return null; }
}
