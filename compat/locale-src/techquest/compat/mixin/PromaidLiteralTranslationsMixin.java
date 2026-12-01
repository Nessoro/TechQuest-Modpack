package techquest.compat.mixin;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import net.minecraft.client.Minecraft;
import net.minecraft.locale.Language;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Pseudo;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;
import techquest.compat.localization.PromaidDisplayTemplates;

@Pseudo
@Mixin(targets = "com.maidsmart.i18n.PromaidI18n", remap = false)
public abstract class PromaidLiteralTranslationsMixin {
    // Additional translations for exact stock literals in the mod's own
    // display hook. Preserve the native fallback for every other string.
    @Inject(method = "tr(Ljava/lang/String;)Ljava/lang/String;", at = @At("HEAD"), cancellable = true, remap = false)
    private static void techquest$translateLiteral(String input, CallbackInfoReturnable<String> callback) {
        if (input == null) return;
        boolean containsHan = false;
        for (int position = 0; position < input.length();) {
            int point = input.codePointAt(position);
            if (Character.UnicodeScript.of(point) == Character.UnicodeScript.HAN) {
                containsHan = true;
                break;
            }
            position += Character.charCount(point);
        }
        if (!containsHan) return;
        Minecraft minecraft = Minecraft.getInstance();
        if (minecraft == null || minecraft.getLanguageManager() == null) {
            return;
        }
        String selected = minecraft.getLanguageManager().getSelected();
        if (!"en_us".equals(selected) && !"ru_ru".equals(selected)) {
            return;
        }
        try {
            byte[] digest = MessageDigest.getInstance("SHA-256").digest(input.getBytes(StandardCharsets.UTF_8));
            String key = "techquest_compat.promaid.literal." + HexFormat.of().formatHex(digest);
            String translation = Language.getInstance().getOrDefault(key, key);
            if (!key.equals(translation)) {
                callback.setReturnValue(translation);
                return;
            }
        } catch (NoSuchAlgorithmException unavailable) {
            // SHA-256 is required by Java. Keep the upstream display path if unavailable.
        }
        String dynamic = PromaidDisplayTemplates.translate(input);
        if (dynamic != null) {
            callback.setReturnValue(dynamic);
        }
    }
}
