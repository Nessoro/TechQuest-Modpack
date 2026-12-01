package techquest.compat.mixin;

import net.minecraft.locale.Language;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Pseudo;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.ModifyVariable;

@Pseudo
@Mixin(targets = "com.atsuishio.superbwarfare.client.map.SelectionBoxManager", remap = false)
public abstract class SuperbWarfareMapLabelsMixin {
    @ModifyVariable(method = "render", at = @At(value = "STORE", ordinal = 0), index = 32, require = 1, remap = false)
    private String techquest$mapWidth(String original) {
        return techquest$dimension(original, "宽: ", "techquest_compat.superbwarfare.map.width");
    }

    @ModifyVariable(method = "render", at = @At(value = "STORE", ordinal = 0), index = 33, require = 1, remap = false)
    private String techquest$mapLength(String original) {
        return techquest$dimension(original, "长: ", "techquest_compat.superbwarfare.map.length");
    }

    private static String techquest$dimension(String original, String prefix, String key) {
        if (!original.startsWith(prefix) || !original.endsWith("m")) return original;
        String size = original.substring(prefix.length(), original.length() - 1);
        return Language.getInstance().getOrDefault(key, original).replace("%1$s", size);
    }
}
