-- =============================================================================
-- CFO DASHBOARD - POPULATE DATE DIMENSION
-- Generates comprehensive date dimension for 2020-2026
-- Fiscal year: October to September (Insurance industry standard)
-- =============================================================================

-- Function to populate dim_date
CREATE OR REPLACE FUNCTION populate_dim_date(start_date DATE, end_date DATE)
RETURNS VOID AS $$
DECLARE
    v_current_date DATE := start_date;
    date_int INT;
    dow INT;
    dom INT;
    doy INT;
    woy INT;
    wom INT;
    month_num INT;
    month_name TEXT;
    month_short TEXT;
    quarter_num INT;
    quarter_name TEXT;
    half_num INT;
    year_num INT;
    year_quarter TEXT;
    year_half TEXT;
    year_month TEXT;
    fiscal_year INT;
    fiscal_quarter INT;
    fiscal_half INT;
    fiscal_month INT;
    fiscal_year_quarter TEXT;
    fiscal_year_half TEXT;
    is_weekend BOOLEAN;
    is_business_day BOOLEAN;
    is_holiday BOOLEAN := FALSE;
    holiday_name TEXT := NULL;
    season TEXT;
BEGIN
    -- Clear existing data
    TRUNCATE TABLE dim_date CASCADE;

    WHILE v_current_date <= end_date LOOP
        is_holiday := FALSE;
        holiday_name := NULL;

        date_int := TO_CHAR(v_current_date, 'YYYYMMDD')::INT;
        dow := EXTRACT(ISODOW FROM v_current_date)::INT; -- 1=Monday, 7=Sunday
        -- Convert to 1=Sunday, 7=Saturday for US standard
        dow := CASE WHEN dow = 7 THEN 1 ELSE dow + 1 END;
        dom := EXTRACT(DAY FROM v_current_date)::INT;
        doy := EXTRACT(DOY FROM v_current_date)::INT;
        woy := EXTRACT(WEEK FROM v_current_date)::INT;
        month_num := EXTRACT(MONTH FROM v_current_date)::INT;
        year_num := EXTRACT(YEAR FROM v_current_date)::INT;

        -- Week of month (1-5)
        wom := CEIL(EXTRACT(DAY FROM v_current_date)::NUMERIC / 7);

        -- Month name
        month_name := TRIM(TO_CHAR(v_current_date, 'Month'));
        month_short := TRIM(TO_CHAR(v_current_date, 'Mon'));

        -- Quarter & Half-Year
        quarter_num := CEIL(month_num / 3.0)::INT;
        quarter_name := 'Q' || quarter_num;
        half_num := CASE WHEN month_num <= 6 THEN 1 ELSE 2 END;

        -- Year combinations
        year_quarter := year_num || '-Q' || quarter_num;
        year_half := year_num || '-H' || half_num;
        year_month := year_num || '-' || LPAD(month_num::TEXT, 2, '0');

        -- Fiscal year (Oct-Sep)
        fiscal_year := CASE WHEN month_num >= 10 THEN year_num ELSE year_num - 1 END;

        -- Fiscal month (1-12, where Oct=1, Nov=2, ..., Sep=12)
        fiscal_month := CASE
            WHEN month_num >= 10 THEN month_num - 9
            ELSE month_num + 3
        END;

        -- Fiscal quarter & half-year
        fiscal_quarter := CEIL(fiscal_month / 3.0)::INT;
        fiscal_half := CASE WHEN fiscal_month <= 6 THEN 1 ELSE 2 END;
        fiscal_year_quarter := 'FY' || fiscal_year || '-Q' || fiscal_quarter;
        fiscal_year_half := 'FY' || fiscal_year || '-H' || fiscal_half;

        -- Weekend/Business day
        is_weekend := dow IN (1, 7); -- Sunday=1, Saturday=7
        is_business_day := NOT is_weekend AND NOT is_holiday;

        -- Season (Northern Hemisphere)
        season := CASE
            WHEN month_num IN (3, 4, 5) THEN 'Spring'
            WHEN month_num IN (6, 7, 8) THEN 'Summer'
            WHEN month_num IN (9, 10, 11) THEN 'Autumn'
            ELSE 'Winter'
        END;

        -- US Federal Holidays (simplified)
        -- New Year's Day
        IF month_num = 1 AND dom = 1 THEN
            is_holiday := TRUE;
            holiday_name := 'New Year''s Day';
            is_business_day := FALSE;
        -- Martin Luther King Jr. Day (3rd Monday in January)
        ELSIF month_num = 1 AND dow = 2 AND wom = 3 THEN
            is_holiday := TRUE;
            holiday_name := 'Martin Luther King Jr. Day';
            is_business_day := FALSE;
        -- Presidents Day (3rd Monday in February)
        ELSIF month_num = 2 AND dow = 2 AND wom = 3 THEN
            is_holiday := TRUE;
            holiday_name := 'Presidents Day';
            is_business_day := FALSE;
        -- Memorial Day (Last Monday in May)
        ELSIF month_num = 5 AND dow = 2 AND (dom > 24) THEN
            is_holiday := TRUE;
            holiday_name := 'Memorial Day';
            is_business_day := FALSE;
        -- Independence Day
        ELSIF month_num = 7 AND dom = 4 THEN
            is_holiday := TRUE;
            holiday_name := 'Independence Day';
            is_business_day := FALSE;
        -- Labor Day (1st Monday in September)
        ELSIF month_num = 9 AND dow = 2 AND wom = 1 THEN
            is_holiday := TRUE;
            holiday_name := 'Labor Day';
            is_business_day := FALSE;
        -- Columbus Day (2nd Monday in October)
        ELSIF month_num = 10 AND dow = 2 AND wom = 2 THEN
            is_holiday := TRUE;
            holiday_name := 'Columbus Day';
            is_business_day := FALSE;
        -- Veterans Day
        ELSIF month_num = 11 AND dom = 11 THEN
            is_holiday := TRUE;
            holiday_name := 'Veterans Day';
            is_business_day := FALSE;
        -- Thanksgiving (4th Thursday in November)
        ELSIF month_num = 11 AND dow = 5 AND wom = 4 THEN
            is_holiday := TRUE;
            holiday_name := 'Thanksgiving';
            is_business_day := FALSE;
        -- Christmas Day
        ELSIF month_num = 12 AND dom = 25 THEN
            is_holiday := TRUE;
            holiday_name := 'Christmas Day';
            is_business_day := FALSE;
        END IF;

        -- Insert into dim_date
        INSERT INTO dim_date (
            date_id, full_date, day_of_week, day_name, day_of_month, day_of_year,
            week_of_year, week_of_month, month_number, month_name, month_short_name,
            quarter_number, quarter_name, half_year_number, year_number, year_quarter, year_half, year_month,
            fiscal_year, fiscal_quarter, fiscal_half_year, fiscal_month, fiscal_year_quarter, fiscal_year_half,
            is_weekend, is_business_day, is_holiday, holiday_name, season
        ) VALUES (
            date_int, v_current_date, dow, TRIM(TO_CHAR(v_current_date, 'Day')), dom, doy,
            woy, wom, month_num, month_name, month_short,
            quarter_num, quarter_name, half_num, year_num, year_quarter, year_half, year_month,
            fiscal_year, fiscal_quarter, fiscal_half, fiscal_month, fiscal_year_quarter, fiscal_year_half,
            is_weekend, is_business_day, is_holiday, holiday_name, season
        );

        v_current_date := v_current_date + INTERVAL '1 day';
    END LOOP;

    RAISE NOTICE 'Date dimension populated from % to %', start_date, end_date;
END;
$$ LANGUAGE plpgsql;

-- Execute the population function
SELECT populate_dim_date('2020-01-01'::date, '2028-12-31'::date);

-- Verify
SELECT
    MIN(full_date) as min_date,
    MAX(full_date) as max_date,
    COUNT(*) as total_days,
    COUNT(DISTINCT fiscal_year) as fiscal_years
FROM dim_date;