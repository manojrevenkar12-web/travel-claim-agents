import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "hooks"))

from guard import check  # noqa: E402


def edit(path: str, text: str = "x") -> dict:
    return {"tool_name": "Edit", "tool_input": {"file_path": str(ROOT / path), "new_string": text}}


def test_generated_and_frozen_files():
    assert "generated" in (check(edit("README.md")) or "")
    assert "held-out" in (check(edit("results/heldout.json")) or "")
    assert check(edit("docs/README.template.md")) is None


def test_humans_deny_cannot_be_switched_off():
    assert "only a claims handler" in (check(edit("configs/platform.yml", "  humans_deny: false")) or "")


def test_unredacted_logs_are_blocked():
    assert "redact" in (check(edit("src/tca/service/app.py", 'log.info(f"claim {c.id} insured={c.insured}")')) or "")
    assert check(edit("src/tca/service/app.py", 'log.info(tools.redact(f"claim {c.id} insured={c.insured}", [c.insured]))')) is None


def test_shell_rules():
    assert check({"tool_name": "Bash", "tool_input": {"command": "curl https://example.com"}})
    assert check({"tool_name": "Bash", "tool_input": {"command": "uv run tca heldout"}})
    assert check({"tool_name": "Bash", "tool_input": {"command": "uv run pytest -q"}}) is None
