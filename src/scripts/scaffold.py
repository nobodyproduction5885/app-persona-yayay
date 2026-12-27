"""Developer scaffolding utilities for extensions and modules."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from string import Template

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_ROOTS = [
    ROOT / "templates" / "scaffolds",
    ROOT / "src" / "templates" / "scaffolds",
]


class ScaffoldError(RuntimeError):
    """Raised when scaffolding fails due to invalid input or filesystem state."""


@dataclass(slots=True)
class ExtensionConfig:
    module_path: str
    directory: Path
    force: bool
    key: str
    name: str
    description: str
    event_name: str
    class_name: str


def _camel_case(token: str) -> str:
    cleaned = token.replace("-", "_")
    parts = [part for part in cleaned.split("_") if part]
    if not parts:
        return "Extension"
    name = "".join(part[:1].upper() + part[1:] for part in parts)
    if not name.endswith("Extension"):
        name += "Extension"
    return name


def _validate_module_path(module: str) -> list[str]:
    segments = [segment for segment in module.split(".") if segment]
    if not segments:
        raise ScaffoldError("Module name cannot be empty")
    for segment in segments:
        if not segment.isidentifier():
            raise ScaffoldError(f"Invalid Python identifier segment: '{segment}'")
    return segments


def _load_template(name: str, namespace: str = "extension") -> Template:
    for root in TEMPLATE_ROOTS:
        path = root / namespace / name
        if path.exists():
            return Template(path.read_text(encoding="utf-8"))
    searched = ", ".join(str(root / namespace) for root in TEMPLATE_ROOTS)
    raise ScaffoldError(f"Template '{name}' not found under any of: {searched}")


def _prepare_extension_config(args: argparse.Namespace) -> tuple[ExtensionConfig, Path]:
    segments = _validate_module_path(args.module)
    module_filename = segments[-1]

    target_root = Path(args.directory).expanduser().resolve()
    target_path = target_root.joinpath(*segments[:-1]) / f"{module_filename}.py"

    key = args.key or ".".join(segments)
    readable_name = args.name or " ".join(
        word.capitalize() for word in module_filename.replace("_", " ").split()
    )
    description = args.description or f"{readable_name} extension generated via scripts.scaffold"
    raw_event = getattr(args, "event", None)
    event_name = raw_event or f"extension.{'.'.join(segments)}.bootstrap"

    config = ExtensionConfig(
        module_path=".".join(segments),
        directory=target_root,
        force=bool(args.force),
        key=key,
        name=readable_name,
        description=description,
        event_name=event_name,
        class_name=_camel_case(module_filename),
    )
    return config, target_path


def _prepare_extension_package_config(
    args: argparse.Namespace,
) -> tuple[ExtensionConfig, Path, Path, tuple[str, ...]]:
    segments = _validate_module_path(args.package)
    package_root = Path(args.directory).expanduser().resolve()
    package_dir = package_root.joinpath(*segments)
    module_path = ".".join((*segments, "extension"))

    key = args.key or module_path
    readable_name = args.name or " ".join(
        word.capitalize() for word in segments[-1].replace("_", " ").split()
    )
    description = args.description or f"{readable_name} extension package scaffold"
    event_name = args.event or f"extension.{module_path}.bootstrap"

    config = ExtensionConfig(
        module_path=module_path,
        directory=package_root,
        force=bool(args.force),
        key=key,
        name=readable_name,
        description=description,
        event_name=event_name,
        class_name=_camel_case(segments[-1]),
    )
    extension_path = package_dir / "extension.py"
    return config, extension_path, package_dir, tuple(segments)


def _render_extension(config: ExtensionConfig) -> str:
    template = _load_template("module.py.tpl")
    payload = {
        "class_name": config.class_name,
        "readable_name": config.name,
        "key_literal": json.dumps(config.key),
        "name_literal": json.dumps(config.name),
        "description_literal": json.dumps(config.description),
        "event_name_literal": json.dumps(config.event_name),
    }
    return template.safe_substitute(payload)


def _render_extension_package(
    config: ExtensionConfig, package_dir: Path, segments: tuple[str, ...]
) -> dict[Path, str]:
    files: dict[Path, str] = {}
    files[package_dir / "extension.py"] = _render_extension(config)

    init_template = _load_template("__init__.py.tpl", namespace="extension_package")
    files[package_dir / "__init__.py"] = init_template.safe_substitute(
        {"class_name": config.class_name}
    )

    readme_template = _load_template("README.md.tpl", namespace="extension_package")
    files[package_dir / "README.md"] = readme_template.safe_substitute(
        {
            "package": ".".join(segments),
            "class_name": config.class_name,
            "module_path": config.module_path,
            "key": config.key,
            "event_name": config.event_name,
        }
    )

    tests_dir = package_dir / "tests"
    tests_template = _load_template("test_extension.py.tpl", namespace="extension_package")
    test_filename = f"test_{segments[-1].replace('-', '_')}_extension.py"
    files[tests_dir / test_filename] = tests_template.safe_substitute(
        {
            "module_path": config.module_path,
            "class_name": config.class_name,
            "key_literal": json.dumps(config.key),
        }
    )

    return files


def _write_file(path: Path, content: str, *, force: bool) -> None:
    if path.exists() and not force:
        raise ScaffoldError(f"File already exists at {path} (use --force to overwrite)")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def scaffold_extension(args: argparse.Namespace) -> int:
    config, target_path = _prepare_extension_config(args)
    rendered = _render_extension(config)
    _write_file(target_path, rendered, force=config.force)
    print(f"Extension scaffold written to {target_path}")
    return 0


def scaffold_persona_extension(args: argparse.Namespace) -> int:
    config, target_path = _prepare_extension_config(args)
    if target_path.exists() and not config.force:
        raise ScaffoldError(
            f"Target file {target_path} already exists. Use --force to overwrite."
        )

    payload = {
        "class_name": config.class_name,
        "key_literal": json.dumps(config.key),
        "name_literal": json.dumps(config.name),
        "description_literal": json.dumps(config.description),
    }
    template = _load_template("module.py.tpl", namespace="persona_extension")
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_text(template.safe_substitute(payload), encoding="utf-8")
    print(f"Created persona extension at {target_path}")
    return 0


def scaffold_collective_extension(args: argparse.Namespace) -> int:
    config, target_path = _prepare_extension_config(args)
    payload = {
        "class_name": config.class_name,
        "key_literal": json.dumps(config.key),
        "name_literal": json.dumps(config.name),
        "description_literal": json.dumps(config.description),
    }
    template = _load_template("module.py.tpl", namespace="collective_extension")
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_text(template.safe_substitute(payload), encoding="utf-8")
    print(f"Created collectives extension at {target_path}")
    return 0


def scaffold_extension_package(args: argparse.Namespace) -> int:
    config, extension_path, package_dir, segments = _prepare_extension_package_config(args)
    files = _render_extension_package(config, package_dir, segments)
    for path, content in files.items():
        _write_file(path, content, force=config.force)
    print(f"Extension package scaffold written to {package_dir}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    ext = subparsers.add_parser(
        "extension", help="Generate an extension module from the standard template"
    )
    ext.add_argument(
        "module", help="Dotted module path for the new extension (e.g., analytics.telemetry)"
    )
    ext.add_argument(
        "--directory",
        default=ROOT / "core" / "extensions",
        help="Target directory for the generated module (defaults to core/extensions)",
    )
    ext.add_argument(
        "--force", action="store_true", help="Overwrite existing files if they already exist"
    )
    ext.add_argument("--key", help="Extension registry key (defaults to the dotted module path)")
    ext.add_argument("--name", help="Human-readable extension name")
    ext.add_argument("--description", help="Extension description used in admin listings")
    ext.add_argument(
        "--event",
        help="Observability event name emitted during setup",
    )
    ext.set_defaults(func=scaffold_extension)

    pkg = subparsers.add_parser(
        "extension-package",
        help="Generate a full extension package with module, tests, and README",
    )
    pkg.add_argument(
        "package",
        help="Dotted package path for the new extension package (e.g., analytics.telemetry)",
    )
    pkg.add_argument(
        "--directory",
        default=ROOT / "core" / "extensions",
        help="Target directory for the generated package (defaults to core/extensions)",
    )
    pkg.add_argument("--force", action="store_true", help="Overwrite existing files if they already exist")
    pkg.add_argument("--key", help="Extension registry key (defaults to the dotted module path)")
    pkg.add_argument("--name", help="Human-readable extension name")
    pkg.add_argument("--description", help="Extension description used in documentation")
    pkg.add_argument(
        "--event",
        help="Observability event name emitted during setup",
    )
    pkg.set_defaults(func=scaffold_extension_package)

    persona = subparsers.add_parser(
        "persona-extension",
        help="Generate a persona preference extension module",
    )
    persona.add_argument(
        "module",
        help="Dotted module path for the new persona extension (e.g., personas.extensions.preferences)",
    )
    persona.add_argument(
        "--directory",
        default=ROOT / "personas" / "extensions",
        help="Target directory for the generated module (defaults to personas/extensions)",
    )
    persona.add_argument(
        "--force", action="store_true", help="Overwrite existing files if they already exist"
    )
    persona.add_argument(
        "--key", help="Extension registry key (defaults to the dotted module path)"
    )
    persona.add_argument("--name", help="Human-readable extension name")
    persona.add_argument(
        "--description", help="Extension description used in documentation"
    )
    persona.set_defaults(func=scaffold_persona_extension)

    collective = subparsers.add_parser(
        "collective-extension",
        help="Generate a collectives extension module",
    )
    collective.add_argument(
        "module",
        help="Dotted module path for the new collectives extension (e.g., collectives.extensions.plugins.audit)",
    )
    collective.add_argument(
        "--directory",
        default=ROOT / "collectives" / "extensions" / "plugins",
        help="Target directory (defaults to collectives/extensions/plugins)",
    )
    collective.add_argument(
        "--force", action="store_true", help="Overwrite existing files if they already exist"
    )
    collective.add_argument("--key", help="Extension registry key (defaults to the dotted module path)")
    collective.add_argument("--name", help="Human-readable extension name")
    collective.add_argument("--description", help="Extension description used in documentation")
    collective.set_defaults(func=scaffold_collective_extension)

    return parser


def main(argv: Iterable[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(None if argv is None else list(argv))
    handler: Callable[[argparse.Namespace], int] | None = getattr(args, "func", None)
    if handler is None:
        parser.error("No subcommand provided")
    try:
        return handler(args)
    except ScaffoldError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
