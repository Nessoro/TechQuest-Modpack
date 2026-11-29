package dev.techquest.test;

import com.google.gson.*;
import com.mojang.authlib.GameProfile;
import java.lang.reflect.*;
import java.util.*;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.entity.player.Inventory;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.crafting.*;
import net.neoforged.neoforge.common.util.FakePlayerFactory;
import net.neoforged.neoforge.event.entity.EntityJoinLevelEvent;

/** Test-only execution from supplied ingredients. Not proof of survival progression,
 * JEI, vehicle deployment, or multiplayer. Does not modify upstream classes. */
final class DragonRiseRecipeExercise {
    private static final GameProfile PROFILE = new GameProfile(
        UUID.fromString("61029307-f07d-49e9-96f4-c42354bcc541"), "TechQuestProbe");
    private List<ItemEntity> drops;

    public void onEntityJoin(EntityJoinLevelEvent event) {
        if (drops != null && event.getEntity() instanceof ItemEntity item) drops.add(item);
    }

    private static Map<String, Integer> contents(Inventory inventory) {
        Map<String, Integer> result = new TreeMap<>();
        for (int i = 0; i < inventory.getContainerSize(); i++) {
            ItemStack stack = inventory.getItem(i);
            if (!stack.isEmpty())
                result.merge(BuiltInRegistries.ITEM.getKey(stack.getItem()).toString(), stack.getCount(), Integer::sum);
        }
        return result;
    }

    private static void fill(Inventory inventory, Map<String, Integer> counts) {
        inventory.clearContent();
        int slot = 0;
        for (var entry : counts.entrySet()) {
            var item = BuiltInRegistries.ITEM.get(ResourceLocation.parse(entry.getKey()));
            int remaining = entry.getValue();
            while (remaining > 0) {
                ItemStack stack = new ItemStack(item);
                int size = Math.min(remaining, stack.getMaxStackSize());
                if (stack.isEmpty() || size <= 0 || slot >= 36)
                    throw new IllegalStateException("Inputs do not fit survival inventory");
                stack.setCount(size);
                inventory.setItem(slot++, stack);
                remaining -= size;
            }
        }
        if (!contents(inventory).equals(counts)) throw new IllegalStateException("Input fixture mismatch");
    }

    private List<ItemEntity> invokeAssembly(Method method, Object menu, ResourceLocation id, ServerPlayer player) throws Exception {
        drops = new ArrayList<>();
        try {
            method.invoke(menu, id, player);
            return List.copyOf(drops);
        } catch (InvocationTargetException failure) {
            for (ItemEntity item : drops) item.discard();
            throw failure;
        } finally {
            drops = null;
        }
    }

    private static void output(JsonObject row, ItemStack actual, ItemStack expected) {
        if (!ItemStack.matches(actual, expected)) throw new IllegalStateException("Incorrect output components/count");
        row.addProperty("output_item", BuiltInRegistries.ITEM.getKey(actual.getItem()).toString());
        row.addProperty("output_count", actual.getCount());
        row.addProperty("output_components_match", true);
        row.addProperty("missing_input_rejected", true);
    }

    JsonObject execute(ServerLevel level, RecipeHolder<?> holder, String serializer,
                       Map<String, Integer> expectedInputs, ItemStack expectedOutput) throws Exception {
        JsonObject row = new JsonObject();
        if (serializer.equals("superbwarfare:vehicle_assembling")) {
            // The pinned SBW vanilla recipe methods are stubs. Use the actual
            // server-side table method inspected in Actions run 46257424806.
            ServerPlayer player = FakePlayerFactory.get(level, PROFILE);
            if (player.isCreative() || player.isSpectator())
                throw new IllegalStateException("Assembly probe requires survival player abilities");
            var pos = level.getSharedSpawnPos();
            level.getChunkAt(pos);
            player.setPos(pos.getX() + 0.5, pos.getY() + 1.0, pos.getZ() + 0.5);
            Inventory inventory = player.getInventory();
            var menuClass = Class.forName("com.atsuishio.superbwarfare.inventory.menu.VehicleAssemblingMenu");
            Object menu = menuClass.getConstructor(int.class, Inventory.class).newInstance(1, inventory);
            Method assemble = menuClass.getMethod("assembleVehicle", ResourceLocation.class, ServerPlayer.class);
            Map<String, Integer> insufficient = new TreeMap<>(expectedInputs);
            String first = insufficient.keySet().iterator().next();
            insufficient.compute(first, (k, n) -> n == 1 ? null : n - 1);
            try {
                fill(inventory, insufficient);
                List<ItemEntity> rejected = invokeAssembly(assemble, menu, holder.id(), player);
                try {
                    if (!rejected.isEmpty() || !contents(inventory).equals(insufficient))
                        throw new IllegalStateException("Missing input was accepted or consumed");
                } finally { rejected.forEach(ItemEntity::discard); }
                fill(inventory, expectedInputs);
                row.add("inputs_before", new Gson().toJsonTree(contents(inventory)));
                List<ItemEntity> spawned = invokeAssembly(assemble, menu, holder.id(), player);
                try {
                    if (spawned.size() != 1 || level.getEntity(spawned.get(0).getUUID()) == null)
                        throw new IllegalStateException("Assembly did not produce one real world item");
                    if (!contents(inventory).isEmpty())
                        throw new IllegalStateException("Incorrect input consumption");
                    row.add("inputs_after", new Gson().toJsonTree(contents(inventory)));
                    row.addProperty("method", "sbw_server_menu_survival");
                    output(row, spawned.get(0).getItem(), expectedOutput);
                } finally { spawned.forEach(ItemEntity::discard); }
            } finally { inventory.clearContent(); }
        } else {
            if (!(holder.value() instanceof CraftingRecipe recipe))
                throw new IllegalStateException("Unsupported recipe serializer " + serializer);
            List<ItemStack> stacks = new ArrayList<>();
            for (Ingredient ingredient : recipe.getIngredients()) {
                if (ingredient.isEmpty()) stacks.add(ItemStack.EMPTY);
                else {
                    ItemStack[] choices = ingredient.getItems();
                    if (choices.length != 1) throw new IllegalStateException("Ambiguous recipe input");
                    stacks.add(choices[0].copyWithCount(1));
                }
            }
            int width, height;
            if (recipe instanceof ShapedRecipe shaped) {
                width = shaped.getWidth();
                height = shaped.getHeight();
            } else {
                width = Math.min(3, stacks.size());
                height = (stacks.size() + width - 1) / width;
                while (stacks.size() < width * height) stacks.add(ItemStack.EMPTY);
            }
            var input = CraftingInput.of(width, height, stacks);
            if (!recipe.matches(input, level)) throw new IllegalStateException("Crafting input rejected");
            ItemStack actual = recipe.assemble(input, level.registryAccess());
            Map<String, Integer> supplied = new TreeMap<>();
            for (ItemStack stack : stacks) if (!stack.isEmpty())
                supplied.merge(BuiltInRegistries.ITEM.getKey(stack.getItem()).toString(), stack.getCount(), Integer::sum);
            if (!supplied.equals(expectedInputs)) throw new IllegalStateException("Crafting input count mismatch");
            List<ItemStack> incomplete = new ArrayList<>(stacks);
            for (int i = 0; i < incomplete.size(); i++) if (!incomplete.get(i).isEmpty()) {
                incomplete.set(i, ItemStack.EMPTY);
                break;
            }
            if (recipe.matches(CraftingInput.of(width, height, incomplete), level))
                throw new IllegalStateException("Incomplete crafting grid accepted");
            row.addProperty("method", "vanilla_recipe_matches_assemble");
            row.add("inputs_before", new Gson().toJsonTree(supplied));
            output(row, actual, expectedOutput);
        }
        return row;
    }
}
