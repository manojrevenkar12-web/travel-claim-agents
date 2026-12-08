---
name: add-a-language
description: Add a document language (and its currency or country) so claims in it are read, checked and scored. Use when claims arrive in a language the platform has not seen, or the eval shows a language missing.
---

# Add a document language

1. In `src/tca/world/claims.py` add the language to `LANG` (labels as they appear on real invoices, date format, number style `dot`, `space` or `comma`), `DIAGNOSES`, every entry of `EXCLUSION_TEXT` and every reason in `REASONS`. Use wording a hospital or travel agent in that country would use.
2. Add the country to `configs/world.yml` under a held-out shock first, not to dev, so the platform is measured on it before anyone tunes for it.
3. Add the currency to `BASE_FX` and `CURRENCIES` in `src/tca/pipeline/tools.py` if it is new.
4. Add health terms in that language to `MEDICAL_TERMS` in `tools.py`, and a test in `tests/test_tools.py` that a log line with one of them is redacted.
5. Run `uv run pytest -q`, then `uv run tca eval` and read the new language's row. If the small model reads it badly, route that language's documents to the larger model in `read_routing` rather than lowering any threshold.
