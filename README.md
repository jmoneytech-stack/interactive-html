# interactive-html

A portable agent skill/instruction package for creating source-grounded standalone interactive HTML reports from local files, configs, logs, command output, source code, or repo state.

The package ships with a small Python standard-library renderer, reusable HTML/CSS/JS template, report JSON validator, examples, smoke tests, and harness entrypoints for Codex/OpenAI-style skills, Claude Code, Gemini-style agents, Hermes Agent, and generic `AGENTS.md` consumers. Generated reports are self-contained `.html` files with no CDN, server, or package-install requirement.

## Install

Clone this repository:

```sh
git clone https://github.com/jmoneytech-stack/interactive-html.git
cd interactive-html
```

### Codex/OpenAI Skill

Copy or symlink the skill directory into your Codex skills folder:

```sh
mkdir -p "${CODEX_HOME:-$HOME/.codex}/skills"
ln -s "$PWD/interactive-html" "${CODEX_HOME:-$HOME/.codex}/skills/interactive-html"
```

If you prefer a copy instead of a symlink:

```sh
mkdir -p "${CODEX_HOME:-$HOME/.codex}/skills"
cp -R "$PWD/interactive-html" "${CODEX_HOME:-$HOME/.codex}/skills/interactive-html"
```

Restart Codex after installing so the skill list refreshes.

### Generic Agent Harness

Point your agent at this repository root and use the root instruction file that your harness recognizes:

- `AGENTS.md` for generic agent harnesses, Codex repo instructions, OpenCode-style agents, and other tools that read agent instruction files.
- `CLAUDE.md` for Claude Code-style harnesses.
- `GEMINI.md` for Gemini-style harnesses.
- `HERMES.md` for Hermes Agent-style harnesses.

If your harness does not auto-load one of those files, paste or attach `AGENTS.md` as project instructions.

When running scripts directly from the repository root, use:

```sh
export INTERACTIVE_HTML_SKILL_DIR="$PWD/interactive-html"
python3 "$INTERACTIVE_HTML_SKILL_DIR/scripts/smoke_test.py" --output-dir /tmp/interactive-html-smoke
```

## Use

Ask your agent for a standalone interactive HTML report, for example:

```text
$interactive-html review this repo and create a source-grounded HTML report
$interactive-html show how this config change would look, but do not modify the config
$interactive-html compare these two tools in an interactive report
Use interactive-html to create a validated standalone report from these logs
```

The workflow defaults to:

1. Inspecting real source material.
2. Building compact report JSON.
3. Validating that JSON.
4. Rendering a self-contained HTML file.
5. Verifying the artifact exists and parses.

## Validate

Run the smoke test from the repository root:

```sh
python3 interactive-html/scripts/smoke_test.py --output-dir /tmp/interactive-html-smoke
```

Validate a specific report JSON file:

```sh
python3 interactive-html/scripts/validate_report.py interactive-html/assets/sample-report.json
```

Render a report:

```sh
python3 interactive-html/scripts/render_report.py --validate interactive-html/assets/sample-report.json -o /tmp/interactive-html-sample.html
```

## Components

The renderer supports reusable components including:

- tabs
- toggles
- details
- code panes
- terminal mocks
- tables
- source manifests
- color swatches
- statusline previews
- before/after code diffs
- timelines
- findings filters

See `interactive-html/examples/` and `interactive-html/references/report-presets.md` for report shapes.

## Requirements

- Python 3.10 or newer recommended.
- No third-party Python packages required for the renderer or smoke tests.

## License

MIT. See `LICENSE`.
