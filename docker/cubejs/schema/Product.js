// Product Dimension Cube for CFO Dashboard

cube(`Product`, {
  title: `Insurance Product`,
  description: `Insurance product catalog dimension describing product names, codes, coverage types, and sum insured bounds.`,
  sql: `SELECT * FROM public.dim_product`,

  dimensions: {
    productKey: {
      sql: `product_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Product Key`,
      description: `Surrogate primary key identifying the insurance product.`
    },
    productName: {
      sql: `product_name`,
      type: `string`,
      title: `Product`,
      description: `Commercial name of the insurance product.`
    },
    productCode: {
      sql: `product_code`,
      type: `string`,
      title: `Product Code`,
      description: `Unique internal product code.`
    },
    coverageType: {
      sql: `coverage_type`,
      type: `string`,
      title: `Coverage Type`,
      description: `Category of risk coverage offered by the product.`
    },
    minSumInsured: {
      sql: `min_sum_insured`,
      type: `number`,
      title: `Min Sum Insured`,
      description: `Minimum sum insured permitted under this product.`
    },
    maxSumInsured: {
      sql: `max_sum_insured`,
      type: `number`,
      title: `Max Sum Insured`,
      description: `Maximum sum insured permitted under this product.`
    },
    businessLineKey: {
      sql: `business_line_id`,
      type: `number`,
      shown: false,
      title: `Business Line Foreign Key`,
      description: `Foreign key linking the product to the BusinessLine dimension.`
    },
    specialtyKey: {
      sql: `specialty_id`,
      type: `number`,
      shown: false,
      title: `Specialty Foreign Key`,
      description: `Foreign key identifying the underwriting specialty.`
    }
  }
});
