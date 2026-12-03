fn loaded(game: &crate::game::Game<'_>, dimension: &str, chunk: [i32; 2]) {
    crate::game::techquest_oritech_cables::loaded(game, dimension, chunk);
    crate::game::techquest_oritech_fluid_topology::loaded(game, dimension, chunk);
}
