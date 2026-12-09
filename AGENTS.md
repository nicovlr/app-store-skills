# Working on this repository

Seven Agent Skills (SKILL.md folders) for iOS and macOS developers. `skills/app-store-audit/scripts/` holds the
only code; the other skills call its `audit.py`. Users install all folders together (`install.sh`).

- Python 3.9+ standard library and the system `openssl` only. No `pip install`, no network in tests.
- Read-only toward App Store Connect. A write goes through `Client.request(..., allow_write=True)` behind `--yes`.
- Never commit real data: no `.p8`, config, downloaded report, real count, id or review text. Fixtures are synthetic.
- Every change to a computed number comes with a test. Run `python3 -m unittest` from the repository root.
- Keep each SKILL.md short; details go to `skills/app-store-audit/references/`.
- github.com/nicovlr/app-store-wrapped is built from this repository (`tools/build_wrapped_repo.py`, its README in
  `tools/wrapped-repo/`). Never edit it by hand: change this one, build into a clone of it, commit there.
