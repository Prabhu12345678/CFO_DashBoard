#!/usr/bin/env python3
"""
Dimension Updates Job
Updates conformed dimensions in PostgreSQL matching docker/init-schema/01_dimensions.sql.
"""

import logging
import random
from datetime import date, timedelta
from faker import Faker

try:
    from jobs.db_utils import get_db_connection
except ImportError:
    from scheduler.jobs.db_utils import get_db_connection

logger = logging.getLogger(__name__)
fake = Faker()


def run_dim_updates(initial_customers: int = 0):
    """Update all conformed dimensions."""
    logger.info("Starting dimension updates...")

    conn = get_db_connection()
    conn.autocommit = False
    cur = conn.cursor()

    try:
        update_country_dim(cur)
        update_business_line_dim(cur)
        update_channel_dim(cur)
        update_currency_dim(cur)
        update_reinsurance_dim(cur)
        update_product_dim(cur)
        update_date_dim(cur)
        update_customer_dim(cur, count=initial_customers if initial_customers > 0 else random.randint(5, 10))
        update_policy_dim(cur, min_per_customer=3 if initial_customers > 0 else 1)

        conn.commit()
        logger.info("Dimension updates completed successfully")

    except Exception as e:
        conn.rollback()
        logger.error(f"Dimension updates failed: {e}")
        raise
    finally:
        cur.close()
        conn.close()


def update_country_dim(cur):
    """Ensure core USA & European countries exist in dim_country."""
    countries = [
        ("US", "United States of America", "North America", "Northern America", "USD", "$"),
        ("GB", "United Kingdom", "Europe", "Western Europe", "GBP", "£"),
        ("DE", "Germany", "Europe", "Western Europe", "EUR", "€"),
        ("FR", "France", "Europe", "Western Europe", "EUR", "€"),
        ("IT", "Italy", "Europe", "Southern Europe", "EUR", "€"),
        ("ES", "Spain", "Europe", "Southern Europe", "EUR", "€"),
        ("NL", "Netherlands", "Europe", "Western Europe", "EUR", "€"),
        ("CH", "Switzerland", "Europe", "Western Europe", "CHF", "CHF"),
    ]

    for code, name, region, sub_region, curr, symbol in countries:
        cur.execute(
            """
            INSERT INTO dim_country (country_code, country_name, region, sub_region, currency_code, currency_symbol, is_active)
            VALUES (%s, %s, %s, %s, %s, %s, TRUE)
            ON CONFLICT (country_code) DO UPDATE SET
                country_name = EXCLUDED.country_name,
                region = EXCLUDED.region,
                sub_region = EXCLUDED.sub_region,
                currency_code = EXCLUDED.currency_code,
                currency_symbol = EXCLUDED.currency_symbol,
                is_active = TRUE
            """,
            (code, name, region, sub_region, curr, symbol),
        )


def update_business_line_dim(cur):
    """Ensure business lines exist in dim_business_line."""
    business_lines = [
        ("HLTH", "Health", "Personal", "Health insurance including medical, dental, vision"),
        ("MOTF", "Motor & Fleet", "Commercial", "Motor insurance for personal and commercial fleets"),
        ("TRVL", "Travel", "Personal", "Travel insurance including trip cancellation, medical abroad"),
    ]

    for code, name, category, desc in business_lines:
        cur.execute(
            """
            INSERT INTO dim_business_line (bl_code, bl_name, bl_category, description, is_active)
            VALUES (%s, %s, %s, %s, TRUE)
            ON CONFLICT (bl_code) DO UPDATE SET
                bl_name = EXCLUDED.bl_name,
                bl_category = EXCLUDED.bl_category,
                description = EXCLUDED.description,
                is_active = TRUE
            """,
            (code, name, category, desc),
        )


def update_channel_dim(cur):
    """Ensure distribution channels exist in dim_distribution_channel."""
    channels = [
        ("DIR", "Direct", "Owned", 0.0000),
        ("BRK", "Broker", "Third Party", 0.1500),
        ("AGT", "Agent", "Third Party", 0.1200),
        ("BNC", "Bancassurance", "Partner", 0.1000),
        ("DGT", "Digital", "Owned", 0.0500),
        ("AFN", "Affinity", "Partner", 0.0800),
    ]

    for code, name, ch_type, comm in channels:
        cur.execute(
            """
            INSERT INTO dim_distribution_channel (channel_code, channel_name, channel_type, commission_rate, is_active)
            VALUES (%s, %s, %s, %s, TRUE)
            ON CONFLICT (channel_code) DO UPDATE SET
                channel_name = EXCLUDED.channel_name,
                channel_type = EXCLUDED.channel_type,
                commission_rate = EXCLUDED.commission_rate,
                is_active = TRUE
            """,
            (code, name, ch_type, comm),
        )


def update_currency_dim(cur):
    """Ensure currencies exist in dim_currency."""
    currencies = [
        ("USD", "US Dollar", "$", True),
        ("EUR", "Euro", "€", False),
        ("GBP", "British Pound", "£", False),
        ("CHF", "Swiss Franc", "CHF", False),
        ("CAD", "Canadian Dollar", "C$", False),
        ("AUD", "Australian Dollar", "A$", False),
    ]

    for code, name, symbol, is_base in currencies:
        cur.execute(
            """
            INSERT INTO dim_currency (currency_code, currency_name, symbol, is_base, is_active)
            VALUES (%s, %s, %s, %s, TRUE)
            ON CONFLICT (currency_code) DO UPDATE SET
                currency_name = EXCLUDED.currency_name,
                symbol = EXCLUDED.symbol,
                is_base = EXCLUDED.is_base,
                is_active = TRUE
            """,
            (code, name, symbol, is_base),
        )


def update_reinsurance_dim(cur):
    """Ensure reinsurers exist in dim_reinsurance."""
    reinsurers = [
        ("MUNRE", "Munich Re", "Proportional", "Quota Share 20%", 0, 0, 0.0500),
        ("SWISSRE", "Swiss Re", "Proportional", "Quota Share 25%", 0, 0, 0.0450),
        ("HANNOVER", "Hannover Re", "Non-Proportional", "Excess of Loss 10M xs 5M", 5000000, 10000000, 0.0200),
        ("SCOR", "SCOR", "Non-Proportional", "Excess of Loss 25M xs 10M", 10000000, 25000000, 0.0150),
        ("LLOYDS", "Lloyd's Syndicate", "Proportional", "Surplus Share", 0, 0, 0.0300),
        ("BRKH", "Berkshire Hathaway", "Non-Proportional", "Cat XL 100M xs 50M", 50000000, 100000000, 0.0100),
    ]

    for code, name, treaty_type, treaty_name, att, lim, comm in reinsurers:
        cur.execute(
            """
            INSERT INTO dim_reinsurance (
                reinsurance_code, reinsurer_name, treaty_type, treaty_name,
                attachment_point, limit_amount, commission_rate, is_active
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, TRUE)
            ON CONFLICT (reinsurance_code) DO UPDATE SET
                reinsurer_name = EXCLUDED.reinsurer_name,
                treaty_type = EXCLUDED.treaty_type,
                treaty_name = EXCLUDED.treaty_name,
                is_active = TRUE
            """,
            (code, name, treaty_type, treaty_name, att, lim, comm),
        )


def update_product_dim(cur):
    """Ensure products exist in dim_product."""
    cur.execute("SELECT bl_name, bl_id FROM dim_business_line")
    bl_map = dict(cur.fetchall())

    products = [
        ("HLTH-IND-BAS", "Individual Basic", "Health", "Indemnity", 0, 500000),
        ("HLTH-IND-PREM", "Individual Premium", "Health", "Indemnity", 0, 2000000),
        ("HLTH-GRP-STD", "Group Standard", "Health", "Indemnity", 0, 10000000),
        ("HLTH-DEN-COMP", "Dental Comprehensive", "Health", "Indemnity", 0, 100000),
        ("MOT-PVT-STD", "Private Standard", "Motor & Fleet", "Indemnity", 0, 100000),
        ("MOT-COM-STD", "Commercial Standard", "Motor & Fleet", "Indemnity", 0, 500000),
        ("MOT-FLT-STD", "Fleet Standard", "Motor & Fleet", "Indemnity", 0, 5000000),
        ("MOT-FLT-TEL", "Fleet Telematics", "Motor & Fleet", "Indemnity", 0, 10000000),
        ("TRV-LEIS-SGL", "Single Trip Leisure", "Travel", "Reimbursement", 0, 100000),
        ("TRV-BIZ-STD", "Business Standard", "Travel", "Reimbursement", 0, 500000),
        ("TRV-ANN-FAM", "Annual Family", "Travel", "Reimbursement", 0, 250000),
    ]

    for code, name, bl_name, cov_type, min_si, max_si in products:
        bl_id = bl_map.get(bl_name)
        if not bl_id:
            continue
        cur.execute(
            """
            INSERT INTO dim_product (product_code, product_name, business_line_id, coverage_type, min_sum_insured, max_sum_insured, is_active)
            VALUES (%s, %s, %s, %s, %s, %s, TRUE)
            ON CONFLICT (product_code) DO UPDATE SET
                product_name = EXCLUDED.product_name,
                business_line_id = EXCLUDED.business_line_id,
                coverage_type = EXCLUDED.coverage_type,
                is_active = TRUE
            """,
            (code, name, bl_id, cov_type, min_si, max_si),
        )


def update_date_dim(cur):
    """Extend dim_date to cover at least 1 year ahead of today."""
    cur.execute("SELECT MAX(full_date) FROM dim_date")
    max_date = cur.fetchone()[0]
    target_end = date(max(date.today().year + 1, 2027), 12, 31)

    if not max_date:
        current = date(2022, 1, 1)
    elif max_date >= target_end:
        return
    else:
        current = max_date + timedelta(days=1)

    added = 0
    while current <= target_end:
        date_id = int(current.strftime("%Y%m%d"))
        isodow = current.isoweekday()
        dow = 1 if isodow == 7 else isodow + 1
        dom = current.day
        doy = current.timetuple().tm_yday
        woy = current.isocalendar()[1]
        wom = (dom - 1) // 7 + 1
        month_num = current.month
        year_num = current.year
        quarter_num = (month_num - 1) // 3 + 1
        half_num = 1 if month_num <= 6 else 2
        fiscal_year = year_num if month_num >= 10 else year_num - 1
        fiscal_month = month_num - 9 if month_num >= 10 else month_num + 3
        fiscal_quarter = (fiscal_month - 1) // 3 + 1
        fiscal_half = 1 if fiscal_month <= 6 else 2
        is_weekend = dow in (1, 7)
        season = (
            "Spring" if month_num in (3, 4, 5)
            else "Summer" if month_num in (6, 7, 8)
            else "Autumn" if month_num in (9, 10, 11)
            else "Winter"
        )

        cur.execute(
            """
            INSERT INTO dim_date (
                date_id, full_date, day_of_week, day_name, day_of_month, day_of_year,
                week_of_year, week_of_month, month_number, month_name, month_short_name,
                quarter_number, quarter_name, half_year_number, year_number, year_quarter, year_half, year_month,
                fiscal_year, fiscal_quarter, fiscal_half_year, fiscal_month, fiscal_year_quarter, fiscal_year_half,
                is_weekend, is_business_day, is_holiday, holiday_name, season
            ) VALUES (
                %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s,
                %s, %s, FALSE, NULL, %s
            )
            ON CONFLICT (date_id) DO NOTHING
            """,
            (
                date_id,
                current,
                dow,
                current.strftime("%A"),
                dom,
                doy,
                woy,
                wom,
                month_num,
                current.strftime("%B"),
                current.strftime("%b"),
                quarter_num,
                f"Q{quarter_num}",
                half_num,
                year_num,
                f"{year_num}-Q{quarter_num}",
                f"{year_num}-H{half_num}",
                f"{year_num}-{month_num:02d}",
                fiscal_year,
                fiscal_quarter,
                fiscal_half,
                fiscal_month,
                f"FY{fiscal_year}-Q{fiscal_quarter}",
                f"FY{fiscal_year}-H{fiscal_half}",
                is_weekend,
                not is_weekend,
                season,
            ),
        )
        current += timedelta(days=1)
        added += 1

    if added:
        logger.info(f"Added {added} new dates to dim_date")


def update_customer_dim(cur, count: int = 8):
    """Add new customers to dim_customer."""
    cur.execute("SELECT country_id, country_code FROM dim_country WHERE is_active = TRUE")
    countries = cur.fetchall()
    if not countries:
        return

    cur.execute("SELECT COALESCE(MAX(customer_id), 0) FROM dim_customer")
    max_id = cur.fetchone()[0]

    segments = ["Individual", "SME", "Corporate", "Enterprise", "Public Sector"]
    industries = ["Healthcare", "Logistics", "Manufacturing", "Financial Services", "Technology", "Retail", "Hospitality"]
    risk_profiles = ["Low", "Medium", "High", "Very High"]

    for i in range(count):
        country_id, country_code = random.choice(countries)
        seq = max_id + i + 1
        customer_code = f"CUS-{country_code}-{seq:04d}"
        seg = random.choice(segments)
        name = fake.name() if seg == "Individual" else fake.company()
        annual_prem = round(random.uniform(5_000, 500_000), 2)

        cur.execute(
            """
            INSERT INTO dim_customer (
                customer_code, customer_name, customer_type, industry,
                annual_premium, risk_profile, inception_date, country_id, is_active
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, TRUE)
            ON CONFLICT (customer_code) DO UPDATE SET
                customer_name = EXCLUDED.customer_name,
                customer_type = EXCLUDED.customer_type,
                risk_profile = EXCLUDED.risk_profile,
                is_active = TRUE
            """,
            (
                customer_code,
                name,
                seg,
                random.choice(industries),
                annual_prem,
                random.choice(risk_profiles),
                fake.date_between(start_date="-4y", end_date="today"),
                country_id,
            ),
        )

    logger.info(f"Added/updated {count} customers")


def update_policy_dim(cur, min_per_customer: int = 1):
    """Ensure active customers have policies in dim_policy."""
    cur.execute("""
        SELECT c.customer_id, c.customer_code, co.currency_code
        FROM dim_customer c
        JOIN dim_country co ON c.country_id = co.country_id
        WHERE c.is_active = TRUE
    """)
    customers = cur.fetchall()
    if not customers:
        return

    cur.execute("SELECT bl_id, bl_name FROM dim_business_line WHERE is_active = TRUE")
    business_lines = cur.fetchall()
    cur.execute("SELECT channel_code FROM dim_distribution_channel WHERE is_active = TRUE")
    channels = [r[0] for r in cur.fetchall()] or ["DIR", "BRK", "AGT"]

    cur.execute("SELECT customer_id, COUNT(*) FROM dim_policy GROUP BY customer_id")
    policy_counts = dict(cur.fetchall())

    cur.execute("SELECT COALESCE(MAX(policy_id), 0) FROM dim_policy")
    seq = cur.fetchone()[0]

    statuses = ["Active", "Active", "Active", "Active", "Pending", "Lapsed"]
    created = 0

    # Ensure every customer without policies gets policies, plus a few new ones on daily runs
    targets = [c for c in customers if policy_counts.get(c[0], 0) < min_per_customer]
    if not targets:
        targets = random.sample(customers, min(len(customers), 10))

    for customer_id, customer_code, currency_code in targets:
        n_to_create = max(1, min_per_customer - policy_counts.get(customer_id, 0))
        for _ in range(n_to_create):
            seq += 1
            bl_id, bl_name = random.choice(business_lines)
            policy_type = "Motor" if bl_name == "Motor & Fleet" and random.random() < 0.5 else ("Fleet" if bl_name == "Motor & Fleet" else bl_name)
            policy_number = f"POL-{customer_code}-{seq:04d}"
            inception = fake.date_between(start_date="-3y", end_date="-30d")
            expiry = inception + timedelta(days=365 * 3)
            premium = round(random.uniform(1_500, 180_000), 2)

            cur.execute(
                """
                INSERT INTO dim_policy (
                    policy_number, policy_type, customer_id, business_line_id,
                    inception_date, expiry_date, renewal_date, premium_amount,
                    sum_insured, currency_code, status, distribution_channel, is_active
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE)
                ON CONFLICT (policy_number) DO UPDATE SET
                    status = EXCLUDED.status,
                    expiry_date = EXCLUDED.expiry_date,
                    premium_amount = EXCLUDED.premium_amount
                """,
                (
                    policy_number,
                    policy_type,
                    customer_id,
                    bl_id,
                    inception,
                    expiry,
                    expiry,
                    premium,
                    round(premium * random.uniform(25, 120), 2),
                    currency_code,
                    random.choice(statuses),
                    random.choice(channels),
                ),
            )
            created += 1

    logger.info(f"Added/updated {created} policies")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_dim_updates()
