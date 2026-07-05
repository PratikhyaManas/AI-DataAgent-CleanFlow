# CleanFlow

CleanFlow is a data cleaning and preprocessing agent-style pipeline for tabular customer order data.

## Standardized Repository Layout

```text
AI-DataAgent-CleanFlow/
├── src/cleanflow/                # core package (pipeline, CLI, sample data)
├── tests/                        # unit + smoke tests
├── data/
│   ├── raw/                      # input datasets
│   └── processed/                # cleaned outputs
├── reports/                      # generated quality report + transformation log
├── examples/cleanflow_sample/    # archived original sample implementation
├── cleanflow_pipeline.py         # compatibility entrypoint
├── streamlit_app.py              # upload/clean/download web app
├── pyproject.toml
└── requirements.txt
```

## Run

```powershell
pip install -r requirements.txt
python -m cleanflow.cli generate-sample
python -m cleanflow.cli run
```

## Tests

```powershell
pytest
```

## Streamlit App

```powershell
pip install -r requirements.txt
streamlit run streamlit_app.py
```

The app accepts CSV and Excel (`.xlsx`) files with the CleanFlow customer-orders schema,
runs the cleaning pipeline, and provides downloads for:

- Cleaned file (CSV or XLSX)
- Transformation log (`transformation_log.json`)
- Data quality report (`data_quality_report.md`)

The app also auto-maps close header variants (for example `Customer Name` -> `customer_name`,
`Order Amount` -> `order_amount`) using normalization, alias matching, and fuzzy matching.
If required fields are still missing, the app shows an interactive manual mapping override with
dropdowns so users can map ambiguous columns before running cleaning.

Additional app features:

- Batch file cleaning (multi-file upload + ZIP output)
- Column-level rule toggles (enable/disable individual cleaning rules)
- Per-rule rows-affected counters with optional baseline comparison (default rules vs toggled rules)
- Rule preview mode (review stats and transformed preview without exporting files)
- Validation-only mode (quality checks without modifying data)
- Change-diff report export (before vs after cell-level changes)
- Excel multi-sheet support (process first sheet or all sheets)
- Large-file optimization mode (faster defaults for expensive rules)
- PII detection and optional masking in exported cleaned files
- In-app data dictionary for expected schema and examples
- Optional model-driven AI planner (mapping + rule + PII recommendations)
- Planner trace export (prompt/response audit JSON)
- Batch AI decision summary export (`ai_decision_summary.csv`) for governance reporting

### Model-Driven Workflow (Optional)

The Streamlit app includes an optional AI planner that can analyze uploaded schema/sample rows and recommend:

- Source-to-target column mappings
- Rule toggle overrides
- Likely PII columns

Provider presets in UI:

- OpenAI
- Azure OpenAI / Foundry-compatible endpoint
- GitHub Models (OpenAI-compatible endpoint)

Auto-apply gating:

- Auto-apply only triggers when planner confidence is greater than or equal to a configurable threshold.
- If confidence is below threshold (or missing), recommendations are shown but not auto-applied.

How to enable:

```powershell
set OPENAI_API_KEY=your_key_here
set OPENAI_MODEL=gpt-4o-mini
streamlit run streamlit_app.py
```

Optional endpoint (for compatible providers):

```powershell
set OPENAI_BASE_URL=https://your-endpoint
```

Provider-specific optional environment variables:

```powershell
# Azure OpenAI / Foundry-compatible
set AZURE_OPENAI_API_KEY=your_key_here
set AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com
set AZURE_OPENAI_MODEL=gpt-4o-mini
set AZURE_OPENAI_API_VERSION=2024-08-01-preview

# GitHub Models
set GITHUB_TOKEN=your_github_token
set GITHUB_MODEL=gpt-4o-mini
set GITHUB_MODELS_BASE_URL=https://models.inference.ai.azure.com
```

In the app sidebar, enable `AI Planner` and optionally `Auto-apply AI recommendations`.
If no API key is configured, the app falls back to deterministic behavior.

## Notes

- The pipeline is now modular and callable (`run_pipeline`) instead of script-only.
- `cleanflow_pipeline.py` is optional and kept only as a compatibility wrapper.
  - You can remove it if your team will use only `python -m cleanflow.cli run` and/or `streamlit_app.py`.
- Responsibilities are split by module:
  - `src/cleanflow/transforms.py`: normalization and parsing transforms.
  - `src/cleanflow/validators.py`: profiling and data quality checks.
  - `src/cleanflow/reporting.py`: transformation log and report generation.
- Paths are centralized via `PipelinePaths` and default to repo-local `data/` and `reports/`.
- Outputs remain auditable through `transformation_log.json` and `data_quality_report.md`.
