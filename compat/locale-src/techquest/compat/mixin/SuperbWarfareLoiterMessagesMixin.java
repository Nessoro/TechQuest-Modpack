package techquest.compat.mixin;

import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.MutableComponent;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Pseudo;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Redirect;

@Pseudo
@Mixin(targets = "com.atsuishio.superbwarfare.command.LoiterCommandKt", remap = false)
public abstract class SuperbWarfareLoiterMessagesMixin {
    @Redirect(method = "editLoiterParam",
        at = @At(value = "INVOKE", target = "Lnet/minecraft/network/chat/MutableComponent;append(Ljava/lang/String;)Lnet/minecraft/network/chat/MutableComponent;"),
        require = 1, remap = false)
    private static MutableComponent techquest$appendRaised(MutableComponent message, String suffix) {
        return suffix.equals(" §7(Y已自动抬升)")
            ? message.append(Component.translatableWithFallback("techquest_compat.superbwarfare.loiter.raised", suffix))
            : message.append(suffix);
    }

    @Redirect(method = "LOITER_COMMAND$lambda$57$lambda$18$lambda$17$lambda$16$lambda$15$lambda$14$lambda$8$lambda$7",
        at = @At(value = "INVOKE", target = "Lnet/minecraft/network/chat/MutableComponent;append(Ljava/lang/String;)Lnet/minecraft/network/chat/MutableComponent;"),
        require = 1, remap = false)
    private static MutableComponent techquest$appendTerrainClearance(MutableComponent message, String suffix) {
        return suffix.equals(" §7(已自动抬升至地形+50)")
            ? message.append(Component.translatableWithFallback("techquest_compat.superbwarfare.loiter.terrain_clearance", suffix))
            : message.append(suffix);
    }
}
