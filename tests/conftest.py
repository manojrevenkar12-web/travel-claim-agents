import os
import sys
from pathlib import Path

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pytest  # noqa: E402

from tca.config import platform, world  # noqa: E402
from tca.world.claims import make_claims  # noqa: E402


@pytest.fixture(scope="session")
def W():
    return world()


@pytest.fixture(scope="session")
def P():
    return platform()


@pytest.fixture(scope="session")
def claims(W):
    return make_claims(W, "dev", 1)[:400]
