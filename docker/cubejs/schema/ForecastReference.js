// Forecast Reference Dimension Cube for CFO Dashboard

cube(`ForecastReference`, {
  title: `Forecast Reference`,
  description: `Categorizes rolling forecast scenarios and adjustment references (Baseline, Best Case, Worst Case, Quarterly/Monthly Adjustments).`,
  sql: `SELECT * FROM public.dim_forecast_reference`,

  measures: {
    recordCount: {
      type: `count`,
      title: `Forecast Reference Count`,
      description: `Number of forecast reference categories.`
    }
  },

  dimensions: {
    refKey: {
      sql: `ref_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Forecast Reference Key`,
      description: `Surrogate primary key identifying the forecast reference.`
    },
    refCode: {
      sql: `ref_code`,
      type: `string`,
      title: `Forecast Reference Code`,
      description: `Short reference code (BASE, BEST, WORST, QTR-ADJ, MTH-ADJ).`
    },
    refDescription: {
      sql: `ref_description`,
      type: `string`,
      title: `Forecast Reference`,
      description: `Descriptive label of the forecast scenario or reference.`
    },
    refCategory: {
      sql: `ref_category`,
      type: `string`,
      title: `Reference Category`,
      description: `Reference grouping (Baseline, Best Case, Worst Case, Adjustment).`
    }
  }
});
