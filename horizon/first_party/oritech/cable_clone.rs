fn clone_item(block: &str, stack: &mut Option<horizon_client_lib::items::ItemStack>) {
    if stack.is_none() {
        let item = if block == "oritech:energy_pipe_connection" {
            "oritech:energy_pipe"
        } else if crate::game::techquest_oritech_fluid_pipe::extractor(block) {
            crate::game::techquest_oritech_fluid_pipe::PIPE
        } else {
            return;
        };
        *stack = Some(horizon_client_lib::items::ItemStack::new(item, 1));
    }
}
