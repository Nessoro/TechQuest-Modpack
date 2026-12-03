// Uses the pinned Horizon block and chunk lifecycle; MIT, LICENSE-HORIZON.
use std::{
    cell::RefCell,
    collections::{BTreeMap, BTreeSet},
};

use horizon_client_lib::world::World;
use horizon_core::geometry::Direction;
use horizon_world::registry::BlockStateId;

use super::{
    Game, GameLevel,
    techquest_oritech_fluid_pipe::{pipe, refresh_shape},
    techquest_oritech_fluid_route::{Pos, adjacent},
};

thread_local! {
    static DIRTY: RefCell<BTreeMap<String, BTreeSet<Pos>>> = RefCell::new(BTreeMap::new());
}

fn queue(dimension: &str, pos: Pos) {
    DIRTY.with(|dirty| {
        dirty
            .borrow_mut()
            .entry(dimension.into())
            .or_default()
            .insert(pos);
    });
}

pub(super) fn changed(level: &GameLevel<'_>, pos: Pos, old: BlockStateId, new: BlockStateId) {
    let before = &level.facts.get(old).name;
    let after = &level.facts.get(new).name;
    // Standard provider capabilities are declared by block ID. For pipes,
    // same-ID property writes can close or reopen a face.
    if before == after && !pipe(before) {
        return;
    }
    let neighbors = Direction::ALL
        .into_iter()
        .filter_map(|side| adjacent(pos, side));
    for candidate @ [x, y, z] in std::iter::once(pos).chain(neighbors) {
        if pipe(&level.facts.get(level.world.block(x, y, z)).name) {
            queue(level.dimension.key().id(), candidate);
        }
    }
}

pub(super) fn flush(game: &mut Game<'_>) {
    // The pinned engine initializes per-state tank declarations in its first
    // block-entity tick. Wait for those before treating a saved provider as absent.
    if !game.native_authoritative() || !game.world.block_entities.has_states() {
        return;
    }
    let pending = DIRTY.with(|dirty| dirty.borrow_mut().remove(game.dim.id()));
    for pos in pending.into_iter().flatten() {
        refresh_shape(game, pos);
    }
}

/// Recheck pipes in the joining column and pipes facing it in loaded columns.
/// A palette that contains no pipe skips the block scan.
pub(super) fn loaded(game: &Game<'_>, dimension: &str, [cx, cz]: [i32; 2]) {
    if !game.native_authoritative() || dimension != game.dim.id() {
        return;
    }
    let facts = game.res.facts();
    loaded_pipes(
        &game.world,
        [cx, cz],
        |state| pipe(&facts.get(state).name),
        |pos| queue(dimension, pos),
    );
}

fn loaded_pipes(
    world: &World,
    [cx, cz]: [i32; 2],
    is_pipe: impl Fn(BlockStateId) -> bool,
    mut visit: impl FnMut(Pos),
) {
    for (dx, dz) in [(0, 0), (-1, 0), (1, 0), (0, -1), (0, 1)] {
        let (x, z) = (cx + dx, cz + dz);
        let Some(chunk) = world.chunks.get(&(x, z)) else {
            continue;
        };
        let edge = |delta| match delta {
            -1 => 15..16,
            1 => 0..1,
            _ => 0..16,
        };
        for base_y in (chunk.min_y()..chunk.max_y()).step_by(16) {
            let Ok(section) = chunk.section_at(base_y) else {
                continue;
            };
            if (section.blocks.bits() == 0 && !is_pipe(BlockStateId(section.get(0))))
                || section
                    .blocks
                    .palette()
                    .is_some_and(|palette| !palette.iter().any(|&id| is_pipe(BlockStateId(id))))
            {
                continue;
            }
            for y in base_y..base_y + 16 {
                for local_z in edge(dz) {
                    for local_x in edge(dx) {
                        if is_pipe(chunk.block(local_x, y, local_z)) {
                            visit([x * 16 + local_x, y, z * 16 + local_z]);
                        }
                    }
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use horizon_client_lib::chunk::Chunk;
    use std::sync::Arc;

    #[test]
    fn chunk_load_visits_its_pipes_and_only_facing_edges_of_neighbors() {
        let pipe = BlockStateId(20);
        let mut world = World::new(BlockStateId(0), 0);
        for (x, z) in [(0, 0), (-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1)] {
            world.chunks.insert((x, z), Arc::new(Chunk::empty(x, z)));
        }
        let expected = BTreeSet::from([
            [4, 60, 7],
            [-1, -30, 2],
            [16, 200, 15],
            [2, 60, -1],
            [9, 60, 16],
        ]);
        for [x, y, z] in expected.iter().copied().chain([
            [-2, 60, 2],
            [17, 200, 15],
            [2, 60, -2],
            [9, 60, 17],
            [-1, 60, -1],
        ]) {
            world.set(x, y, z, pipe).unwrap();
        }
        let mut visited = BTreeSet::new();
        loaded_pipes(
            &world,
            [0, 0],
            |state| state == pipe,
            |pos| assert!(visited.insert(pos)),
        );
        assert_eq!(visited, expected);
    }
}
