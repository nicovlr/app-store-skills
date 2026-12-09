# Contributing

Thanks for helping. A few rules keep these skills trustworthy:

1. **No dependencies.** Python 3.9+ standard library and the system `openssl` only.
2. **Read-only by default.** A new call that changes anything in App Store Connect must go through
   `Client.request(..., allow_write=True)`, behind an explicit `--yes` flag, and be documented in the `SKILL.md` that uses it.
3. **Never commit real data.** No `.p8`, no config, no downloaded report, no real numbers, ids or review text.
   Test fixtures in `tests/fixtures/` are made up; keep them small.
4. **Tests.** Every change to how a number is computed comes with a test. Run `python3 -m unittest` from the
   repository root before opening a pull request.
5. **Keep `SKILL.md` short.** Details go to `references/`.

Apple changed a column or a report name? Open an issue with the header line of the file (column names only) and the
report name, without any data row.
