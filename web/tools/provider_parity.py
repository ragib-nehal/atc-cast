"""Write web/tests/fixtures/providers.expected.json: the Python parsers' output for the saved
provider samples, which the Worker's JavaScript port must reproduce (web/tests/worker.test.js).

Run from the repository root after changing src/atc_context/providers.py:
    PYTHONPATH=src python3 web/tools/provider_parity.py
The Worker has no airport catalog, so the catalog here is empty and every airport_id is null.
"""

import json
from pathlib import Path

from atc_context.providers import parse_faa, parse_weather

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "data" / "samples" / "app" / "providers"
OUT = ROOT / "web" / "tests" / "fixtures" / "providers.expected.json"
NO_CATALOG = {"type": "FeatureCollection", "features": []}


def main() -> None:
    result = {}
    for name in ("nas_status.xml", "nas_status.empty.xml"):
        items, rejected = parse_faa((SAMPLES / name).read_text(encoding="utf-8"), NO_CATALOG)
        result[name] = {"items": items, "rejected": rejected}
    payload = json.loads((SAMPLES / "awc_weather.json").read_text(encoding="utf-8"))
    items, rejected = parse_weather(payload, NO_CATALOG)
    result["awc_weather.json"] = {"items": items, "rejected": rejected}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
