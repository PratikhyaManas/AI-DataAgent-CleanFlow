"""
generate_sample_data.py
------------------------
Creates a deliberately messy customer-orders dataset so the CleanFlow
pipeline has realistic issues to detect and fix:

- Missing values (MCAR + a systematic pattern)
- Exact duplicate rows
- Near-duplicate rows (same customer, slightly different email casing)
- Inconsistent categorical labels (country names, boolean-like strings)
- Inconsistent date formats
- Whitespace / capitalization issues in text fields
- Wrong data types stored as strings (e.g. "1,200.50", "N/A")
- Outliers in numeric fields (order_amount)
- Invalid emails / phone formats
"""

import numpy as np
import pandas as pd
from datetime import datetime, timedelta
import random

rng = np.random.default_rng(42)
random.seed(42)

N = 500

first_names = ["Anna", "Liam", "Sofia", "Noah", "Mia", "Lukas", "Emma", "Felix",
               "Laura", "Jonas", "Clara", "Max", "Lea", "Paul", "Nina"]
last_names = ["Müller", "Schmidt", "Fischer", "Weber", "Wagner", "Becker",
              "Hoffmann", "Schulz", "Koch", "Richter"]

country_variants = ["Germany", "germany", "GERMANY", "De", "DE", "Deutschland",
                     "France", "france", "FR", "Fr.", "United States", "USA",
                     "usa", "U.S.A.", "US"]

bool_variants = ["yes", "Yes", "YES", "y", "1", "true", "True",
                 "no", "No", "NO", "n", "0", "false", "False", None]

date_formats = ["%Y-%m-%d", "%d/%m/%Y", "%m-%d-%Y", "%d.%m.%Y", "%Y/%m/%d"]

rows = []
for i in range(1, N + 1):
    fn = random.choice(first_names)
    ln = random.choice(last_names)
    name = f"{fn} {ln}"

    # Introduce whitespace / casing issues
    if random.random() < 0.1:
        name = f"  {name.upper()}  "
    elif random.random() < 0.1:
        name = name.lower()

    email_local = f"{fn}.{ln}".lower().replace("ü", "u").replace("ö", "o")
    email = f"{email_local}{i}@{'example.com' if random.random() > 0.05 else 'example'}"
    if random.random() < 0.08:
        email = email.upper()  # casing inconsistency (near-dup key)

    phone = f"+49 {rng.integers(100,999)} {rng.integers(1000000,9999999)}"
    if random.random() < 0.1:
        phone = f"0{rng.integers(100,999)}-{rng.integers(1000000,9999999)}"  # different format
    if random.random() < 0.03:
        phone = "N/A"

    country = random.choice(country_variants)

    order_date_dt = datetime(2024, 1, 1) + timedelta(days=int(rng.integers(0, 500)))
    order_date = order_date_dt.strftime(random.choice(date_formats))

    # order amount, with some outliers and some as string with formatting junk
    base_amount = rng.normal(85, 30)
    base_amount = max(base_amount, 5)
    if random.random() < 0.02:
        base_amount *= 50  # extreme outlier (e.g. data entry error like extra zero)
    if random.random() < 0.15:
        amount = f"{base_amount:,.2f}"  # "1,234.56" string with comma
    elif random.random() < 0.05:
        amount = "N/A"
    else:
        amount = round(base_amount, 2)

    is_returning = random.choice(bool_variants)

    quantity = int(rng.integers(1, 10))
    if random.random() < 0.03:
        quantity = -1  # invalid negative quantity

    # Missing value injection (systematic: phone missing more often for older records)
    if random.random() < (0.15 if i < 100 else 0.05):
        phone = np.nan
    if random.random() < 0.06:
        country = np.nan
    if random.random() < 0.04:
        order_date = np.nan

    rows.append({
        "order_id": f"ORD-{1000+i}",
        "customer_name": name,
        "email": email,
        "phone": phone,
        "country": country,
        "order_date": order_date,
        "order_amount": amount,
        "quantity": quantity,
        "is_returning_customer": is_returning,
        "notes": random.choice([
            "", "  Leave at front door  ", "N/A", "Gift wrap requested",
            "<b>Urgent</b>", "customer called re: delivery 😊", None
        ])
    })

df = pd.DataFrame(rows)

# Inject exact duplicate rows
dupe_rows = df.sample(12, random_state=1)
df = pd.concat([df, dupe_rows], ignore_index=True)

# Inject near-duplicate rows (same person, different email casing / whitespace)
near_dupes = df.sample(8, random_state=2).copy()
near_dupes["email"] = near_dupes["email"].str.upper()
near_dupes["customer_name"] = near_dupes["customer_name"].astype(str).str.strip() + "  "
near_dupes["order_id"] = [f"ORD-{9000+j}" for j in range(len(near_dupes))]
df = pd.concat([df, near_dupes], ignore_index=True)

# Shuffle rows
df = df.sample(frac=1, random_state=3).reset_index(drop=True)

df.to_csv("/home/claude/cleanflow_sample/data/raw/customer_orders_raw.csv", index=False)
print(f"Generated {len(df)} rows -> data/raw/customer_orders_raw.csv")
print(df.dtypes)
