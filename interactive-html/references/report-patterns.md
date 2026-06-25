# Interactive HTML Report Patterns

Use this reference when a report needs a clear structure or interactive behavior. The default path is template-rendered JSON via `scripts/render_report.py`; use custom handmade HTML only when the template cannot represent the report clearly.

## Pick A Shape

| User request | Best report shape | Useful interactions |
| --- | --- | --- |
| "Explain this config" | Config walkthrough | Toggle defaults, show key mappings, reveal skipped settings |
| "Show what this change would do" | Proposed-change preview | Before/after code diff, risk toggles |
| "Audit this repo/file" | Findings dashboard | Severity filters, expandable evidence, remediation checklist |
| "Compare these options" | Decision matrix | Scenario tabs, weighted scoring, pros/cons expansion |
| "Explain this workflow" | Workflow map | Step selector, state transitions, failure-path toggle |
| "Make this shareable" | Executive + technical report | Summary cards, collapsible details, copyable commands |
| "Show how this theme/statusline looks" | Theme preview | Statusline mode selector, palette swatches, source snippets |

## Minimum Sections

1. **Scope**: source files, commands, repo state, date, and output boundary.
2. **Summary**: the few facts or conclusions that matter most.
3. **Evidence**: real snippets, paths, command output, screenshots, or observed values.
4. **Visualization**: mock screen, diagram, matrix, timeline, or annotated code pane.
5. **Recommendation**: what to keep, skip, change, defer, or verify next.
6. **Verification**: file exists, source unchanged if read-only, and render assumptions.

Default size: 3-5 summary cards, 3-7 findings, 2-5 evidence items, and 2-5 recommendations. Expand only when the user asks for depth.

## Interaction Rules

- Make controls explain behavior, not merely decorate the page.
- Keep each control's state obvious with labels and active styling.
- Avoid interactions that require a server, build step, remote network, or browser extensions.
- Use small JavaScript functions over framework code.
- Preserve accessibility basics: buttons for actions, labels for controls, adequate contrast, keyboard-safe defaults.
- Keep tab-like controls keyboard-safe with arrow-key navigation and updated `aria-selected`.
- Use the renderer's `html` component only for agent-authored trusted structural markup. Never place file contents, logs, scraped text, or user-provided content in raw HTML.

## Visual Components

- **Summary cards** for high-level counts or conclusions.
- **Source manifest** for paths, URLs, commands, commits, line counts, and source modification state.
- **Table** for source lists, option matrices, benchmark summaries, and structured comparisons.
- **Annotated code pane** for short snippets with callouts.
- **Terminal mock** for command output or CLI flows.
- **Statusline preview** for Lightline, lualine, tmux, prompt, or terminal bar themes with segment colors.
- **Before/after split** for proposed changes or migration results.
- **Before/after code diff** for proposed config or code edits that should not be applied yet.
- **Timeline** for workflow, incidents, or setup sequence.
- **Decision matrix** for option comparison.
- **Keep/skip/defer list** for config adaptation or refactor planning.

## Presets And Examples

- Read `references/report-presets.md` when choosing between repo audit, config preview, theme preview, comparison, and workflow explainer shapes.
- Use `examples/statusline.json` for theme/statusline previews.
- Use `examples/repo-audit.json` for source-grounded repo or tool reviews.
- Use `examples/config-preview.json` for proposed source/config changes.
- Use `examples/comparison.json` for decision matrices.
- Use `examples/workflow-explainer.json` for runbooks and process walkthroughs.

## HTML Constraints

- Inline CSS and JavaScript in one file.
- No external dependencies unless explicitly requested.
- ASCII by default unless source content requires otherwise.
- Escape embedded source text: use textContent in JavaScript or HTML-escaped snippets.
- Prefer CSS Grid/Flexbox with explicit min/max sizing.
- Avoid viewport-width font scaling; use responsive layout changes instead.
- Include print-friendly structure when the report might be shared as a PDF.
- Validate report JSON before rendering with `scripts/validate_report.py`.

## Final Response Template

Keep the final response short:

```text
Created the standalone report at [name.html](/absolute/path/name.html:1).

It includes <one-sentence summary of report contents>. Verified the file exists and <source unchanged / any caveat>.
```
