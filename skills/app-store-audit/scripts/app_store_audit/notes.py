"""Release notes: the raw material ("what changed" from git, what you wrote last time, which locales the
App Store expects) and a checker for drafted notes. Nothing is uploaded: the user pastes the result into
App Store Connect, or feeds it to their own release tooling."""
from __future__ import annotations

import json
import re
import subprocess
from typing import Dict, List, Optional

WHATS_NEW_LIMIT = 4000
PROMO_LIMIT = 170
INTERNAL = re.compile(r"^(merge|wip|chore|ci|build|bump|release|version|test|tests|refactor|style|docs?|lint|format)\b[:(\s]?",
                      re.IGNORECASE)


def git(repo: str, *args: str, run=subprocess.run) -> str:
    result = run(["git", "-C", repo, *args], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError((result.stderr or "git failed").strip().splitlines()[0])
    return result.stdout


def commits_since(repo: str, since: Optional[str] = None, run=subprocess.run) -> dict:
    """Commits from `since` (a tag, a commit, or a YYYY-MM-DD date; default: the newest tag) to HEAD."""
    ref = since
    if ref is None:
        try:
            ref = git(repo, "describe", "--tags", "--abbrev=0", run=run).strip() or None
        except RuntimeError:
            ref = None
    args = ["log", "--no-merges", "--date=short", "--pretty=format:%h%x09%ad%x09%s"]
    if ref and re.fullmatch(r"\d{4}-\d{2}-\d{2}", ref):
        args.append(f"--since={ref}")
    elif ref:
        args.append(f"{ref}..HEAD")
    else:
        args.append("-n200")
    out = []
    for line in git(repo, *args, run=run).splitlines():
        parts = line.split("\t", 2)
        if len(parts) == 3:
            out.append({"hash": parts[0], "date": parts[1], "subject": parts[2],
                        "internal": bool(INTERNAL.match(parts[2]))})
    return {"repo": repo, "since": ref or "(no tag: last 200 commits)", "commits": out}


def language(locale: str) -> str:
    return (locale or "").split("-")[0].lower()


def check(notes: Dict[str, str], limit: int = WHATS_NEW_LIMIT) -> List[dict]:
    """Per locale: length, empty text, text identical to another language (probably not translated),
    placeholders left in."""
    out = []
    by_text: Dict[str, List[str]] = {}
    for locale, text in notes.items():
        by_text.setdefault((text or "").strip(), []).append(locale)
    for locale, text in sorted(notes.items()):
        text = text or ""
        findings = []
        if not text.strip():
            findings.append("empty")
        if len(text) > limit:
            findings.append(f"{len(text)} characters, over the {limit} limit")
        twins = [l for l in by_text.get(text.strip(), []) if l != locale and language(l) != language(locale)]
        if text.strip() and twins:
            findings.append("same text as " + ", ".join(sorted(twins)) + " (not translated?)")
        if re.search(r"\b(TODO|TBD|XXX|lorem ipsum)\b|\{\{|\}\}", text, re.IGNORECASE):
            findings.append("placeholder left in the text")
        out.append({"locale": locale, "characters": len(text), "findings": findings})
    return out


def render_context(log: dict, metadata: Optional[dict]) -> List[str]:
    lines = ["# Release notes: raw material", "", f"## Changes in `{log['repo']}` since {log['since']}", ""]
    user = [c for c in log["commits"] if not c["internal"]]
    internal = [c for c in log["commits"] if c["internal"]]
    if not log["commits"]:
        lines += ["No commit found in that range.", ""]
    for c in user:
        lines.append(f"- {c['date']} `{c['hash']}` {c['subject']}")
    if internal:
        lines += ["", f"Probably internal ({len(internal)}, leave out unless users notice them): "
                  + "; ".join(c["subject"] for c in internal[:15])]
    lines.append("")
    if metadata and metadata.get("versions"):
        locales = sorted(metadata["locales"])
        lines += [f"## App Store locales ({len(locales)})", "", ", ".join(locales), "",
                  f"What's New: at most {WHATS_NEW_LIMIT} characters per locale. Promotional text (no review needed, "
                  f"no effect on search): at most {PROMO_LIMIT}.", ""]
        for v in metadata["versions"]:
            lines += [f"## What's New of version {v['version']} ({v['state']}, created {v['created']})", ""]
            texts = {k: (l.get("whatsNew") or "").strip() for k, l in v["localizations"].items()}
            if not any(texts.values()):
                lines += ["(empty in every locale)", ""]
                continue
            for locale in sorted(texts):
                if texts[locale]:
                    lines.append(f"- **{locale}**: {' / '.join(texts[locale].splitlines())}")
            lines.append("")
    else:
        lines += ["App Store metadata not read (no API key configured or no access): locales unknown.", ""]
    return lines


def load_notes(path: str) -> Dict[str, str]:
    """A JSON object {locale: text}, or a text file with `## <locale>` headings."""
    with open(path, encoding="utf-8") as f:
        raw = f.read()
    try:
        value = json.loads(raw)
        if isinstance(value, dict):
            return {str(k): str(v) for k, v in value.items()}
    except ValueError:
        pass
    notes, current, buf = {}, None, []
    for line in raw.splitlines():
        m = re.match(r"^#{1,3}\s*([A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,4})?)\s*$", line.strip())
        if m:
            if current:
                notes[current] = "\n".join(buf).strip()
            current, buf = m.group(1), []
        elif current:
            buf.append(line)
    if current:
        notes[current] = "\n".join(buf).strip()
    return notes
