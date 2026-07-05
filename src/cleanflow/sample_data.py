from __future__ import annotations

import random
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd  # type: ignore[import-untyped]


def generate_sample_data(output_path: Path, size: int = 500, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    random.seed(seed)

    first_names = [
        "Anna",
        "Liam",
        "Sofia",
        "Noah",
        "Mia",
        "Lukas",
        "Emma",
        "Felix",
        "Laura",
        "Jonas",
        "Clara",
        "Max",
        "Lea",
        "Paul",
        "Nina",
    ]
    last_names = [
        "Muller",
        "Schmidt",
        "Fischer",
        "Weber",
        "Wagner",
        "Becker",
        "Hoffmann",
        "Schulz",
        "Koch",
        "Richter",
    ]

    country_variants = [
        "Germany",
        "germany",
        "GERMANY",
        "De",
        "DE",
        "Deutschland",
        "France",
        "france",
        "FR",
        "Fr.",
        "United States",
        "USA",
        "usa",
        "U.S.A.",
        "US",
    ]

    bool_variants = [
        "yes",
        "Yes",
        "YES",
        "y",
        "1",
        "true",
        "True",
        "no",
        "No",
        "NO",
        "n",
        "0",
        "false",
        "False",
        None,
    ]

    date_formats = ["%Y-%m-%d", "%d/%m/%Y", "%m-%d-%Y", "%d.%m.%Y", "%Y/%m/%d"]

    rows = []
    for i in range(1, size + 1):
        fn = random.choice(first_names)
        ln = random.choice(last_names)
        name = f"{fn} {ln}"

        if random.random() < 0.1:
            name = f"  {name.upper()}  "
        elif random.random() < 0.1:
            name = name.lower()

        email_local = f"{fn}.{ln}".lower()
        email = f"{email_local}{i}@{'example.com' if random.random() > 0.05 else 'example'}"
        if random.random() < 0.08:
            email = email.upper()

        phone: Any = f"+49 {rng.integers(100, 999)} {rng.integers(1000000, 9999999)}"
        if random.random() < 0.1:
            phone = f"0{rng.integers(100, 999)}-{rng.integers(1000000, 9999999)}"
        if random.random() < 0.03:
            phone = "N/A"

        country: Any = random.choice(country_variants)
        order_date_dt = datetime(2024, 1, 1) + timedelta(days=int(rng.integers(0, 500)))
        order_date: Any = order_date_dt.strftime(random.choice(date_formats))

        base_amount = max(rng.normal(85, 30), 5)
        if random.random() < 0.02:
            base_amount *= 50
        if random.random() < 0.15:
            amount: Any = f"{base_amount:,.2f}"
        elif random.random() < 0.05:
            amount = "N/A"
        else:
            amount = round(base_amount, 2)

        is_returning = random.choice(bool_variants)
        quantity = int(rng.integers(1, 10))
        if random.random() < 0.03:
            quantity = -1

        if random.random() < (0.15 if i < 100 else 0.05):
            phone = np.nan
        if random.random() < 0.06:
            country = np.nan
        if random.random() < 0.04:
            order_date = np.nan

        rows.append(
            {
                "order_id": f"ORD-{1000 + i}",
                "customer_name": name,
                "email": email,
                "phone": phone,
                "country": country,
                "order_date": order_date,
                "order_amount": amount,
                "quantity": quantity,
                "is_returning_customer": is_returning,
                "notes": random.choice(
                    [
                        "",
                        "  Leave at front door  ",
                        "N/A",
                        "Gift wrap requested",
                        "<b>Urgent</b>",
                        "customer called re: delivery",
                        None,
                    ]
                ),
            }
        )

    df = pd.DataFrame(rows)
    dupe_rows = df.sample(12, random_state=1)
    df = pd.concat([df, dupe_rows], ignore_index=True)

    near_dupes = df.sample(8, random_state=2).copy()
    near_dupes["email"] = near_dupes["email"].str.upper()
    near_dupes["customer_name"] = near_dupes["customer_name"].astype(str).str.strip() + "  "
    near_dupes["order_id"] = [f"ORD-{9000 + j}" for j in range(len(near_dupes))]
    df = pd.concat([df, near_dupes], ignore_index=True)

    df = df.sample(frac=1, random_state=3).reset_index(drop=True)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False)
    return df
