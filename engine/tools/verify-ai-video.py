"""Explicit local integration proof using the unchanged, hash-pinned ai-video renderer.

Requires preinstalled consumer dependencies and FFmpeg/FFprobe. Never installs,
fetches, mocks the renderer, changes consumer source, or overwrites destinations.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import sys
from pathlib import Path


def git_blob(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def check(condition: bool, code: str) -> None:
    if not condition:
        raise ValueError(code)


def read(path: Path, limit: int = 2_000_000) -> bytes:
    check(path.is_file() and not path.is_symlink(), "INPUT_NOT_REGULAR_FILE")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    check(len(data) <= limit, "INPUT_TOO_LARGE")
    return data


def verify(consumer: Path, proof: Path, output: Path) -> dict:
    pin = json.loads(read(Path(__file__).resolve().parents[1] / "fixtures/ai-video/consumer-pin.json"))
    consumer = consumer.resolve(strict=True)
    proof = proof.resolve(strict=True)
    # The caller deliberately selects trusted installed code, not an imported plugin.
    for name, expected in pin["files"].items():
        path = consumer.joinpath(*name.split("/"))
        check(path.resolve().is_relative_to(consumer), "CONSUMER_LINK_OUTSIDE_ROOT")
        check(git_blob(read(path)) == expected, "CONSUMER_SOURCE_CHANGED")
    check(not any(name == "app" or name.startswith("app.") for name in sys.modules), "CONSUMER_ALREADY_IMPORTED")
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(consumer))
    renderer = importlib.import_module("app.composition.render")
    media = importlib.import_module("app.media_runtime")
    tools = media.runtime_status()
    check(tools["tools_ready"], "MEDIA_TOOLS_NOT_READY")
    output.mkdir(parents=False, exist_ok=False)
    report = {"schema": "yayay.ai-video-proof/0.1", "status": "FAIL", "consumer": pin,
              "scope": "Two original silent static-storyboard fixtures; API rendering and full decode.",
              "productions": {}, "not_run": ["clean_dependency_restore", "Node24", "full_yayay_suite",
                "full_ai_video_suite", "Windows", "speech_synthesis", "game_integration"]}
    try:
        for name in ("reveal", "conceal"):
            source = proof / f"{name}-export"
            check(not (source / ".incomplete").exists() and
                  not (source / "production/.importing").exists(), "INCOMPLETE_EXPORT")
            project_bytes = read(source / "production/project.json")
            provenance = json.loads(read(source / "provenance.json"))
            check(provenance["projectFileSha256"] == hashlib.sha256(project_bytes).hexdigest(), "EXPORT_PROJECT_CHANGED")
            check(provenance["target"]["revision"] == pin["revision"], "CONSUMER_PIN_MISMATCH")
            destination = output / name
            receipt = renderer.render_project(source / "production", destination, timeout=120)
            checked = renderer.verify_output(destination, decode=True)
            check(checked == receipt, "RECEIPT_CHANGED")
            check(receipt["validation"]["video_frames"] == provenance["totalFrames"], "FRAME_COUNT_CHANGED")
            report["productions"][name] = {"source": provenance["source"],
                "projectFileSha256": provenance["projectFileSha256"],
                "validation": receipt["validation"], "files": receipt["files"],
                "environment": receipt["environment"]}
        # Check every consumer module actually imported, not merely a convenient subset.
        for name, module in list(sys.modules.items()):
            if name == "app" or name.startswith("app."):
                location = Path(module.__file__).resolve()
                check(location.is_relative_to(consumer), "UNEXPECTED_CONSUMER_MODULE")
                member = location.relative_to(consumer).as_posix()
                check(member in pin["files"] and git_blob(read(location)) == pin["files"][member],
                      "UNPINNED_CONSUMER_MODULE")
        report["status"] = "PASS"
    except Exception as error:
        report["error_type"] = type(error).__name__  # No native paths or raw source in report.
        raise
    finally:
        with (output / "proof.json").open("x", encoding="utf-8") as stream:
            stream.write(json.dumps(report, indent=2) + "\n")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--consumer-root", type=Path, required=True)
    parser.add_argument("--proof-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = verify(args.consumer_root, args.proof_root, args.output)
    except (ImportError, FileNotFoundError):
        print("BLOCKED: required input or preinstalled consumer dependency is missing", file=sys.stderr)
        return 2
    except Exception as error:
        print(f"FAIL: {type(error).__name__}; no accepted integration result", file=sys.stderr)
        return 1
    print(json.dumps({"status": result["status"], "productions": list(result["productions"])}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
