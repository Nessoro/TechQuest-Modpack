// Selected Oritech fluid pipe behavior: Rearth, CC0-1.0; LICENSE-ORITECH.
// Horizon capability integration: MIT, LICENSE-HORIZON.
use horizon_client_lib::{Result, first_person::Hand};
use horizon_core::geometry::Direction;
use std::ops::ControlFlow;

use super::{
    Game, Hit,
    techquest_oritech_fluid_route::{
        FaceMode, Leg, Pos, adjacent, cauldron_offer, distribute, route,
    },
    techquest_oritech_wrench::WRENCH,
};

pub(super) const PIPE: &str = "oritech:fluid_pipe";
pub(super) const CONNECTION: &str = "oritech:fluid_pipe_connection";
const RATE_MB: i32 = 500;
const PERIOD_TICKS: i64 = 3;
const FACE_KEYS: [&str; 6] = [
    "mode_down",
    "mode_up",
    "mode_north",
    "mode_south",
    "mode_west",
    "mode_east",
];

pub(super) fn pipe(id: &str) -> bool {
    matches!(id, PIPE | CONNECTION)
}

fn mode(game: &Game<'_>, pos: Pos, face: Direction) -> Option<FaceMode> {
    FaceMode::parse(
        game.native_block_property(pos, FACE_KEYS[face as usize])?
            .as_str(),
    )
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

fn write_mode(game: &mut Game<'_>, pos: Pos, face: Direction, mode: FaceMode) -> bool {
    if !pipe(&game.native_block(pos)) {
        return false;
    }
    let registry = game.pack.assets.registry;
    let Some(mut state) = registry
        .state(game.world.block(pos[0], pos[1], pos[2]))
        .cloned()
    else {
        return false;
    };
    state
        .properties
        .insert(FACE_KEYS[face as usize].into(), mode.property().into());
    let Ok(next) = registry.resolve(&state) else {
        return false;
    };
    let dimension = game.dim.id().to_owned();
    game.native_set_block(&dimension, pos, next, 3)
}

pub(super) fn toggle_connection(game: &mut Game<'_>, pos: Pos, face: Direction) -> bool {
    let Some(current) = mode(game, pos, face) else {
        return false;
    };
    let Some(next) = adjacent(pos, face) else {
        return false;
    };
    let peer = if pipe(&game.native_block(next)) {
        let Some(peer) = mode(game, next, face.opposite()) else {
            return false;
        };
        Some(peer)
    } else {
        None
    };
    if peer.is_none() && !standard_provider(game, next, face.opposite()) {
        return false;
    }
    let desired = current.connection_toggle(peer);
    let mut changed = false;
    if current != desired {
        changed = write_mode(game, pos, face, desired);
    }
    // Both sides must be open to carry fluid, including across chunk edges.
    if peer.is_some_and(|other| other != desired) {
        changed |= write_mode(game, next, face.opposite(), desired);
    }
    changed
}

pub(super) fn interact(game: &mut Game<'_>, hit: Option<&Hit>) -> ControlFlow<Result<bool>> {
    if (game.serving.is_none() && game.options.dedicated.is_none())
        || game.spectator()
        || game.hand != Hand::Main
        || game.held().is_some()
        || game
            .offhand
            .as_ref()
            .is_some_and(|stack| &*stack.item == WRENCH)
        || (game.keys.held(super::Mapping::Sneak) && game.offhand.is_some())
    {
        return ControlFlow::Continue(());
    }

    let Some(hit) = hit.filter(|hit| pipe(&game.native_block(hit.pos))) else {
        return ControlFlow::Continue(());
    };
    let Some(face) = Direction::ALL
        .into_iter()
        .find(|side| side.normal() == hit.face)
    else {
        return ControlFlow::Continue(());
    };
    let Some(target) = adjacent(hit.pos, face) else {
        return ControlFlow::Continue(());
    };
    if !standard_provider(game, target, face.opposite()) || mode(game, hit.pos, face).is_none() {
        return ControlFlow::Continue(());
    }

    // The existing Game::use_hand hook enters before click cancellation.
    // Forward both engine hooks once, just as the machine menu does.
    let mut canceled = false;
    game.native_right_click_block(hit.pos, hit.face, &mut canceled);
    game.native_right_click_block_v2(hit.pos, hit.face, game.hand, &mut canceled);
    let changed = !canceled
        && standard_provider(game, target, face.opposite())
        && mode(game, hit.pos, face)
            .is_some_and(|current| write_mode(game, hit.pos, face, current.extraction_toggle()));
    game.use_failed = !changed;
    if changed {
        game.trigger_default_block_use(hit.pos);
        game.swing_arm();
    }
    ControlFlow::Break(Ok(true))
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
            if mode(game, origin, face) != Some(FaceMode::Extract) {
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
        let Some(local) = mode(game, node, side) else {
            return Leg::Closed;
        };
        if pipe(&game.native_block(next)) {
            local.pipe_leg(mode(game, next, side.opposite()).unwrap_or(FaceMode::Closed))
        } else if local == FaceMode::Connected && standard_provider(game, next, side.opposite()) {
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
