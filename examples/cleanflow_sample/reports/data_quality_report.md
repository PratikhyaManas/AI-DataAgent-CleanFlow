# Data Quality Report — customer_orders

_Generated: 2026-07-05T08:20:03_

## Dataset Summary

- Raw shape: 520 rows x 10 columns
- Cleaned shape: 500 rows x 13 columns
- Rows removed (exact + near duplicates): 20
  - Exact duplicates removed: 12
  - Near-duplicates removed: 8

## Data Quality Assessment

- **Completeness** (non-null cells / total cells, post-clean): 94.8%
- **Uniqueness**: 500 unique order_id values (0 duplicates remaining)
- **Validity flags remaining for manual review**: 59 rows (invalid email, negative quantity, or amount outlier)

## Issues Detected (raw data)

- `phone`: 42 missing (8.08%)
- `country`: 27 missing (5.19%)
- `order_date`: 22 missing (4.23%)
- `order_amount`: 18 missing (3.46%)
- `is_returning_customer`: 33 missing (6.35%)
- `notes`: 214 missing (41.15%)
- Exact duplicate rows: 12
- Near-duplicate rows (case/whitespace variants): 8
- Inconsistent country name variants (e.g. 'DE', 'Germany', 'GERMANY', 'Deutschland')
- Inconsistent boolean representations in `is_returning_customer` (12+ variants)
- Mixed date formats in `order_date` (5 formats)
- `order_amount` stored as string with thousands separators and 'N/A' sentinel
- 16 `order_amount` outliers (IQR method, bounds [-1.67, 168.04])
- 20 negative `quantity` values (invalid)
- 23 structurally invalid email addresses
- HTML markup and inconsistent whitespace in `notes` free-text field

## Recommended / Applied Cleaning Steps

1. **Remove exact duplicate rows**
   - Rationale: Rows identical on every field except order_id are almost certainly double-submitted records rather than genuine repeat orders on the same day with identical amount, phone, notes, etc. Kept the first occurrence.
   - Before: 520 rows
   - After: 508 rows
   - Rows affected: 12

2. **Remove near-duplicate rows (case/whitespace-insensitive email+name match)**
   - Rationale: Some rows represented the same customer with only email capitalization or trailing whitespace differing. These are flagged as near-duplicates rather than merged, since order-specific fields (amount, date) may differ and merging would require a business decision on which order to keep.
   - Before: 508 rows
   - After: 500 rows
   - Rows affected: 8

3. **Standardize customer_name (trim, collapse whitespace, title case)**
   - Rationale: Names had inconsistent leading/trailing spaces and mixed case (e.g. ALL CAPS, all lowercase).
   - Before: ['Nina Weber', 'Nina Wagner', 'Sofia Müller']
   - After: ['Nina Weber', 'Nina Wagner', 'Sofia Müller']
   - Rows affected: 500

4. **Standardize email (trim, lowercase)**
   - Rationale: Email is a natural key for customer identity; case should not create false distinctions.
   - Before: mixed case
   - After: lowercase
   - Rows affected: 500

5. **Flag structurally invalid emails (new column: email_valid)**
   - Rationale: Emails lacking a valid domain suffix (e.g. 'user@example' instead of 'user@example.com') are flagged rather than deleted or guessed, since the correct value cannot be inferred.
   - Before: n/a
   - After: 23 flagged invalid
   - Rows affected: 23

6. **Normalize country names to canonical form**
   - Rationale: Country field contained inconsistent variants of the same country (e.g. 'DE', 'Germany', 'GERMANY', 'Deutschland' all mean Germany). Mapped known variants to a canonical English name.
   - Before: 15 distinct raw values
   - After: 3 distinct canonical values
   - Rows affected: 473

7. **Leave missing 'country' values unchanged (no imputation)**
   - Rationale: Country is a categorical field with no reliable proxy in this dataset (no IP, address, or phone-country-code field available). Imputing a mode value would fabricate customer data. Recommend follow-up data collection.
   - Before: 27 missing
   - After: 27 missing (unchanged)
   - Rows affected: 0

8. **Standardize phone missing-value representation ('N/A' -> NaN); no imputation**
   - Rationale: Phone numbers cannot be validly imputed. Standardized the missing-value sentinel for consistency.
   - Before: 39 missing/N/A
   - After: 39 missing (NaN)
   - Rows affected: 39

9. **Parse order_date from 5 mixed formats into a single datetime dtype**
   - Rationale: Source data mixed ISO (YYYY-MM-DD), US (MM-DD-YYYY), European (DD/MM/YYYY, DD.MM.YYYY) and slash-ISO (YYYY/MM/DD) formats. Parsed each against all known formats; values that still fail to parse are set to NaT rather than guessed.
   - Before: 19 missing (string)
   - After: 19 missing (datetime, NaT)
   - Rows affected: 0

10. **Convert order_amount to numeric (strip thousands separators, 'N/A' -> NaN)**
   - Rationale: Amounts were stored as mixed strings (plain numbers and comma-formatted, e.g. '1,234.56') plus the sentinel 'N/A'.
   - Before: dtype=str, 18 missing/N-A
   - After: dtype=float64, 18 missing (NaN)
   - Rows affected: 500

11. **Flag order_amount outliers via IQR method (new column: order_amount_outlier)**
   - Rationale: IQR bounds computed as [-1.67, 168.04] (Q1=61.97, Q3=104.39, IQR=42.43). Values outside this range are flagged for manual review rather than removed automatically -- some may be large legitimate bulk orders, others likely data-entry errors (e.g. an extra digit).
   - Before: not flagged
   - After: 16 rows flagged
   - Rows affected: 16

12. **Flag invalid (negative) quantity values (new column: quantity_invalid)**
   - Rationale: Negative order quantities are not physically meaningful for this business process. Flagged rather than deleted/clamped, since the correct value (refund? typo? should be positive equivalent?) cannot be inferred without domain input.
   - Before: not flagged
   - After: 20 rows flagged
   - Rows affected: 20

13. **Normalize is_returning_customer to boolean dtype**
   - Rationale: Field contained 12+ equivalent string representations of true/false (e.g. 'Yes','y','1','TRUE').
   - Before: 14 distinct raw values
   - After: boolean (True/False/NaN)
   - Rows affected: 500

14. **Clean notes field (strip HTML tags, collapse whitespace, normalize empty/N-A to NaN)**
   - Rationale: Free-text field contained HTML markup, inconsistent whitespace, and multiple representations of 'no note'.
   - Before: ['customer called re: delivery 😊', nan, nan, 'Gift wrap requested', nan]
   - After: ['customer called re: delivery 😊', nan, nan, 'Gift wrap requested', nan]
   - Rows affected: 500

## Items Left For Manual Review (not auto-resolved)

- 27 rows with missing `country` — no reliable imputation source available.
- 39 rows with missing `phone`.
- 19 rows with unparseable/missing `order_date`.
- 16 rows flagged `order_amount_outlier` — verify against source system (possible extra-zero data entry errors vs. genuine bulk orders).
- 20 rows flagged `quantity_invalid` (negative values).
- 23 rows flagged `email_valid = False`.

## Confidence

- Duplicate removal, type conversion, and text/label standardization: **high confidence** (deterministic, reversible via transformation log).
- Outlier and invalid-value flags: **informational only** — no rows were removed or altered based on these flags; a domain expert should confirm disposition.
- Missing-value handling: **conservative by design** — no values were imputed or fabricated.