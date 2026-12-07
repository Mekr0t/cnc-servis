"""Write the API contract snapshot: python -m app.openapi [path].

backend/openapi.json is committed, so every contract change shows up as a diff
in the PR (SPEC §3: a contract change needs the architect's and FE's approval).
tests/test_contract.py fails when the snapshot is out of date.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from app.main import app

SNAPSHOT = Path(__file__).resolve().parents[1] / "openapi.json"


def render(schema: dict[str, Any]) -> str:
    return json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main() -> None:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else SNAPSHOT
    path.write_text(render(app.openapi()), encoding="utf-8", newline="\n")
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
