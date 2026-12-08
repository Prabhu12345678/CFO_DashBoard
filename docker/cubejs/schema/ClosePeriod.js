// Close Period Dimension Cube for CFO Dashboard (Variance Analysis)

cube(`ClosePeriod`, {
  title: `Accounting Close Period`,
  description: `Financial close calendar tracking monthly, quarterly, and annual accounting periods along with Open, Closed, and Locked statuses.`,
  sql: `SELECT * FROM public.dim_close_period`,

  measures: {
    recordCount: {
      type: `count`,
      title: `Close Period Count`,
      description: `Number of accounting close periods.`
    }
  },

  dimensions: {
    periodKey: {
      sql: `period_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Close Period Key`,
      description: `Surrogate primary key identifying the close period.`
    },
    periodCode: {
      sql: `period_code`,
      type: `string`,
      title: `Close Period Code`,
      description: `Canonical close period code (e.g., 2024Q1, 2025Q4).`
    },
    periodName: {
      sql: `period_name`,
      type: `string`,
      title: `Close Period`,
      description: `Display name of the close period (e.g., Q1 2024).`
    },
    yearNumber: {
      sql: `year_number`,
      type: `number`,
      title: `Close Year`,
      description: `Year of the close period.`
    },
    quarterNumber: {
      sql: `quarter_number`,
      type: `number`,
      title: `Close Quarter`,
      description: `Quarter number (1-4) of the close period.`
    },
    periodType: {
      sql: `period_type`,
      type: `string`,
      title: `Period Type`,
      description: `Cadence (Monthly, Quarterly, Annual).`
    },
    status: {
      sql: `status`,
      type: `string`,
      title: `Close Status`,
      description: `Accounting close lock state (Open, Closed, Locked).`
    },
    isCurrent: {
      sql: `is_current`,
      type: `boolean`,
      title: `Is Current Period`,
      description: `Whether this period is the currently active accounting close.`
    }
  }
});
