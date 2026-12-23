"""The two long measurements of a model that `polisight setup` installed, on its private engine: `llm eval` on
the public aggregate figures of the thesis, and `llm eval-texts` on invented texts.

For whoever chooses a model, and for the workflow `real-gemma`. It prints tables of counts; the texts go in
the folder that is given.

    python tools/measure_model.py --home <folder of the studies> --out <folder outside the repository>
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from polisight.cli import main as polisight
from polisight.engine import Engine, model_home, read_installed

REPO = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    root = model_home(args.home)
    installed = read_installed(root)
    if installed is None:
        print("error: no model is installed for this folder", file=sys.stderr)
        return 2
    engine = Engine(root)
    engine.start(installed.program)
    try:
        server = ["--base-url", engine.base_url, "--model", installed.model, "--out", str(args.out)]
        gold = REPO / "reference" / "gold"
        for command in (["llm", "eval-texts", "--gold", str(gold / "texts.gold.yaml")],
                        ["llm", "eval", "--pack", str(REPO / "packs" / "dz_startup_label"),
                         "--gold", str(gold / "dz_startup_label.gold.yaml")]):
            print(f"\n{installed.name}: {' '.join(command[:2])}", flush=True)
            if polisight([*command, *server]) == 2:
                return 2
    finally:
        engine.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
