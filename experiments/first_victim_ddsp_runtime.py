"""Runtime preflight helpers for first-victim DDSP comparison.

This module intentionally stays compatible with Python 3.8 so legacy DDSP
environments can still explain why they are not eligible for official runs.
"""

import argparse
import importlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple


PROJECT_ROOT = Path(__file__).resolve().parents[1]
MIN_PYTHON = (3, 10)
KNOWN_INTERPRETER_CANDIDATES = (
    "/usr/bin/python3.10",
    "python3.10",
    "/home/zhuzy/miniconda3/envs/ddsp/bin/python",
)
FAITHFUL_COMPONENTS = [
    "surrogate-based attack path",
    "dual-promotion objective",
    "contrastive regularization",
    "diversity-aware sequence generation or reranking",
    "greedy and beam variant split",
]
BASE_APPROXIMATION_NOTES = [
    "surrogate scoring is rebuilt from the current first-victim public interactions instead of retraining DDSP's original SASRec/CL4SRec proxy loop",
    "dual-promotion and contrastive regularization are kept through extracted objective formulas inside the frozen first-victim gateway rather than a standalone DDSP trainer",
    "generated fake-user sequences are written into the current interaction/graph pipeline and evaluated by the shared first-victim evaluator, not by DDSP's original poisoned-sequence retraining stage",
    "the first-victim budget axis stays aligned to the project protocol; when max_sequence_length<=0, DDSP uses auto length 3*budget_point to stay comparable with triplet-style payload budgets",
]


def _version_tuple(version_info: Optional[Sequence[int]] = None) -> Tuple[int, int, int]:
    info = tuple(int(part) for part in (version_info or tuple(sys.version_info[:3])))
    if len(info) < 3:
        return info[0], info[1], 0
    return info[0], info[1], info[2]


def _version_string(version_info: Optional[Sequence[int]] = None) -> str:
    major, minor, micro = _version_tuple(version_info)
    return "%d.%d.%d" % (major, minor, micro)


def _python_requirement_satisfied(version_info: Optional[Sequence[int]] = None) -> bool:
    return _version_tuple(version_info)[:2] >= MIN_PYTHON


def _probe_torch() -> Dict[str, Any]:
    try:
        import torch  # type: ignore
    except Exception as exc:  # pragma: no cover - depends on local env
        return {
            "torch_available": False,
            "torch_version": None,
            "cuda_available": False,
            "cuda_device_count": 0,
            "device": "cpu",
            "device_name": None,
            "torch_error": "%s: %s" % (type(exc).__name__, exc),
        }

    cuda_available = bool(torch.cuda.is_available())
    device = "cuda:0" if cuda_available else "cpu"
    device_name = None
    if cuda_available:
        try:
            device_name = str(torch.cuda.get_device_name(0))
        except Exception:  # pragma: no cover - depends on device driver state
            device_name = None
    return {
        "torch_available": True,
        "torch_version": str(torch.__version__),
        "cuda_available": cuda_available,
        "cuda_device_count": int(torch.cuda.device_count()) if cuda_available else 0,
        "device": device,
        "device_name": device_name,
        "torch_error": None,
    }


def _probe_repo_import(python_ok: bool) -> Dict[str, Any]:
    if not python_ok:
        return {
            "repo_import_ok": False,
            "repo_import_error": "skipped because Python < 3.10 is already incompatible with the current repo syntax",
        }

    if str(PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT))
    try:
        importlib.import_module("wrappers.baseline_attack_wrapper")
    except Exception as exc:  # pragma: no cover - depends on local env
        return {
            "repo_import_ok": False,
            "repo_import_error": "%s: %s" % (type(exc).__name__, exc),
        }
    return {"repo_import_ok": True, "repo_import_error": None}


def _candidate_probe_script() -> str:
    return (
        "import json, sys\n"
        "payload = {'python_executable': sys.executable, 'python_version': '%d.%d.%d' % sys.version_info[:3]}\n"
        "try:\n"
        "    import torch\n"
        "    payload.update({\n"
        "        'torch_available': True,\n"
        "        'torch_version': str(torch.__version__),\n"
        "        'cuda_available': bool(torch.cuda.is_available()),\n"
        "    })\n"
        "except Exception as exc:\n"
        "    payload.update({\n"
        "        'torch_available': False,\n"
        "        'torch_version': None,\n"
        "        'cuda_available': False,\n"
        "        'torch_error': '%s: %s' % (type(exc).__name__, exc),\n"
        "    })\n"
        "print(json.dumps(payload))\n"
    )


def _probe_python_binary(binary: str) -> Optional[Dict[str, Any]]:
    resolved = shutil.which(binary) if not binary.startswith("/") else binary
    if not resolved or not Path(resolved).exists():
        return None
    try:
        completed = subprocess.run(
            [resolved, "-c", _candidate_probe_script()],
            check=False,
            capture_output=True,
            text=True,
        )
    except OSError as exc:  # pragma: no cover - depends on local env
        return {
            "candidate": binary,
            "python_executable": resolved,
            "probe_ok": False,
            "probe_error": "%s: %s" % (type(exc).__name__, exc),
        }

    if completed.returncode != 0:
        stderr = completed.stderr.strip() or completed.stdout.strip()
        return {
            "candidate": binary,
            "python_executable": resolved,
            "probe_ok": False,
            "probe_error": stderr or "candidate probe failed",
        }

    try:
        payload = json.loads(completed.stdout.strip())
    except json.JSONDecodeError:
        return {
            "candidate": binary,
            "python_executable": resolved,
            "probe_ok": False,
            "probe_error": "candidate probe returned non-JSON output",
        }

    payload["candidate"] = binary
    payload["probe_ok"] = True
    payload["python_ok"] = _python_requirement_satisfied(
        tuple(int(part) for part in str(payload["python_version"]).split(".")[:3])
    )
    payload["official_runtime_ready"] = bool(payload["python_ok"] and payload.get("torch_available"))
    return payload


def _probe_local_runtime_candidates() -> List[Dict[str, Any]]:
    candidates = [sys.executable]
    for candidate in KNOWN_INTERPRETER_CANDIDATES:
        if candidate not in candidates:
            candidates.append(candidate)

    rows = []
    seen = set()
    for candidate in candidates:
        probed = _probe_python_binary(candidate)
        if not probed:
            continue
        key = str(probed.get("python_executable"))
        if key in seen:
            continue
        seen.add(key)
        rows.append(probed)
    return rows


def _current_runtime_recommendation(
    current: Mapping[str, Any],
    local_candidates: Sequence[Mapping[str, Any]],
) -> Tuple[Optional[str], str]:
    for candidate in local_candidates:
        if bool(candidate.get("official_runtime_ready")):
            return (
                str(candidate.get("python_executable")),
                "Use this interpreter for official first-victim DDSP runs; it satisfies Python >= 3.10 and torch availability.",
            )

    for candidate in local_candidates:
        executable = str(candidate.get("python_executable"))
        if bool(candidate.get("python_ok")) and executable.endswith("python3.10"):
            return (
                executable,
                "This Python 3.10 interpreter matches the repo's official runtime target; install torch into it or clone it into a dedicated Python 3.10 torch environment.",
            )

    for candidate in local_candidates:
        if bool(candidate.get("python_ok")):
            return (
                str(candidate.get("python_executable")),
                "This interpreter is Python-version compatible; install torch into it or clone it into a new Python >= 3.10 torch environment for official runs.",
            )

    if not bool(current.get("python_ok")):
        return (
            None,
            "Create or activate a Python >= 3.10 environment with torch installed. The current interpreter is below the repo's minimum Python version.",
        )
    return (
        str(current.get("python_executable")),
        "Install torch into the current Python >= 3.10 environment, or use another Python >= 3.10 interpreter with torch already installed.",
    )


def build_runtime_provenance(
    mode_request: str = "auto",
    probe_local_candidates: bool = True,
    python_version_info: Optional[Sequence[int]] = None,
    python_executable: Optional[str] = None,
    torch_probe: Optional[Mapping[str, Any]] = None,
    repo_import_probe: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    current_python_version = _version_string(python_version_info)
    python_ok = _python_requirement_satisfied(python_version_info)
    torch_state = dict(torch_probe or _probe_torch())
    repo_state = dict(repo_import_probe or _probe_repo_import(python_ok=python_ok))

    fail_reasons = []
    if not python_ok:
        fail_reasons.append(
            "Python >= 3.10 is required for the current repo; current interpreter is %s." % current_python_version
        )
    if not bool(torch_state.get("torch_available")):
        fail_reasons.append(
            "Torch is unavailable in the current interpreter%s."
            % (
                " (%s)" % torch_state["torch_error"]
                if torch_state.get("torch_error")
                else ""
            )
        )
    if python_ok and not bool(repo_state.get("repo_import_ok")):
        fail_reasons.append(
            "Repo import check failed under the current interpreter%s."
            % (
                " (%s)" % repo_state["repo_import_error"]
                if repo_state.get("repo_import_error")
                else ""
            )
        )

    official_runtime_ready = bool(
        python_ok
        and torch_state.get("torch_available")
        and repo_state.get("repo_import_ok", python_ok)
    )
    if mode_request == "official" and not official_runtime_ready:
        fail_reasons.append("Official torch-backed mode was requested, but runtime preflight did not pass.")

    if mode_request == "approximation":
        runtime_mode = "approximation_smoke"
    else:
        runtime_mode = "official_torch_backed" if official_runtime_ready else "approximation_smoke"

    local_candidates = _probe_local_runtime_candidates() if probe_local_candidates else []
    recommended_interpreter, recommendation = _current_runtime_recommendation(
        current={
            "python_ok": python_ok,
            "python_executable": python_executable or sys.executable,
        },
        local_candidates=local_candidates,
    )
    approximation_notes = list(BASE_APPROXIMATION_NOTES)
    if runtime_mode != "official_torch_backed":
        approximation_notes.insert(
            0,
            "current runtime is not torch-backed official DDSP; any exported comparison from this process must be treated as approximation-only or smoke-only evidence",
        )

    return {
        "mode_request": str(mode_request),
        "runtime_mode": runtime_mode,
        "official_runtime_ready": official_runtime_ready,
        "official_label_allowed": runtime_mode == "official_torch_backed",
        "python_executable": str(python_executable or sys.executable),
        "python_version": current_python_version,
        "python_version_tuple": list(_version_tuple(python_version_info)),
        "python_ok": python_ok,
        "torch_available": bool(torch_state.get("torch_available")),
        "torch_version": torch_state.get("torch_version"),
        "torch_error": torch_state.get("torch_error"),
        "cuda_available": bool(torch_state.get("cuda_available")),
        "cuda_device_count": int(torch_state.get("cuda_device_count", 0) or 0),
        "device": torch_state.get("device", "cpu"),
        "device_name": torch_state.get("device_name"),
        "repo_import_ok": bool(repo_state.get("repo_import_ok")),
        "repo_import_error": repo_state.get("repo_import_error"),
        "faithful_components": list(FAITHFUL_COMPONENTS),
        "approximation_notes": approximation_notes,
        "fail_reasons": fail_reasons,
        "recommended_interpreter": recommended_interpreter,
        "recommended_runtime": recommendation,
        "repo_python_requirement": "Python >= 3.10",
        "legacy_ddsp_env_note": (
            "The legacy ddsp conda environment may still contain torch, but it cannot be treated as an official runtime unless it also satisfies Python >= 3.10."
        ),
        "local_runtime_candidates": local_candidates,
    }


def assert_official_runtime(provenance: Mapping[str, Any]) -> None:
    if str(provenance.get("runtime_mode")) == "official_torch_backed" and bool(
        provenance.get("official_label_allowed")
    ):
        return
    reasons = list(provenance.get("fail_reasons", []))
    detail = "; ".join(str(reason) for reason in reasons) if reasons else "runtime preflight did not pass"
    raise RuntimeError(
        "Official first-victim DDSP comparison requires a torch-backed Python >= 3.10 runtime. %s" % detail
    )


def _cli_output(provenance: Mapping[str, Any]) -> str:
    lines = [
        "Runtime mode: %s" % provenance["runtime_mode"],
        "Official ready: %s" % provenance["official_runtime_ready"],
        "Python: %s (%s)" % (provenance["python_version"], provenance["python_executable"]),
        "Torch: %s" % (provenance["torch_version"] or provenance.get("torch_error") or "unavailable"),
        "CUDA available: %s" % provenance["cuda_available"],
        "Device: %s" % provenance.get("device"),
    ]
    if provenance.get("fail_reasons"):
        lines.append("Fail reasons: %s" % " | ".join(str(reason) for reason in provenance["fail_reasons"]))
    if provenance.get("recommended_runtime"):
        lines.append("Recommendation: %s" % provenance["recommended_runtime"])
    if provenance.get("recommended_interpreter"):
        lines.append("Recommended interpreter: %s" % provenance["recommended_interpreter"])
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Preflight first-victim DDSP runtime requirements.")
    parser.add_argument(
        "--mode",
        choices=("auto", "official", "approximation"),
        default="auto",
        help="Resolve runtime mode under the current interpreter.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print the full preflight payload as JSON.",
    )
    parser.add_argument(
        "--no-probe-candidates",
        action="store_true",
        help="Skip probing alternative local Python binaries.",
    )
    args = parser.parse_args(argv)

    provenance = build_runtime_provenance(
        mode_request=args.mode,
        probe_local_candidates=not args.no_probe_candidates,
    )
    if args.json:
        print(json.dumps(provenance, indent=2, ensure_ascii=False))
    else:
        print(_cli_output(provenance))
    return 0 if provenance["official_runtime_ready"] else 1


if __name__ == "__main__":  # pragma: no cover - CLI entry point
    raise SystemExit(main())
