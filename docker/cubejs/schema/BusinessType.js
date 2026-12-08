// Business Type Dimension Cube for CFO Dashboard

cube(`BusinessType`, {
  title: `Transaction Business Type`,
  description: `Policy lifecycle transaction type distinguishing New Business, Renewal, Endorsement, Cancellation, and Reinstatement.`,
  sql: `SELECT * FROM public.dim_business_type`,

  measures: {
    recordCount: {
      type: `count`,
      title: `Business Type Count`,
      description: `Number of policy transaction types.`
    }
  },

  dimensions: {
    businessTypeKey: {
      sql: `business_type_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Business Type Key`,
      description: `Surrogate primary key identifying the business transaction type.`
    },
    businessTypeCode: {
      sql: `business_type_code`,
      type: `string`,
      title: `Business Type Code`,
      description: `Short transaction code (NB, RNW, END, CAN, MTA, REINST).`
    },
    businessTypeName: {
      sql: `business_type_name`,
      type: `string`,
      title: `Business Type`,
      description: `Name of the business origination/retention type.`
    },
    businessTypeGroup: {
      sql: `business_type_group`,
      type: `string`,
      title: `Business Type Group`,
      description: `Grouping (Origination, Retention, Modification).`
    }
  }
});
