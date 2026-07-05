# Data Quality Report - customer_orders

_Generated: 2026-07-05T13:25:38_

## Dataset Summary

- Raw shape: 520 rows x 10 columns
- Cleaned shape: 500 rows x 13 columns
- Rows removed (exact + near duplicates): 20
- Exact duplicates removed: 12
- Near-duplicates removed: 8

## Data Quality Assessment

- Completeness (post-clean): 94.8%
- Uniqueness: 500 unique order_id values
- Validity flags remaining for manual review: 59

## Issues Detected (raw data)

- phone: 42 missing (8.08%)
- country: 27 missing (5.19%)
- order_date: 22 missing (4.23%)
- order_amount: 18 missing (3.46%)
- is_returning_customer: 33 missing (6.35%)
- notes: 214 missing (41.15%)
- Exact duplicate rows: 12
- Near-duplicate rows: 8
- order_amount outliers: 16
- Invalid quantity rows: 20
- Structurally invalid emails: 23

## Applied Cleaning Steps

1. Remove exact duplicate rows
   - Rationale: Rows identical on every field except order_id are likely double-submitted records. Kept the first occurrence.
   - Before: 520 rows
   - After: 508 rows
   - Rows affected: 12

2. Remove near-duplicate rows (case/whitespace-insensitive email+name match)
   - Rationale: Rows with only email casing/whitespace differences are treated as near-duplicates.
   - Before: 508 rows
   - After: 500 rows
   - Rows affected: 8

3. Standardize customer_name
   - Rationale: Trim/collapse whitespace and normalize casing for consistent identity matching.
   - Before: ['Nina Weber', 'Nina Wagner', 'Sofia Muller']
   - After: ['Nina Weber', 'Nina Wagner', 'Sofia Muller']
   - Rows affected: 500

4. Standardize email and flag invalid values
   - Rationale: Email is treated as a natural key; malformed values are flagged for review.
   - Before: mixed-case/mixed-validity
   - After: 23 invalid flagged
   - Rows affected: 500

5. Normalize country names
   - Rationale: Canonicalize known variants (DE/GERMANY/Deutschland, etc.).
   - Before: 15 distinct raw values
   - After: 3 distinct canonical values
   - Rows affected: 473

6. Leave missing country values unchanged
   - Rationale: No safe imputation source exists in this dataset.
   - Before: 27 missing
   - After: 27 missing
   - Rows affected: 0

7. Normalize phone missing marker
   - Rationale: Standardize 'N/A' to NaN for consistent null handling.
   - Before: 39 missing/N-A
   - After: 39 missing
   - Rows affected: 39

8. Parse order_date into datetime
   - Rationale: Support 5 known date formats; unparseable values become NaT.
   - Before: 19 missing (string)
   - After: 19 missing (datetime)
   - Rows affected: 0

9. Convert order_amount to numeric
   - Rationale: Normalize commas and N/A sentinel into float/NaN.
   - Before: dtype=object, 18 missing/N-A
   - After: dtype=float64, 18 missing
   - Rows affected: 500

10. Flag order_amount outliers via IQR
   - Rationale: Bounds [-1.67, 168.04] from Q1=61.97, Q3=104.39.
   - Before: not flagged
   - After: 16 flagged
   - Rows affected: 16

11. Flag invalid quantity values
   - Rationale: Negative quantity values are invalid and need manual review.
   - Before: not flagged
   - After: 20 flagged
   - Rows affected: 20

12. Normalize is_returning_customer to bool
   - Rationale: Map string variants into True/False/NaN.
   - Before: 14 distinct raw values
   - After: boolean
   - Rows affected: 500

13. Clean notes free text
   - Rationale: Remove HTML, normalize whitespace, and treat empty/N-A as null.
   - Before: ['customer called re: delivery', nan, nan, 'Gift wrap requested', nan]
   - After: ['customer called re: delivery', nan, nan, 'Gift wrap requested', nan]
   - Rows affected: 500
