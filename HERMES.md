# Hermes Agent Instructions

Use `AGENTS.md` as the canonical workflow for this repository.

When the user asks for an interactive or visual HTML report, inspect the real source material, create compact report JSON, validate it, render with the bundled Python scripts, and verify the output file. Keep source files read-only unless the user explicitly requests edits.

```sh
SKILL_DIR="${INTERACTIVE_HTML_SKILL_DIR:-$(pwd)/interactive-html}"
python3 "$SKILL_DIR/scripts/validate_report.py" /tmp/report.json
python3 "$SKILL_DIR/scripts/render_report.py" --validate /tmp/report.json -o /path/to/report.html
```

If Hermes Agent does not auto-load this file in your setup, add `AGENTS.md` to the project instructions or memory surface used by that harness.
