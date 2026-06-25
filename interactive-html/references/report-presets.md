# Interactive HTML Report Presets

Use these presets to choose a report skeleton quickly. Prefer copying from `examples/*.json` when a concrete shape is needed.

## Repo Audit

Use for repository, tool, or plugin reviews.

- `summaryCards`: file count, finding count, verdict, verification state.
- `mainVisual`: `tabs` with `sourceManifest` and `table`.
- `findings`: severity-filtered risks.
- `evidence`: short source snippets or command output.
- Example: `examples/repo-audit.json`.

## Config Preview

Use for proposed edits where source/config files should remain unchanged.

- `mainVisual`: `beforeAfterCode`.
- `evidence`: `sourceManifest` proving which file was inspected.
- `recommendations`: apply/skip/defer guidance.
- Verification should state that only the report artifact changed.
- Example: `examples/config-preview.json`.

## Theme Preview

Use for color themes, statuslines, prompts, terminal bars, tmux bars, Lightline, or lualine.

- `mainVisual`: `statuslinePreview` when segment colors exist.
- Add `colorSwatches` in a secondary tab for palette inspection.
- Use source snippets only for the assignments that explain the visual.
- Example: `examples/statusline.json`.

## Comparison

Use for option reviews, tool comparisons, benchmark summaries, or decision matrices.

- `mainVisual`: `table`.
- `findings`: key tradeoffs or risks.
- `recommendations`: direct choice with rationale.
- Example: `examples/comparison.json`.

## Workflow Explainer

Use for runbooks, setup flows, incident timelines, or process walkthroughs.

- `mainVisual`: `timeline` in a `tabs` component.
- Add `details` for failure paths or edge cases.
- Include verification commands in `terminal` when useful.
- Example: `examples/workflow-explainer.json`.
