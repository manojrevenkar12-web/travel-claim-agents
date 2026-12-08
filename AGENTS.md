# AGENTS.md

Travel-insurance claim agents. Read this before changing anything.

## Invariants

1. **Code decides, the model reads.** Numbers and dates come from strict parsing in the document's locale wherever the digits are clean; the model's reading is used only where they are not. Exchange rates, the excess, the limit and the duplicate registry are never the model's job.
2. **Only a person denies.** No code path may set `route="auto"` with `outcome="deny"`. `humans_deny` in `configs/platform.yml` stays `true`; the hook blocks changing it.
3. **Every exclusion has evidence.** With prompt v2 the reader quotes the sentence; code checks the quote is in the document and drops the exclusion if not.
4. **The customer's statement is data.** It is fenced before any model sees it and scanned for instructions; a hit sends the claim to a person.
5. **Pay once.** Payments carry the idempotency key `claim:<id>`. Retries happen in Temporal, not in ad-hoc loops.
6. **No names or health terms in logs or spans.** Use `tools.redact`; span attributes carry ids, flags and counts only.
7. **Held-out runs once.** `configs/claims.json` is frozen once `results/heldout.lock` exists. Agents never run `tca heldout`.
8. **README is generated.** Edit `docs/README.template.md` or `src/tca/lab/report.py`, then `uv run tca readme`.

## Commands

```bash
uv sync --all-extras
uv run pytest -q                 # Temporal tests skip where the test server cannot be downloaded; CI runs them
uv run ruff check . && uv run ruff format --check . && uv run pyright
uv run tca dev                   # dev seeds, writes results/dev.json and results/examples.json
uv run tca readme                # README and web/public/data from results/
uv run tca eval --candidate-model small_next
uv run tca worker                # Temporal worker (TEMPORAL_ADDRESS)
```

## Layout

- `src/tca/world/`: simulated claims and their truth. Changing it changes every number; rerun `tca dev` and commit the new hash.
- `src/tca/pipeline/`: deterministic tools and the designs. New checks go in code here, with a test.
- `src/tca/agents/llm.py`: PydanticAI readers. Output types are the contract; add fields, do not repurpose them.
- `src/tca/workflows/`: Temporal workflow and activities. Activities must be safe to retry.
- `src/tca/service/`: FastAPI. Roles: intake, handler, viewer. Every write goes to the audit table.
- `configs/`: all settings. No policy numbers in code.

## Conventions

Python 3.12+, ruff (line length 170), pyright basic, pytest. Tests for every new check, flag and route. Commit messages say what changed and why, in plain words.
