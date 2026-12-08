// Time Dimension Cube for CFO Dashboard
// Supports both Fiscal (Oct-Sep) and Calendar hierarchies
// Uses dim_date table (contains all time attributes)

cube(`Time`, {
  title: `Time & Fiscal Calendar`,
  description: `Conformed date and fiscal calendar dimension supporting both October-September fiscal periods (FY, half-year, quarter, month) and standard calendar periods.`,
  sql: `SELECT * FROM public.dim_date`,

  dimensions: {
    timeKey: {
      sql: `date_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Time Key`,
      description: `Surrogate primary key identifying the calendar date.`
    },

    // Fiscal Time Hierarchy (Oct-Sep)
    fiscalYear: {
      sql: `${CUBE}.fiscal_year`,
      type: `number`,
      title: `Fiscal Year`,
      description: `Fiscal year number (October through September fiscal calendar, e.g., 2024, 2025, 2026).`
    },
    fiscalHalfYear: {
      sql: `${CUBE}.fiscal_half_year`,
      type: `number`,
      title: `Fiscal Half Year`,
      description: `Fiscal half-year number (1 for Oct-Mar, 2 for Apr-Sep).`
    },
    fiscalQuarter: {
      sql: `${CUBE}.fiscal_quarter`,
      type: `number`,
      title: `Fiscal Quarter`,
      description: `Fiscal quarter number within the fiscal year (1 to 4).`
    },
    fiscalMonth: {
      sql: `${CUBE}.fiscal_month`,
      type: `number`,
      title: `Fiscal Month`,
      description: `Fiscal month number within the fiscal year (1 for Oct through 12 for Sep).`
    },
    monthName: {
      sql: `month_name`,
      type: `string`,
      title: `Month`,
      description: `Full calendar month name (e.g., October, January).`
    },
    monthShortName: {
      sql: `month_short_name`,
      type: `string`,
      title: `Month Short`,
      description: `Three-letter abbreviated month name (e.g., Oct, Jan).`
    },
    dateValue: {
      sql: `full_date`,
      type: `time`,
      title: `Date`,
      description: `Full calendar date timestamp for time-series queries with granularities (day, week, month, quarter, year).`
    },

    // Calendar Time Hierarchy
    year: {
      sql: `year_number`,
      type: `number`,
      title: `Calendar Year`,
      description: `Standard calendar year number.`
    },
    halfYear: {
      sql: `half_year_number`,
      type: `number`,
      title: `Calendar Half Year`,
      description: `Standard calendar half-year number (1 or 2).`
    },
    quarter: {
      sql: `quarter_number`,
      type: `number`,
      title: `Calendar Quarter`,
      description: `Standard calendar quarter number (1 to 4).`
    },
    month: {
      sql: `month_number`,
      type: `number`,
      title: `Calendar Month`,
      description: `Standard calendar month number (1 to 12).`
    },
    yearMonth: {
      sql: `year_month`,
      type: `string`,
      title: `Calendar Year-Month`,
      description: `Formatted calendar year and month string (YYYY-MM).`
    },
    yearQuarter: {
      sql: `year_quarter`,
      type: `string`,
      title: `Calendar Year-Quarter`,
      description: `Formatted calendar year and quarter string (YYYY-Qn).`
    },
    yearHalf: {
      sql: `year_half`,
      type: `string`,
      title: `Calendar Year-Half`,
      description: `Formatted calendar year and half-year string (YYYY-Hn).`
    },
    day: {
      sql: `day_of_month`,
      type: `number`,
      title: `Day`,
      description: `Day of the month (1 to 31).`
    },
    dayOfWeek: {
      sql: `day_of_week`,
      type: `number`,
      title: `Day of Week`,
      description: `Numeric day of the week.`
    },
    dayName: {
      sql: `day_name`,
      type: `string`,
      title: `Day Name`,
      description: `Full weekday name (e.g., Monday, Tuesday).`
    },
    weekOfYear: {
      sql: `week_of_year`,
      type: `number`,
      title: `Week of Year`,
      description: `ISO week number within the calendar year.`
    },
    weekOfMonth: {
      sql: `week_of_month`,
      type: `number`,
      title: `Week of Month`,
      description: `Week index within the calendar month (1 to 5).`
    },
    isWeekend: {
      sql: `is_weekend`,
      type: `boolean`,
      title: `Is Weekend`,
      description: `True if the date falls on a Saturday or Sunday.`
    },
    isBusinessDay: {
      sql: `is_business_day`,
      type: `boolean`,
      title: `Is Business Day`,
      description: `True if the date is an underwriting/accounting business day.`
    },
    isHoliday: {
      sql: `is_holiday`,
      type: `boolean`,
      title: `Is Holiday`,
      description: `True if the date is marked as a public holiday.`
    },
    holidayName: {
      sql: `holiday_name`,
      type: `string`,
      title: `Holiday Name`,
      description: `Name of the public holiday if applicable.`
    },
    season: {
      sql: `season`,
      type: `string`,
      title: `Season`,
      description: `Seasonal period (Spring, Summer, Autumn, Winter) relevant to Health/Travel claims patterns.`
    },

    // Fiscal Period helpers
    fiscalYearHalf: {
      sql: `fiscal_year_half`,
      type: `string`,
      title: `Fiscal Half Period`,
      description: `Formatted fiscal half-year label (e.g., FY2026-H1).`
    },
    fiscalPeriod: {
      sql: `fiscal_year_quarter`,
      type: `string`,
      title: `Fiscal Period`,
      description: `Formatted fiscal quarter label (e.g., FY2026-Q1).`
    },
    fiscalYearQuarter: {
      sql: `fiscal_year_quarter`,
      type: `string`,
      title: `Fiscal Year-Quarter`,
      description: `Canonical fiscal year-quarter identifier (e.g., FY2026-Q1).`
    },
    fiscalYearMonth: {
      sql: `${CUBE}.fiscal_year || '-' || LPAD(${CUBE}.fiscal_month::text, 2, '0')`,
      type: `string`,
      title: `Fiscal Year-Month`,
      description: `Formatted fiscal year and fiscal month string (YYYY-MM).`
    }
  }
});
