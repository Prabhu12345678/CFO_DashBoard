// Frequency Dimension Cube for CFO Dashboard

cube(`Frequency`, {
  title: `Billing & Reporting Frequency`,
  description: `Policy billing and financial planning cadence (Monthly, Quarterly, Semi-Annual, Annual).`,
  sql: `SELECT * FROM public.dim_frequency`,

  measures: {
    recordCount: {
      type: `count`,
      title: `Frequency Count`,
      description: `Number of frequency tiers.`
    }
  },

  dimensions: {
    frequencyKey: {
      sql: `frequency_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Frequency Key`,
      description: `Surrogate primary key identifying the billing frequency.`
    },
    frequencyCode: {
      sql: `frequency_code`,
      type: `string`,
      title: `Frequency Code`,
      description: `Short frequency code (MTH, QTR, SAA, ANN).`
    },
    frequencyName: {
      sql: `frequency_name`,
      type: `string`,
      title: `Frequency`,
      description: `Human-readable frequency name.`
    },
    periodsPerYear: {
      sql: `periods_per_year`,
      type: `number`,
      title: `Periods Per Year`,
      description: `Number of billing or reporting cycles per year.`
    }
  }
});
