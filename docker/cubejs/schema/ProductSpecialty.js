// Product Specialty Dimension Cube for CFO Dashboard

cube(`ProductSpecialty`, {
  title: `Product Specialty`,
  description: `Detailed product specialty sub-classifications mapped to underwriting specialties and lines.`,
  sql: `SELECT * FROM public.dim_product_specialty`,

  measures: {
    recordCount: {
      type: `count`,
      title: `Product Specialty Count`,
      description: `Number of product specialty tiers.`
    }
  },

  dimensions: {
    psKey: {
      sql: `ps_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Product Specialty Key`,
      description: `Surrogate primary key identifying the product specialty.`
    },
    psCode: {
      sql: `ps_code`,
      type: `string`,
      title: `Product Specialty Code`,
      description: `Unique code identifying the product specialty.`
    },
    psName: {
      sql: `ps_name`,
      type: `string`,
      title: `Product Specialty`,
      description: `Display name of the product specialty.`
    },
    productLine: {
      sql: `product_line`,
      type: `string`,
      title: `Product Line`,
      description: `Associated insurance product line (Health, Motor, Travel).`
    }
  }
});
