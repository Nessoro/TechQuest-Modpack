// Selected Oritech fluid pipe behavior: Rearth, CC0-1.0; LICENSE-ORITECH.
// Horizon capability integration: MIT, LICENSE-HORIZON.
use horizon_core::geometry::Direction;

use super::{
    Game,
    techquest_oritech_fluid_route::{Leg, Pos, adjacent, route},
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

fn standard_provider(game: &Game<'_>, pos: Pos, face: Direction) -> bool {
    // The pinned atomic engine move refuses custom source providers. Using
    // it for just one half of a custom transfer would drop component data.
    let mut custom = false;
    game.native_custom_block_fluids(&game.native_block(pos), &mut custom);
    !custom && game.native_fluid_tanks(game.dim.id(), pos, face).is_some()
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
    let dimension = game.dim.id().to_owned();
    for face in Direction::ALL {
        let Some(source) = adjacent(origin, face) else {
            continue;
        };
        if !extracting(game, origin, face) || !standard_provider(game, source, face.opposite()) {
            continue;
        }
        let Some(destinations) = route(origin, source, |node, side, next| {
            if pipe(&game.native_block(next)) {
                Leg::Pipe
            } else if !extracting(game, node, side)
                && standard_provider(game, next, side.opposite())
            {
                Leg::Receiver
            } else {
                Leg::Closed
            }
        }) else {
            continue;
        };
        for target in destinations {
            let moved = game.native_move_fluids(
                &dimension,
                source,
                face.opposite(),
                target.pos,
                Direction::ALL[target.face],
                RATE_MB,
            );
            if moved.is_some_and(|(_, amount)| amount > 0) {
                break;
            }
        }
    }
}
