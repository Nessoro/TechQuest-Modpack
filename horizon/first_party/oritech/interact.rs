fn interact(
    game: &mut crate::game::Game<'_>,
    hit: Option<&crate::game::Hit>,
) -> std::ops::ControlFlow<Result<bool>> {
    match crate::game::techquest_oritech_fluid_pipe::interact(game, hit) {
        std::ops::ControlFlow::Continue(()) => crate::game::techquest_oritech::interact(game, hit),
        handled => handled,
    }
}
