# Repo conventions (not loaded every turn)

- Commit and push with `python3 tools/sync.py "message"` (adds the session trailer, retries pushes).
- Fetch web pages with `python3 tools/fetch.py OUTDIR URL...` and grep the saved text instead of pasting pages into context.
- Do not commit user-supplied PDFs or manuals; cite them in specs as "user-supplied document: <title/number>". `*.pdf` is git-ignored to enforce this.
- Reference photos may be committed under `/reference/` (they are spec input); renders and `.blend` files are not.
