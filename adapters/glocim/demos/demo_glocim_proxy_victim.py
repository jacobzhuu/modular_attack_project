"""Demo for the staged `glocim_proxy_victim` route."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from adapters.glocim.wrappers.glocim_proxy_victim_wrapper import run_adressa_glocim_proxy_victim_evaluation

_MODULAR_PROJECT_ROOT = Path("/home/zhuzy/projects/modular_attack_project")


def main() -> None:
    real_data_dir = _MODULAR_PROJECT_ROOT / "data" / "adressa"
    config = json.loads((_MODULAR_PROJECT_ROOT / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
    if (real_data_dir / "train" / "news.tsv").exists():
        result = run_adressa_glocim_proxy_victim_evaluation(
            data_dir=real_data_dir,
            config=config,
            top_k=10,
            max_raw_files=2,
            max_events=40000,
            modular_project_root=_MODULAR_PROJECT_ROOT,
        )
        print("Data source: real modular_attack_project Adressa")
    else:
        with TemporaryDirectory() as temp_dir:
            data_dir = _write_toy_adressa_dataset(Path(temp_dir))
            result = run_adressa_glocim_proxy_victim_evaluation(
                data_dir=data_dir,
                config=config,
                top_k=2,
                max_raw_files=1,
                max_events=100,
                modular_project_root=_MODULAR_PROJECT_ROOT,
            )
        print("Data source: toy Adressa smoke dataset")

    print("Victim:", result["victim_name"])
    print("Path:", result["scoring_path_manifest"])
    print("Target:", result["target_spec"])
    print("Clean:", result["metrics"]["clean"])
    print("Attacked:", result["metrics"]["attacked"])
    print("Delta:", result["metrics"]["delta"])


def _write_toy_adressa_dataset(root: Path) -> Path:
    (root / "raw" / "one_week").mkdir(parents=True, exist_ok=True)
    (root / "train").mkdir(parents=True, exist_ok=True)
    (root / "valid").mkdir(parents=True, exist_ok=True)
    (root / "test").mkdir(parents=True, exist_ok=True)

    (root / "train" / "news.tsv").write_text(
        "\n".join(
            [
                "1\t\t\tTitle A\t\t\t\t",
                "2\t\t\tTitle B\t\t\t\t",
                "3\t\t\tTitle C\t\t\t\t",
                "4\t\t\tTitle D\t\t\t\t",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (root / "valid" / "behaviors.tsv").write_text(
        "\n".join(
            [
                "0\tu0\t0\t1 3\t2-1 4-0",
                "1\tu1\t0\t1 4\t2-1 3-0",
                "2\tu2\t0\t3 4\t2-1 1-0",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (root / "test" / "behaviors.tsv").write_text(
        "\n".join(
            [
                "0\tu3\t0\t1 3\t2-1 4-0",
                "1\tu4\t0\t1 4\t2-1 3-0",
                "2\tu5\t0\t3 4\t2-1 1-0",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    raw_events = [
        {"eventId": 1, "time": 1483225202, "userId": "u0", "sessionStart": True, "sessionStop": False, "id": "raw-a", "canonicalUrl": "http://adressa.no/a", "url": "http://adressa.no/a", "title": "Title A", "category1": "news|a"},
        {"eventId": 2, "time": 1483225262, "userId": "u0", "sessionStart": False, "sessionStop": True, "id": "raw-c", "canonicalUrl": "http://adressa.no/c", "url": "http://adressa.no/c", "title": "Title C", "category1": "news|c"},
        {"eventId": 3, "time": 1483226202, "userId": "u1", "sessionStart": True, "sessionStop": False, "id": "raw-a", "canonicalUrl": "http://adressa.no/a", "url": "http://adressa.no/a", "title": "Title A", "category1": "news|a"},
        {"eventId": 4, "time": 1483226262, "userId": "u1", "sessionStart": False, "sessionStop": True, "id": "raw-d", "canonicalUrl": "http://adressa.no/d", "url": "http://adressa.no/d", "title": "Title D", "category1": "news|d"},
        {"eventId": 5, "time": 1483227202, "userId": "u2", "sessionStart": True, "sessionStop": False, "id": "raw-c", "canonicalUrl": "http://adressa.no/c", "url": "http://adressa.no/c", "title": "Title C", "category1": "news|c"},
        {"eventId": 6, "time": 1483227262, "userId": "u2", "sessionStart": False, "sessionStop": True, "id": "raw-d", "canonicalUrl": "http://adressa.no/d", "url": "http://adressa.no/d", "title": "Title D", "category1": "news|d"},
        {"eventId": 7, "time": 1483228202, "userId": "u3", "sessionStart": True, "sessionStop": True, "id": "raw-b", "canonicalUrl": "http://adressa.no/b", "url": "http://adressa.no/b", "title": "Title B", "category1": "news|b"},
    ]
    (root / "raw" / "one_week" / "20170101").write_text(
        "\n".join(json.dumps(event) for event in raw_events) + "\n",
        encoding="utf-8",
    )
    return root


if __name__ == "__main__":
    main()
