// Selected Oritech fluid pipe behavior: Rearth, CC0-1.0; LICENSE-ORITECH.
// Horizon capability integration: MIT, LICENSE-HORIZON.
use horizon_client_lib::{Result, first_person::Hand, items::ItemStack};
use horizon_core::geometry::{Direction, Vec3};
use horizon_world::chunk::BlockState;
use std::ops::ControlFlow;

use super::{
    Game, Hit, techquest_oritech_cable_hit as selection,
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
    id == PIPE || extractor(id)
}

pub(super) fn extractor(id: &str) -> bool {
    id == CONNECTION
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
        && game
            .native_fluid_tanks(game.dim.id(), pos, face)
            .is_some_and(|tanks| !tanks.is_empty())
}

fn client_provider(game: &Game<'_>, pos: Pos, face: Direction) -> bool {
    let Some(block) = standard_block(game, pos) else {
        return false;
    };
    if cauldron(&block) {
        return true;
    }
    if block.starts_with("minecraft:") {
        return false;
    }
    // The remote client does not own fluid tank inventories. The native
    // declaration is enough to recognize a face without reading contents.
    let mut fluids = None;
    game.native_block_entity_fluids(&block, &mut fluids);
    fluids.is_some_and(|fluids| {
        let count = fluids.tanks.len().min(16);
        fluids.faces[face as usize].iter().any(|&tank| tank < count)
    })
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

fn with_mode(mut state: BlockState, face: Direction, mode: FaceMode) -> BlockState {
    state
        .properties
        .insert(FACE_KEYS[face as usize].into(), mode.property().into());
    // The block ID determines whether Horizon gives it an entity and ticker.
    // Keep the other faces when switching between the two block definitions.
    let active = FACE_KEYS.into_iter().any(|key| {
        state
            .properties
            .get(key)
            .is_some_and(|mode| mode == FaceMode::Extract.property())
    });
    state.name = if active { CONNECTION } else { PIPE }.into();
    state
}

fn write_mode(game: &mut Game<'_>, pos: Pos, face: Direction, mode: FaceMode) -> bool {
    if !pipe(&game.native_block(pos)) {
        return false;
    }
    let registry = game.pack.assets.registry;
    let Some(state) = registry
        .state(game.world.block(pos[0], pos[1], pos[2]))
        .cloned()
    else {
        return false;
    };
    let Ok(next) = registry.resolve(&with_mode(state, face, mode)) else {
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

fn select_face(
    game: &Game<'_>,
    hit: &Hit,
    provider: impl Fn(&Game<'_>, Pos, Direction) -> bool,
) -> Option<Direction> {
    let eye = game.eye_position()?;
    let look = super::pick_view_vector(game.yaw, game.pitch);
    let local = Vec3::new(
        eye[0] - f64::from(hit.pos[0]),
        eye[1] - f64::from(hit.pos[1]),
        eye[2] - f64::from(hit.pos[2]),
    );
    let end = local.add_vector(Vec3::new(look[0] * 5.0, look[1] * 5.0, look[2] * 5.0));
    let mut mask = 0;
    for (bit, side) in selection::MASK_SIDES.into_iter().enumerate() {
        if !matches!(
            mode(game, hit.pos, side),
            Some(FaceMode::Connected | FaceMode::Extract)
        ) {
            continue;
        }
        let Some(next) = adjacent(hit.pos, side) else {
            continue;
        };
        let peer = side.opposite();
        let connected = if pipe(&game.native_block(next)) {
            matches!(
                mode(game, next, peer),
                Some(FaceMode::Connected | FaceMode::Extract)
            )
        } else {
            provider(game, next, peer)
        };
        if connected {
            mask |= 1 << bit;
        }
    }
    selection::select_fluid_side(mask, local, end, hit.face)
}

pub(super) fn wrench_face(game: &Game<'_>, hit: &Hit) -> Option<Direction> {
    select_face(game, hit, standard_provider)
}

fn extraction_input(main: Option<&ItemStack>, offhand: Option<&ItemStack>, sneaking: bool) -> bool {
    main.is_none() && offhand.is_none_or(|stack| !sneaking && &*stack.item != WRENCH)
}

fn extraction_target(
    game: &Game<'_>,
    hit: &Hit,
    provider: impl Fn(&Game<'_>, Pos, Direction) -> bool + Copy,
) -> Option<(Direction, Pos)> {
    if !pipe(&game.native_block(hit.pos)) {
        return None;
    }
    let face = select_face(game, hit, provider)?;
    let target = adjacent(hit.pos, face)?;
    (mode(game, hit.pos, face).is_some() && provider(game, target, face.opposite()))
        .then_some((face, target))
}

pub(super) fn predicts_extraction(game: &Game<'_>, hit: &Hit, sneaking: bool) -> bool {
    extraction_input(
        game.stack_in(game.selected),
        game.offhand.as_ref(),
        sneaking,
    ) && extraction_target(game, hit, client_provider).is_some()
}

pub(super) fn interact(game: &mut Game<'_>, hit: Option<&Hit>) -> ControlFlow<Result<bool>> {
    if !game.native_authoritative()
        || game.spectator()
        || game.hand != Hand::Main
        || !extraction_input(
            game.held(),
            game.offhand.as_ref(),
            game.keys.held(super::Mapping::Sneak),
        )
    {
        return ControlFlow::Continue(());
    }

    let Some(hit) = hit else {
        return ControlFlow::Continue(());
    };
    let Some((face, target)) = extraction_target(game, hit, standard_provider) else {
        return ControlFlow::Continue(());
    };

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
        || !extractor(&game.native_block(origin))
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

#[cfg(test)]
mod tests {
    use super::*;
    use horizon_world::{DATA_VERSION, chunk::BlockSection, nbt::Tag, registry::BlockRegistry};

    fn new_pipe() -> BlockState {
        BlockState {
            name: PIPE.into(),
            properties: FACE_KEYS
                .into_iter()
                .map(|key| (key.into(), FaceMode::Connected.property().into()))
                .collect::<std::collections::BTreeMap<_, _>>()
                .into(),
        }
    }

    #[test]
    fn pipe_loses_its_ticker_only_after_the_last_extraction_face_is_disabled() {
        use FaceMode::{Closed, Connected, Extract};
        let relay = with_mode(new_pipe(), Direction::North, Closed);
        assert!(!extractor(&relay.name));
        let active = with_mode(relay.clone(), Direction::West, Extract);
        assert!(extractor(&active.name));
        let active = with_mode(active, Direction::Up, Extract);
        let active = with_mode(active, Direction::West, Connected);
        assert!(extractor(&active.name));
        assert_eq!(with_mode(active, Direction::Up, Connected), relay);
    }

    #[test]
    fn horizon_section_palette_restores_extraction_and_closed_faces() {
        let relay = new_pipe();
        let active = with_mode(relay.clone(), Direction::West, FaceMode::Extract);
        let active = with_mode(active, Direction::North, FaceMode::Closed);
        let endpoint_default = BlockState {
            name: CONNECTION.into(),
            ..relay.clone()
        };
        let registry = BlockRegistry::from_nbt(&Tag::Compound(
            [
                ("DataVersion".into(), Tag::Int(DATA_VERSION)),
                (
                    "states".into(),
                    Tag::List(vec![
                        relay.to_nbt(),
                        endpoint_default.to_nbt(),
                        active.to_nbt(),
                    ]),
                ),
                (
                    "defaults".into(),
                    Tag::Compound(
                        [(PIPE.into(), Tag::Int(0)), (CONNECTION.into(), Tag::Int(1))].into(),
                    ),
                ),
            ]
            .into(),
        ))
        .unwrap();
        let relay_id = registry.resolve(&relay).unwrap();
        let active_id = registry.resolve(&active).unwrap();
        let mut section = BlockSection::uniform(relay_id, &registry).unwrap();
        section.set(15, active_id).unwrap();
        let restored = BlockSection::from_nbt(&section.to_nbt().unwrap(), &registry).unwrap();
        assert_eq!(registry.state(restored.get(14).unwrap()), Some(&relay));
        assert_eq!(registry.state(restored.get(15).unwrap()), Some(&active));
        assert!(extractor(&active.name));
    }

    #[test]
    fn extraction_input_preserves_wrench_and_secondary_uses() {
        let wrench = ItemStack::new(WRENCH, 1);
        let torch = ItemStack::new("minecraft:torch", 1);
        assert!(extraction_input(None, None, true));
        assert!(extraction_input(None, Some(&torch), false));
        assert!(!extraction_input(None, Some(&torch), true));
        assert!(!extraction_input(None, Some(&wrench), false));
        assert!(!extraction_input(Some(&torch), None, false));
    }
}
