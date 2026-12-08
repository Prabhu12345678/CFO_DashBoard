// Budget Reference Dimension Cube for CFO Dashboard

cube(`BudgetReference`, {
  title: `Budget Reference`,
  description: `Categorizes budget scenario and adjustment references (Baseline, Adjustment, Best Case, Worst Case, Base Case).`,
  sql: `SELECT * FROM public.dim_budget_reference`,

  measures: {
    recordCount: {
      type: `count`,
      title: `Budget Reference Count`,
      description: `Number of budget reference categories.`
    }
  },

  dimensions: {
    refKey: {
      sql: `ref_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Budget Reference Key`,
      description: `Surrogate primary key identifying the budget reference.`
    },
    refCode: {
      sql: `ref_code`,
      type: `string`,
      title: `Budget Reference Code`,
      description: `Short reference code (BASE, ADJ, SCEN-BEST, SCEN-WORST, SCEN-BASE).`
    },
    refDescription: {
      sql: `ref_description`,
      type: `string`,
      title: `Budget Reference`,
      description: `Descriptive label of the budget scenario or reference.`
    },
    refCategory: {
      sql: `ref_category`,
      type: `string`,
      title: `Reference Category`,
      description: `Reference grouping (Baseline, Adjustment, Scenario).`
    }
  }
});
