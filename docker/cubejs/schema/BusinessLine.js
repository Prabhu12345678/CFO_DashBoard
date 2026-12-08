// Business Line Dimension Cube for CFO Dashboard

cube(`BusinessLine`, {
  title: `Business Line`,
  description: `Conformed insurance business line dimension classifying policies and financials into Health, Motor & Fleet, and Travel lines.`,
  sql: `SELECT * FROM public.dim_business_line`,

  dimensions: {
    businessLineKey: {
      sql: `bl_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Business Line Key`,
      description: `Surrogate primary key identifying the insurance business line.`
    },
    businessLineName: {
      sql: `bl_name`,
      type: `string`,
      title: `Business Line`,
      description: `Name of the insurance business line (e.g., Health, Motor & Fleet, Travel).`
    },
    businessLineCode: {
      sql: `bl_code`,
      type: `string`,
      title: `Business Line Code`,
      description: `Short standardized code for the insurance business line.`
    },
    businessLineCategory: {
      sql: `bl_category`,
      type: `string`,
      title: `Business Line Category`,
      description: `High-level underwriting category grouping business lines.`
    }
  }
});
