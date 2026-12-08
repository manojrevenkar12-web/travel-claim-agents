---
name: gate-a-model-change
description: Decide whether a reader model or prompt change can ship. Use before merging any change to configs/platform.yml models, read_routing, prompts or prompt_version, or to the reader instructions in src/tca/agents/llm.py.
---

# Gate a model or prompt change

1. Add the candidate as a new model profile or prompt version in `configs/platform.yml`; never edit one that has shipped.
2. Run `uv run tca eval --model <current> --prompt <current> --candidate-model <new> [--candidate-prompt <new>]`.
3. Read every field and every language row. The change ships only if the command exits 0: no field and no language dropped by more than `regression.max_drop` with its 95% interval below zero.
4. If something regressed, report which field or language, the before and after numbers, and three document ids where it went wrong (from the per-document scores). Do not loosen `max_drop`, drop a language from the eval, or average languages together to make it pass.
5. If it passes, change `default_model`, `read_routing` or `prompt_version`, run `uv run tca dev` and `uv run tca readme`, and paste the eval output into the pull request.
