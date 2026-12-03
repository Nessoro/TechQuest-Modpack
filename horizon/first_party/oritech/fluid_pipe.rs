// Selected Oritech fluid pipe behavior: Rearth, CC0-1.0; LICENSE-ORITECH.
// Horizon capability integration: MIT, LICENSE-HORIZON.
use horizon_client_lib::{Result, first_person::Hand, items::ItemStack};
use horizon_core::geometry::{Direction, Vec3};
use horizon_world::chunk::BlockState;
use std::ops::ControlFlow;

use super::{
    Game, Hit, techquest_oritech_cable_hit as selection,
    techquest_oritech_fluid_route::{
        FaceMode, Leg, Neighbor, Pos, adjacent, cauldron_offer, distribute, route,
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
    set_block_kind(&mut state);
    state
}

fn set_block_kind(state: &mut BlockState) {
    // The block ID determines whether Horizon gives it an entity and ticker.
    // Keep the other faces when switching between the two block definitions.
    let active = FACE_KEYS.into_iter().any(|key| {
        state
            .properties
            .get(key)
            .is_some_and(|mode| mode == FaceMode::Extract.property())
    });
    let name = if active { CONNECTION } else { PIPE };
    if state.name != name {
        state.name = name.into();
    }
}

fn pipe_state(game: &Game<'_>, pos: Pos) -> Option<BlockState> {
    game.pack
        .assets
        .registry
        .state(game.world.block(pos[0], pos[1], pos[2]))
        .filter(|state| pipe(&state.name))
        .cloned()
}

fn write_state(game: &mut Game<'_>, pos: Pos, state: &BlockState) -> bool {
    let Ok(next) = game.pack.assets.registry.resolve(state) else {
        return false;
    };
    let dimension = game.dim.id().to_owned();
    game.native_set_block(&dimension, pos, next, 3)
}

fn write_mode(game: &mut Game<'_>, pos: Pos, face: Direction, mode: FaceMode) -> bool {
    pipe_state(game, pos).is_some_and(|state| write_state(game, pos, &with_mode(state, face, mode)))
}

pub(super) fn refresh_shape(game: &mut Game<'_>, pos: Pos) {
    let Some(mut state) = pipe_state(game, pos) else {
        return;
    };
    let mut dirty = false;
    for (side, key) in Direction::ALL.into_iter().zip(FACE_KEYS) {
        let Some(current) = state
            .properties
            .get(key)
            .and_then(|mode| FaceMode::parse(mode))
        else {
            return;
        };
        let neighbor = adjacent(pos, side).and_then(|next| {
            if !game.world.loaded(next[0], next[2]) {
                return None;
            }
            let peer = side.opposite();
            if pipe(&game.native_block(next)) {
                return mode(game, next, peer).map(|mode| {
                    if mode == FaceMode::Closed {
                        Neighbor::Absent
                    } else {
                        Neighbor::Pipe
                    }
                });
            }
            Some(if standard_provider(game, next, peer) {
                Neighbor::Provider
            } else {
                Neighbor::Absent
            })
        });
        let updated = current.with_neighbor(neighbor);
        if updated != current {
            state
                .properties
                .insert(key.into(), updated.property().into());
            dirty = true;
        }
    }
    if dirty {
        set_block_kind(&mut state);
        write_state(game, pos, &state);
    }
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

fn select_face(game: &Game<'_>, hit: &Hit) -> Option<Direction> {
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
        if mode(game, hit.pos, side).is_some_and(FaceMode::has_arm) {
            mask |= 1 << bit;
        }
    }
    selection::select_fluid_side(mask, local, end, hit.face)
}

pub(super) fn wrench_face(game: &Game<'_>, hit: &Hit) -> Option<Direction> {
    select_face(game, hit)
}

fn extraction_input(main: Option<&ItemStack>, offhand: Option<&ItemStack>, sneaking: bool) -> bool {
    main.is_none() && offhand.is_none_or(|stack| !sneaking && &*stack.item != WRENCH)
}

fn extraction_target(
    game: &Game<'_>,
    hit: &Hit,
    provider: impl Fn(&Game<'_>, Pos, Direction) -> bool,
) -> Option<(Direction, Pos)> {
    if !pipe(&game.native_block(hit.pos)) {
        return None;
    }
    let face = select_face(game, hit)?;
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
    use horizon_world::{
        DATA_VERSION, chunk::BlockSection, fluid::FluidState, nbt::Tag, registry::BlockRegistry,
    };

    fn new_pipe() -> BlockState {
        BlockState {
            name: PIPE.into(),
            properties: FACE_KEYS
                .into_iter()
                .map(|key| (key.into(), FaceMode::Idle.property().into()))
                .collect::<std::collections::BTreeMap<_, _>>()
                .into(),
        }
    }

    #[test]
    fn pipe_loses_its_ticker_only_after_the_last_extraction_face_is_disabled() {
        use FaceMode::{Closed, Extract, Idle};
        let relay = with_mode(new_pipe(), Direction::North, Closed);
        assert!(!extractor(&relay.name));
        let active = with_mode(relay.clone(), Direction::West, Extract);
        assert!(extractor(&active.name));
        let active = with_mode(active, Direction::Up, Extract);
        let active = with_mode(active, Direction::West, Idle);
        assert!(extractor(&active.name));
        assert_eq!(with_mode(active, Direction::Up, Idle), relay);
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
    fn water_source_survives_switching_extraction_and_pipe_kind() {
        for wet in [false, true] {
            let mut pipe = new_pipe();
            pipe.properties
                .insert("waterlogged".into(), wet.to_string());
            let active = with_mode(pipe.clone(), Direction::West, FaceMode::Extract);
            assert_eq!(active.name, CONNECTION);
            let restored = BlockState::from_nbt(&active.to_nbt()).unwrap();
            let expected = if wet {
                FluidState::WATER
            } else {
                FluidState::EMPTY
            };
            assert_eq!(FluidState::from_block(&restored).unwrap(), expected);
            let ordinary = with_mode(restored, Direction::West, FaceMode::Idle);
            assert_eq!(ordinary, pipe);
            assert_eq!(FluidState::from_block(&ordinary).unwrap(), expected);
        }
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
