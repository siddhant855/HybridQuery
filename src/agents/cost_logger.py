def cost(cfg, usage):
    if (
        cfg.input_per_million is None
        or cfg.output_per_million is None
        or not {"prompt_tokens", "completion_tokens"} <= usage.keys()
    ):
        return None
    return (
        usage["prompt_tokens"] * cfg.input_per_million
        + usage["completion_tokens"] * cfg.output_per_million
    ) / 1e6
