// Revenue Type Dimension Cube for CFO Dashboard

cube(`RevenueType`, {
  title: `Revenue Type`,
  description: `Accounting classification of insurance revenue streams (Gross Written Premium, Net Earned Premium, Commission, Fees, Investment Income, Reinsurance Recoveries).`,
  sql: `SELECT * FROM public.dim_revenue_type`,

  measures: {
    recordCount: {
      type: `count`,
      title: `Revenue Type Count`,
      description: `Number of revenue classifications.`
    }
  },

  dimensions: {
    revenueTypeKey: {
      sql: `revenue_type_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Revenue Type Key`,
      description: `Surrogate primary key identifying the revenue type.`
    },
    revenueTypeCode: {
      sql: `revenue_type_code`,
      type: `string`,
      title: `Revenue Type Code`,
      description: `Standard accounting code (GWP, NWP, GEP, NEP, COMM, FEE, INV, REINS).`
    },
    revenueTypeName: {
      sql: `revenue_type_name`,
      type: `string`,
      title: `Revenue Type`,
      description: `Descriptive name of the revenue type.`
    },
    revenueCategory: {
      sql: `revenue_category`,
      type: `string`,
      title: `Revenue Category`,
      description: `Broad grouping (Earned, Unearned, Other).`
    }
  }
});
