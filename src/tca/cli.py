"""tca dev | heldout [--force REASON] | readme | eval [--candidate-model small_next] | worker | serve"""

from __future__ import annotations

import argparse
import json
import os
import sys

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="tca")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("dev", help="run every design on the dev seeds")
    h = sub.add_parser("heldout", help="run the held-out seeds once, against configs/claims.json")
    h.add_argument("--force", default=None)
    sub.add_parser("readme", help="regenerate README.md and the console data from results/")
    e = sub.add_parser("eval", help="regression gate for a reader model or prompt change, on the dev documents")
    e.add_argument("--model", default="small")
    e.add_argument("--prompt", default="v2")
    e.add_argument("--candidate-model", default="small_next")
    e.add_argument("--candidate-prompt", default=None)
    sub.add_parser("worker", help="run the Temporal worker (TEMPORAL_ADDRESS, default localhost:7233)")
    a = ap.parse_args(argv)
    if a.cmd == "dev":
        from .lab.run import run_dev

        print(f"dev hash {run_dev()['hash']}")
    elif a.cmd == "heldout":
        from .lab.run import run_heldout

        out = run_heldout(a.force)
        print(f"{sum(c['held'] for c in out['claims'])}/{len(out['claims'])} claims held")
    elif a.cmd == "readme":
        from .lab.report import render

        render()
    elif a.cmd == "eval":
        from .config import lab, platform, world
        from .evals import regression
        from .world.claims import make_claims

        W, P, L = world(), platform(), lab()
        claims = make_claims(W, "dev", L["seeds"]["dev"][0])[: L["eval_claims"]]
        base = regression.run(claims, P, a.model, a.prompt)
        cand = regression.run(claims, P, a.candidate_model, a.candidate_prompt or a.prompt)
        res = regression.compare(base, cand, L["regression"]["max_drop"], L["bootstrap"])
        for group in ("fields", "languages"):
            for k, v in res[group].items():
                mark = "REGRESSED" if v["regressed"] else ("improved" if v["improved"] else "")
                print(f"{group[:-1]:8s} {k:18s} {v['baseline']:.3f} -> {v['candidate']:.3f}  [{v['lo']:+.3f}, {v['hi']:+.3f}] {mark}")
        print(
            json.dumps(
                {"pass": res["pass"], "regressed": res["regressed"], "usd_per_1000_docs": [round(base["usd_per_1000_docs"], 3), round(cand["usd_per_1000_docs"], 3)]}
            )
        )
        return 0 if res["pass"] else 1
    elif a.cmd == "worker":
        import asyncio

        from .workflows.worker import main as worker

        asyncio.run(worker())
    return 0


if __name__ == "__main__":
    sys.exit(main())
