package techquest.compat.mixin;

import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.MutableComponent;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Pseudo;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Redirect;

@Pseudo
@Mixin(targets = "com.maidsmart.combat.RideBindManager", remap = false)
public abstract class PromaidRideMessagesMixin {
    @Redirect(method = "placeCarriedMaid",
        at = @At(value = "INVOKE", ordinal = 1, target = "Lnet/minecraft/network/chat/Component;literal(Ljava/lang/String;)Lnet/minecraft/network/chat/MutableComponent;"),
        require = 1, remap = false)
    private static MutableComponent techquest$rideMounted(String message) {
        String prefix = "§a把她放上载具了～§f（";
        String suffix = "§f）";
        if (!message.startsWith(prefix) || !message.endsWith(suffix)) return Component.literal(message);
        String vehicle = message.substring(prefix.length(), message.length() - suffix.length());
        return Component.translatableWithFallback("techquest_compat.promaid.ride.mounted", prefix + "%1$s" + suffix, vehicle);
    }

    @Redirect(method = "handleSwapSeatRequest",
        at = @At(value = "INVOKE", target = "Lnet/minecraft/network/chat/Component;literal(Ljava/lang/String;)Lnet/minecraft/network/chat/MutableComponent;"),
        require = 1, remap = false)
    private static MutableComponent techquest$rideUnbound(String message) {
        String suffix = "§7（已解除绑定，她留在座位上）§r";
        if (!message.endsWith(suffix)) return Component.literal(message);
        var base = Component.literal(message.substring(0, message.length() - suffix.length()));
        return base.append(Component.translatableWithFallback("techquest_compat.promaid.ride.unbound", suffix));
    }
}
