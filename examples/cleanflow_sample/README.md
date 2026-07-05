# CleanFlow Sample Project — Customer Orders

A worked example of the CleanFlow data-cleaning methodology applied to a
synthetic, deliberately messy customer-orders dataset (500–520 rows).

## What's in this project

```text
cleanflow_sample/
├── data/
│   ├── raw/customer_orders_raw.csv          # messy input (untouched source)
│   └── processed/customer_orders_clean.csv  # cleaned output
├── reports/
│   ├── data_quality_report.md               # full profiling + QA report
│   └── transformation_log.json              # machine-readable audit log
├── src/
│   ├── generate_sample_data.py              # builds the messy sample dataset
│   └── cleanflow_pipeline.py                # the cleaning pipeline itself
└── README.md
```

## Issues intentionally seeded into the raw data

| Issue | Field(s) |
| --- | --- |
| Missing values (varying rates, one systematic pattern) | `phone`, `country`, `order_date`, `order_amount`, `is_returning_customer`, `notes` |
| Exact duplicate rows | whole row |
| Near-duplicate rows (case/whitespace variants of same person) | `email`, `customer_name` |
| Inconsistent categorical labels | `country` (DE/Germany/GERMANY/Deutschland...) |
| Inconsistent boolean representations | `is_returning_customer` (yes/Yes/y/1/true...) |
| Mixed date formats | `order_date` (5 different formats) |
| Numbers stored as strings, thousands separators, "N/A" sentinel | `order_amount` |
| Outliers (data-entry-style errors, e.g. extra digit) | `order_amount` |
| Invalid values | `quantity` (negative), `email` (malformed) |
| Free-text noise: HTML tags, extra whitespace, placeholder text | `notes` |

## How the pipeline handles each issue

The pipeline in `src/cleanflow_pipeline.py` follows the CleanFlow principles:

- **Never silently modify data** — every transformation is recorded in
  `transformation_log.json` with a rationale, before/after stats, and the
  number of rows affected.
- **Never fabricate missing values** — `country`, `phone`, and unparseable
  `order_date` values are left as null rather than imputed, since there's no
  reliable signal in this dataset to infer them from.
- **Flag, don't silently fix, ambiguous cases** — invalid emails, negative
  quantities, and statistical outliers in `order_amount` are kept in the
  dataset with boolean flag columns (`email_valid`, `quantity_invalid`,
  `order_amount_outlier`) added, so a human can decide disposition rather
  than having Claude/CleanFlow guess.
- **Deterministic, reversible transforms only** — deduplication, type
  conversion, and label normalization are all rule-based and documented, so
  they can be audited or rolled back using the log.

## Running it yourself

```bash
pip install pandas numpy
python3 src/generate_sample_data.py     # regenerate the raw messy dataset
python3 src/cleanflow_pipeline.py       # run the cleaning pipeline
```

Outputs land in `data/processed/` and `reports/`.

## Results from this run

- Raw: 520 rows × 10 columns → Cleaned: 500 rows × 13 columns (3 new flag columns added)
- 12 exact duplicates + 8 near-duplicates removed
- 16 statistical outliers flagged (not removed)
- 23 structurally invalid emails flagged
- 20 negative-quantity rows flagged
- See `reports/data_quality_report.md` for the full breakdown and reasoning
  behind every decision.

## Extending this to your own data

Swap `data/raw/customer_orders_raw.csv` for your own file and adjust the
column-specific logic in `cleanflow_pipeline.py` (country map, date formats,
boolean variants, outlier method, etc.) to match your schema. The logging
and reporting scaffolding is schema-agnostic and can be reused as-is.
