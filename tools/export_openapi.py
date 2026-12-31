"""Write the API's schema to web/openapi.json; `npm run types` turns it into TypeScript types.

A test checks that the committed file still matches the API, so the frontend can never use outdated types.
"""

import json
from pathlib import Path

from jewelinspect.api.app import app

OUT = Path(__file__).resolve().parents[1] / "web" / "openapi.json"


def schema_text() -> str:
    return json.dumps(app.openapi(), indent=1, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    OUT.write_text(schema_text(), encoding="utf-8", newline="\n")
