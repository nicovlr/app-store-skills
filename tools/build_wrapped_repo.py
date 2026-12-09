"""Build the standalone App Store Wrapped repository (github.com/nicovlr/app-store-wrapped) from this one.

    python3 -I tools/build_wrapped_repo.py OUT_DIR

OUT_DIR is a clone of nicovlr/app-store-wrapped, or an empty folder. Everything in it except `.git` is
replaced by:

- the two skills the Wrapped needs: `app-store-wrapped` and `app-store-audit` (its setup and engine),
  copied unchanged;
- `install.sh`, `LICENSE` and `.gitignore` from this repository;
- `README.md` and `CONTRIBUTING.md` from `tools/wrapped-repo/`, and the GIFs from `docs/images/wrapped-2026/`;
- its GitHub Pages site in `docs/` (Pages serves `main`, `/docs`): the page and `llms.txt` from
  `tools/wrapped-repo/site/`, the demo story from `docs/demo/index.html` (`tools/public_demo.py` writes it), and
  the GIFs and the social preview image;
- its own plugin and marketplace files, at this repository's version.

This repository is the only source. Never edit the other one by hand: change this one, build, commit there.
"""

import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = "nicovlr/app-store-wrapped"
NAME = "app-store-wrapped"
SKILLS = ("app-store-wrapped", "app-store-audit")
COPIED = ("install.sh", "LICENSE", ".gitignore")
IMAGES = ("story.gif", "card.gif", "social.png")
SITE = ("index.html", "llms.txt")
SKIP = shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store")
DESCRIPTION = ("The App Store Wrapped skill for Claude Code and Codex: your own App Store Connect data as a story "
               "to tap through with music, and MP4 and PNG files to post, for a week, a month, a year or since "
               "launch, in percentages only. Local, read-only, Python standard library only.")


def version() -> str:
    sys.path.insert(0, os.path.join(ROOT, "skills", "app-store-audit", "scripts"))
    try:
        from app_store_audit import __version__
    finally:
        sys.path.pop(0)
    return __version__


def manifests(ver: str) -> dict:
    home = "https://github.com/" + REPO
    plugin = {
        "$schema": "https://json.schemastore.org/claude-code-plugin-manifest.json",
        "name": NAME,
        "displayName": "App Store Wrapped",
        "version": ver,
        "description": DESCRIPTION,
        "author": {"name": "nicovlr", "url": "https://github.com/nicovlr"},
        "homepage": home,
        "repository": home,
        "license": "MIT",
        "keywords": ["app-store-connect", "ios", "macos", "wrapped", "indie-dev", "buildinpublic", "analytics",
                     "motion-design", "chatgpt"],
    }
    market = {
        "name": NAME,
        "owner": {"name": "nicovlr", "url": "https://github.com/nicovlr"},
        "description": "App Store Wrapped: your App Store year as a video, from your own App Store Connect data.",
        "plugins": [{"name": NAME, "source": "./",
                     "description": "An animated App Store Wrapped (MP4 and PNG) from your App Store Connect "
                                    "data, in percentages. Local and read-only."}],
    }
    return {".claude-plugin/plugin.json": plugin, ".claude-plugin/marketplace.json": market}


def build(out: str) -> list:
    """Replace everything in `out` but `.git`; return the paths written, relative to `out`."""
    os.makedirs(out, exist_ok=True)
    for name in os.listdir(out):
        if name == ".git":
            continue
        path = os.path.join(out, name)
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)
        else:
            os.remove(path)
    for skill in SKILLS:
        shutil.copytree(os.path.join(ROOT, "skills", skill), os.path.join(out, "skills", skill), ignore=SKIP)
    for name in COPIED:
        shutil.copy2(os.path.join(ROOT, name), os.path.join(out, name))
    src = os.path.join(ROOT, "tools", "wrapped-repo")
    for name in ("README.md", "CONTRIBUTING.md"):
        shutil.copy2(os.path.join(src, name), os.path.join(out, name))
    os.makedirs(os.path.join(out, "docs", "images"))
    for name in IMAGES:
        shutil.copy2(os.path.join(ROOT, "docs", "images", "wrapped-2026", name), os.path.join(out, "docs", "images", name))
    for name in SITE:
        shutil.copy2(os.path.join(src, "site", name), os.path.join(out, "docs", name))
    os.makedirs(os.path.join(out, "docs", "demo"))
    shutil.copy2(os.path.join(ROOT, "docs", "demo", "index.html"), os.path.join(out, "docs", "demo", "index.html"))
    open(os.path.join(out, "docs", ".nojekyll"), "w").close()      # plain files: no Jekyll build
    os.makedirs(os.path.join(out, ".claude-plugin"))
    for rel, data in manifests(version()).items():
        with open(os.path.join(out, rel), "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.write("\n")
    written = []
    for base, dirs, files in os.walk(out):
        dirs[:] = [d for d in dirs if d != ".git"]
        written += [os.path.relpath(os.path.join(base, f), out) for f in files]
    return sorted(written)


def main(argv: list) -> int:
    if len(argv) != 1:
        print(__doc__.strip().splitlines()[2].strip(), file=sys.stderr)
        return 2
    files = build(os.path.abspath(argv[0]))
    print("%d files written to %s (version %s)" % (len(files), argv[0], version()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
