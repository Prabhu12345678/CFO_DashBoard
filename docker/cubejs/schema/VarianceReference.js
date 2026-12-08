// Variance Reference Dimension Cube for CFO Dashboard

cube(`VarianceReference`, {
  title: `Variance Reference`,
  description: `Categorizes variance posting source references (Actuals, Provisions, Adjustments, Reclassification, Estimates).`,
  sql: `SELECT * FROM public.dim_variance_reference`,

  measures: {
    recordCount: {
      type: `count`,
      title: `Variance Reference Count`,
      description: `Number of variance reference categories.`
    }
  },

  dimensions: {
    refKey: {
      sql: `ref_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Variance Reference Key`,
      description: `Surrogate primary key identifying the variance reference.`
    },
    refCode: {
      sql: `ref_code`,
      type: `string`,
      title: `Variance Reference Code`,
      description: `Short reference code (ACT, PROV, ADJ, RECL, EST).`
    },
    refDescription: {
      sql: `ref_description`,
      type: `string`,
      title: `Variance Reference`,
      description: `Descriptive label of the variance posting reference.`
    },
    refCategory: {
      sql: `ref_category`,
      type: `string`,
      title: `Reference Category`,
      description: `Reference grouping (Actuals, Provisions, Adjustments, Reclassification, Estimates).`
    }
  }
});
