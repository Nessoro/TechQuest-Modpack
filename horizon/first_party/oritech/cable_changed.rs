fn changed(
    level: &crate::game::GameLevel<'_>,
    pos: horizon_core::position::BlockPos,
    old: horizon_world::registry::BlockStateId,
    new: horizon_world::registry::BlockStateId,
) {
    let position = [pos.x, pos.y, pos.z];
    crate::game::techquest_oritech_cables::changed(level, position, old, new);
    crate::game::techquest_oritech_fluid_topology::changed(level, position, old, new);
}
