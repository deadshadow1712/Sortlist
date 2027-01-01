"""Export the checked-out app for the separate Home Assistant test repository."""

import argparse
import re
import shutil
import subprocess
from pathlib import Path


ASSETS = Path(__file__).resolve().with_name("test-assets")


def replace(text, pattern, replacement):
    if len(re.findall(pattern, text, re.MULTILINE)) != 1:
        raise ValueError(f"Expected exactly one match for {pattern}")
    return re.sub(pattern, replacement, text, flags=re.MULTILINE)


def prepare(out: Path, build_number: int):
    if build_number < 1:
        raise ValueError("Build number must be positive")
    out = out.resolve()
    if out == Path.cwd() or (out.exists() and any(out.iterdir())):
        raise ValueError("Use an empty output directory")

    # Exclude workflows, tests, local databases, secrets and build caches.
    files = subprocess.check_output(
        ["git", "ls-files", "-z", "--", "repository.yaml", "sortlist/"]
    ).decode("utf-8").split("\0")
    for name in filter(None, files):
        src = Path(name)
        if src.resolve() != src.absolute() or not src.is_file():
            raise ValueError(f"Expected an ordinary app file: {src}")
        dest = out / src
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)

    repository = out / "repository.yaml"
    repo = replace(repository.read_text("utf-8"), r"^name: .+$", "name: Sortlist Test")
    repository.write_text(repo, "utf-8")

    app = out / "sortlist"
    config = app / "config.yaml"
    text = config.read_text("utf-8")
    base, = re.findall(r"""^version: ["']?([0-9A-Za-z.+-]+)["']?$""", text, re.MULTILINE)
    version = f"{base}-test.{build_number}"
    for key, value in {
        "name": "Sortlist Test",
        "panel_title": "Sortlist Test",
        "panel_icon": "mdi:flask-outline",
        "version": f'"{version}"',
        "description": f"Testumgebung für Sortlist {base} mit getrennten Teständerungen.",
    }.items():
        text = replace(text, rf"^{key}: .+$", f"{key}: {value}")
    config.write_text(text, "utf-8")

    for name in ("icon.png", "logo.png"):
        shutil.copyfile(ASSETS / name, app / name)
    shutil.copyfile(ASSETS / "mark.svg", app / "www/assets/mark.svg")
    (app / "www/test-channel").write_text("test\n", "utf-8")
    index = app / "www/index.html"
    banner = (
        '<div class="test-banner">'
        f'Sortlist Test · Eigener Bestand · {base} ({build_number})</div>'
    )
    html = replace(index.read_text("utf-8"), r"<body>", "<body>\n  " + banner)
    # Keep the banner and the UI in sync even if an older asset is still cached.
    for asset in ("app.js", "api.js", "csv.js", "backups.js", "statistics.js", "views.js", "overview.js", "speech.js", "mirror.js", "organization.js", "box-links.js", "trash.js", "style.css", "label-print.js", "labels.js", "formats.js", "search.js"):
        html = replace(html, re.escape(f'"./{asset}?v={base}"'), f'"./{asset}?v={version}"')
    index.write_text(html, "utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("build_number", type=int)
    args = parser.parse_args()
    prepare(args.out, args.build_number)
