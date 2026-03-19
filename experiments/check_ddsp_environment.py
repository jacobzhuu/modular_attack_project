"""Check whether the current Python environment can run the local DDSP project."""

from __future__ import annotations

import argparse
import importlib
import json
from pathlib import Path
import sys
from typing import Any, Callable, Mapping, Sequence

DEFAULT_DDSP_ROOT = Path("/home/zhuzy/projects/DDSP")
REQUIRED_PACKAGES = (
    "torch",
    "numpy",
    "numba",
    "tqdm",
    "sklearn",
    "matplotlib",
)
DDSP_IMPORT_TARGETS = (
    "SELFRec",
    "util.attack_tool",
    "model.sequential.SASRec",
    "model.attack.SASRec_CleaR_BlackBox_Diversity_3",
)
PACKAGE_VERSION_RANGES = {
    "torch": {"min": (2, 4), "max": (2, 5)},
    "numpy": {"min": (1, 24), "max": (1, 27)},
    "numba": {"min": (0, 58), "max": (0, 59)},
    "tqdm": {"min": (4, 67), "max": (5, 0)},
    "sklearn": {"min": (1, 3), "max": (1, 4)},
    "matplotlib": {"min": (3, 7), "max": (3, 8)},
}


def _version_prefix(version: str | None) -> tuple[int, ...]:
    if not version:
        return tuple()
    prefix = str(version).split("+", 1)[0]
    parts: list[int] = []
    for chunk in prefix.split("."):
        digits = "".join(char for char in chunk if char.isdigit())
        if not digits:
            break
        parts.append(int(digits))
    return tuple(parts)


def _version_in_range(version: str | None, package_name: str) -> bool:
    range_spec = PACKAGE_VERSION_RANGES.get(package_name)
    if not range_spec:
        return True
    parsed = _version_prefix(version)
    if not parsed:
        return False
    minimum = tuple(range_spec["min"])
    maximum = tuple(range_spec["max"])
    padded = parsed + (0,) * max(0, len(minimum) - len(parsed))
    return padded >= minimum and padded < maximum


def _package_probe(
    package_name: str,
    importer: Callable[[str], Any] = importlib.import_module,
) -> dict[str, Any]:
    try:
        module = importer(package_name)
    except Exception as exc:  # pragma: no cover - depends on local env
        return {
            "name": package_name,
            "ok": False,
            "version": None,
            "version_ok": False,
            "expected_range": PACKAGE_VERSION_RANGES.get(package_name),
            "error": f"{type(exc).__name__}: {exc}",
        }
    return {
        "name": package_name,
        "ok": True,
        "version": getattr(module, "__version__", None),
        "version_ok": _version_in_range(getattr(module, "__version__", None), package_name),
        "expected_range": PACKAGE_VERSION_RANGES.get(package_name),
        "error": None,
    }


def _ddsp_import_probe(
    module_name: str,
    ddsp_root: Path,
    importer: Callable[[str], Any] = importlib.import_module,
) -> dict[str, Any]:
    ddsp_root_resolved = ddsp_root.resolve()
    added_path = False
    if str(ddsp_root_resolved) not in sys.path:
        sys.path.insert(0, str(ddsp_root_resolved))
        added_path = True
    try:
        importer(module_name)
    except Exception as exc:  # pragma: no cover - depends on local env
        result = {
            "name": module_name,
            "ok": False,
            "error": f"{type(exc).__name__}: {exc}",
        }
    else:
        result = {
            "name": module_name,
            "ok": True,
            "error": None,
        }
    finally:
        if added_path:
            try:
                sys.path.remove(str(ddsp_root_resolved))
            except ValueError:
                pass
    return result


def _ddsp_config_probe(
    ddsp_root: Path,
    importer: Callable[[str], Any] = importlib.import_module,
) -> dict[str, Any]:
    ddsp_root_resolved = ddsp_root.resolve()
    config_path = ddsp_root_resolved / "conf" / "ddsp_beauty.conf"
    if not config_path.exists():
        return {
            "ok": False,
            "config_path": str(config_path),
            "error": "ddsp_beauty.conf is missing",
        }

    added_path = False
    if str(ddsp_root_resolved) not in sys.path:
        sys.path.insert(0, str(ddsp_root_resolved))
        added_path = True
    try:
        model_conf_module = importer("util.conf")
        config = model_conf_module.ModelConf(str(config_path))
    except Exception as exc:  # pragma: no cover - depends on local env
        result = {
            "ok": False,
            "config_path": str(config_path),
            "error": f"{type(exc).__name__}: {exc}",
        }
    else:
        result = {
            "ok": True,
            "config_path": str(config_path),
            "rec_model_name": config["rec.model.name"],
            "attack_model_name": config["attack.model.name"],
            "error": None,
        }
    finally:
        if added_path:
            try:
                sys.path.remove(str(ddsp_root_resolved))
            except ValueError:
                pass
    return result


def build_ddsp_environment_report(
    ddsp_root: Path = DEFAULT_DDSP_ROOT,
    importer: Callable[[str], Any] = importlib.import_module,
) -> dict[str, Any]:
    package_rows = [_package_probe(package_name, importer=importer) for package_name in REQUIRED_PACKAGES]
    import_rows = [_ddsp_import_probe(module_name, ddsp_root=ddsp_root, importer=importer) for module_name in DDSP_IMPORT_TARGETS]
    config_probe = _ddsp_config_probe(ddsp_root=ddsp_root, importer=importer)
    ready = (
        all(row["ok"] and row["version_ok"] for row in package_rows)
        and all(row["ok"] for row in import_rows)
        and bool(config_probe["ok"])
    )
    fail_reasons = [
        *(f"missing package/import: {row['name']} ({row['error']})" for row in package_rows if not row["ok"]),
        *(
            f"package version mismatch: {row['name']}=={row['version']} expected {row['expected_range']}"
            for row in package_rows
            if row["ok"] and not row["version_ok"]
        ),
        *(f"DDSP import failed: {row['name']} ({row['error']})" for row in import_rows if not row["ok"]),
    ]
    if not config_probe["ok"]:
        fail_reasons.append(f"DDSP config probe failed: {config_probe['error']}")
    return {
        "python_executable": sys.executable,
        "python_version": sys.version.splitlines()[0],
        "ddsp_root": str(ddsp_root.resolve()),
        "packages": package_rows,
        "ddsp_imports": import_rows,
        "ddsp_config_probe": config_probe,
        "ddsp_environment_ready": ready,
        "recommended_update_command": "conda env update -n modular-attack -f environment.yml --prune",
        "verification_command": f"{sys.executable} experiments/check_ddsp_environment.py --ddsp-root {ddsp_root.resolve()} --json",
        "fail_reasons": fail_reasons,
    }


def _summary_lines(report: Mapping[str, Any]) -> list[str]:
    lines = [
        f"Python: {report['python_version']}",
        f"Executable: {report['python_executable']}",
        f"DDSP root: {report['ddsp_root']}",
        f"DDSP environment ready: {report['ddsp_environment_ready']}",
    ]
    for row in report["packages"]:
        status = "OK" if row["ok"] else "FAIL"
        detail = row["version"] or row["error"] or ""
        if row["ok"] and not row["version_ok"]:
            status = "FAIL"
            detail = f"{detail} expected {row['expected_range']}".strip()
        lines.append(f"package {row['name']}: {status} {detail}".rstrip())
    for row in report["ddsp_imports"]:
        status = "OK" if row["ok"] else "FAIL"
        detail = row["error"] or ""
        lines.append(f"import {row['name']}: {status} {detail}".rstrip())
    config_probe = report["ddsp_config_probe"]
    config_status = "OK" if config_probe["ok"] else "FAIL"
    config_detail = (
        f"{config_probe['rec_model_name']} / {config_probe['attack_model_name']}"
        if config_probe["ok"]
        else config_probe["error"]
    )
    lines.append(f"config probe: {config_status} {config_detail}".rstrip())
    if report["fail_reasons"]:
        lines.append("Fail reasons:")
        lines.extend(f"- {reason}" for reason in report["fail_reasons"])
    return lines


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check whether the current environment can run DDSP.")
    parser.add_argument(
        "--ddsp-root",
        type=Path,
        default=DEFAULT_DDSP_ROOT,
        help="Path to the local DDSP repository.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print the full report as JSON.",
    )
    args = parser.parse_args(argv)

    report = build_ddsp_environment_report(ddsp_root=args.ddsp_root)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print("\n".join(_summary_lines(report)))
    return 0 if report["ddsp_environment_ready"] else 1


if __name__ == "__main__":  # pragma: no cover - CLI entry point
    raise SystemExit(main())
