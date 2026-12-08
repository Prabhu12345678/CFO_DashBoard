// Business Unit Dimension Cube for CFO Dashboard

cube(`BusinessUnit`, {
  title: `Business Unit`,
  description: `Regional and global operating business units aligned to Health, Motor & Fleet, and Travel lines.`,
  sql: `SELECT * FROM public.dim_business_unit`,

  measures: {
    recordCount: {
      type: `count`,
      title: `Business Unit Count`,
      description: `Number of business units.`
    }
  },

  dimensions: {
    buKey: {
      sql: `bu_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Business Unit Key`,
      description: `Surrogate primary key identifying the business unit.`
    },
    buCode: {
      sql: `bu_code`,
      type: `string`,
      title: `Business Unit Code`,
      description: `Short code identifying the business unit (e.g., HLTH-US, MOTF-EU).`
    },
    buName: {
      sql: `bu_name`,
      type: `string`,
      title: `Business Unit`,
      description: `Name of the operating business unit.`
    },
    buRegion: {
      sql: `region`,
      type: `string`,
      title: `Business Unit Region`,
      description: `Operating region assigned to the business unit.`
    }
  }
});
