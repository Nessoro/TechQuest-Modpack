package net.minecraft.network.chat;
public abstract class MutableComponent implements Component {
    public abstract MutableComponent append(String text);
    public abstract MutableComponent append(Component text);
}
