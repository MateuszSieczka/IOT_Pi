"""Export Gizmo PC Daemon OpenAPI schema to JSON without starting the server or DB."""

import json
import sys
from pathlib import Path
from typing import Any, Final, cast

# Ensure repository root is importable when run as `python scripts/export_openapi.py`.
REPO_ROOT: Final[Path] = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pc_daemon.api.routes import ApiDeps
from pc_daemon.api.server import create_app


def build_openapi_schema() -> dict[str, Any]:
    app = create_app(cast(ApiDeps, None), static_dir=None)
    return app.openapi()


def main() -> None:
    schema = build_openapi_schema()
    rendered = json.dumps(schema, indent=2, sort_keys=True) + "\n"
    if len(sys.argv) > 1:
        output_path = Path(sys.argv[1])
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)


if __name__ == "__main__":
    main()
