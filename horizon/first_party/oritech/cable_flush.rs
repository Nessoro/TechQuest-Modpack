fn flush(game: &mut crate::game::Game<'_>) {
    crate::game::techquest_oritech_cables::flush(game);
    crate::game::techquest_oritech_fluid_topology::flush(game);
}
