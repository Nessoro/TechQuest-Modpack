// Selected Oritech fluid pipe behavior: Rearth, CC0-1.0; LICENSE-ORITECH.
// Horizon capability integration: MIT, LICENSE-HORIZON.
use horizon_core::geometry::Direction;

use super::{
    Game,
    techquest_oritech_fluid_route::{Leg, Pos, adjacent, cauldron_offer, distribute, route},
};

pub(super) const PIPE: &str = "oritech:fluid_pipe";
pub(super) const CONNECTION: &str = "oritech:fluid_pipe_connection";
const RATE_MB: i32 = 500;
const PERIOD_TICKS: i64 = 3;
const EXTRACTION_KEYS: [&str; 6] = [
    "extract_down",
    "extract_up",
    "extract_north",
    "extract_south",
    "extract_west",
    "extract_east",
];

pub(super) fn pipe(id: &str) -> bool {
    matches!(id, PIPE | CONNECTION)
}

fn extracting(game: &Game<'_>, pos: Pos, face: Direction) -> bool {
    game.native_block_property(pos, EXTRACTION_KEYS[face as usize])
        .as_deref()
        == Some("true")
}

fn standard_block(game: &Game<'_>, pos: Pos) -> Option<String> {
    // The pinned atomic engine move refuses custom source providers. Using
    // it for just one half of a custom transfer would drop component data.
    let block = game.native_block(pos);
    let mut custom = false;
    game.native_custom_block_fluids(&block, &mut custom);
    (!custom).then_some(block)
}

fn standard_provider(game: &Game<'_>, pos: Pos, face: Direction) -> bool {
    standard_block(game, pos).is_some()
        && game.native_fluid_tanks(game.dim.id(), pos, face).is_some()
}

fn cauldron(block: &str) -> bool {
    matches!(
        block,
        "minecraft:cauldron" | "minecraft:water_cauldron" | "minecraft:lava_cauldron"
    )
}

fn drainable_fluid(game: &Game<'_>, pos: Pos, face: Direction) -> Option<(String, i32)> {
    let first = game
        .native_fluid_tanks(game.dim.id(), pos, face)?
        .into_iter()
        .find(|tank| tank.can_drain && tank.amount > 0)?;
    Some((first.fluid?, first.amount))
}

pub(super) fn toggle(game: &mut Game<'_>, pos: Pos, face: Direction) -> bool {
    let Some(source) = adjacent(pos, face) else {
        return false;
    };
    if !pipe(&game.native_block(pos)) || !standard_provider(game, source, face.opposite()) {
        return false;
    }
    let registry = game.pack.assets.registry;
    let Some(mut state) = registry
        .state(game.world.block(pos[0], pos[1], pos[2]))
        .cloned()
    else {
        return false;
    };
    state.properties.insert(
        EXTRACTION_KEYS[face as usize].into(),
        (!extracting(game, pos, face)).to_string(),
    );
    let Ok(next) = registry.resolve(&state) else {
        return false;
    };
    let dimension = game.dim.id().to_owned();
    game.native_set_block(&dimension, pos, next, 3)
}

pub(super) fn tick(game: &mut Game<'_>, origin: Pos) {
    if (game.serving.is_none() && game.options.dedicated.is_none())
        || game.world.game_time.rem_euclid(PERIOD_TICKS) != 0
        || !pipe(&game.native_block(origin))
    {
        return;
    }
    let Some((source, source_face, fluid, source_cauldron)) =
        Direction::ALL.into_iter().find_map(|face| {
            if !extracting(game, origin, face) {
                return None;
            }
            let source = adjacent(origin, face)?;
            let block = standard_block(game, source)?;
            let side = face.opposite();
            let (fluid, _) = drainable_fluid(game, source, side)?;
            Some((source, side, fluid, cauldron(&block)))
        })
    else {
        return;
    };

    let Some(destinations) = route(origin, source, |node, side, next| {
        if pipe(&game.native_block(next)) {
            Leg::Pipe
        } else if !extracting(game, node, side) && standard_provider(game, next, side.opposite()) {
            Leg::Receiver
        } else {
            Leg::Closed
        }
    }) else {
        return;
    };

    let dimension = game.dim.id().to_owned();
    distribute(
        destinations,
        if source_cauldron { 1000 } else { RATE_MB },
        |target, budget| {
            let Some((current, amount)) = drainable_fluid(game, source, source_face) else {
                return 0;
            };
            // A multi-tank provider can expose another fluid once the selected
            // one is exhausted. The reference keeps one fluid for this pulse.
            if current != fluid {
                return 0;
            }

            let target_face = Direction::ALL[target.face];
            let limit = if source_cauldron && cauldron(&game.native_block(target.pos)) {
                let Some(tanks) = game.native_fluid_tanks(&dimension, target.pos, target_face)
                else {
                    return 0;
                };
                let Some(tank) = tanks.first() else {
                    return 0;
                };
                cauldron_offer(&fluid, amount, tank.amount, budget)
            } else {
                budget
            };
            if limit == 0 {
                return 0;
            }
            game.native_move_fluids(
                &dimension,
                source,
                source_face,
                target.pos,
                target_face,
                limit,
            )
            .map_or(0, |(_, moved)| moved)
        },
    );
}
