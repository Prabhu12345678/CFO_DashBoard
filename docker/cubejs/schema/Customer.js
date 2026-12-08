// Customer Dimension Cube for CFO Dashboard

cube(`Customer`, {
  title: `Customer`,
  description: `Policyholder and enterprise client dimension including customer segment, underwriting risk profile, industry, and annual premium.`,
  sql: `SELECT * FROM public.dim_customer`,

  dimensions: {
    customerKey: {
      sql: `customer_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Customer Key`,
      description: `Surrogate primary key identifying the customer.`
    },
    customerName: {
      sql: `customer_name`,
      type: `string`,
      title: `Customer`,
      description: `Legal or display name of the insured customer or corporate client.`
    },
    customerCode: {
      sql: `customer_code`,
      type: `string`,
      title: `Customer Code`,
      description: `Unique business identifier code for the customer.`
    },
    customerSegment: {
      sql: `customer_type`,
      type: `string`,
      title: `Customer Segment`,
      description: `Market segment of the customer (e.g., Corporate, SME, Individual, Affinity).`
    },
    riskProfile: {
      sql: `risk_profile`,
      type: `string`,
      title: `Risk Profile`,
      description: `Underwriting risk tier assigned to the customer (e.g., Low, Medium, High).`
    },
    industry: {
      sql: `industry`,
      type: `string`,
      title: `Industry`,
      description: `Industry sector of corporate policyholders.`
    },
    annualPremium: {
      sql: `annual_premium`,
      type: `number`,
      title: `Annual Premium`,
      description: `Contracted baseline annual premium for the customer account.`
    },
    inceptionDate: {
      sql: `inception_date`,
      type: `time`,
      title: `Inception Date`,
      description: `Date when the customer relationship began.`
    },
    countryKey: {
      sql: `country_id`,
      type: `number`,
      shown: false,
      title: `Country Foreign Key`,
      description: `Foreign key linking the customer to the Country dimension.`
    },
    segmentKey: {
      sql: `segment_id`,
      type: `number`,
      shown: false,
      title: `Segment Foreign Key`,
      description: `Foreign key linking the customer to its segment.`
    },
    accountManagerKey: {
      sql: `account_manager_id`,
      type: `number`,
      shown: false,
      title: `Account Manager Foreign Key`,
      description: `Foreign key identifying the assigned account manager.`
    }
  },

  segments: {
    highRiskCustomers: {
      sql: `${CUBE}.risk_profile IN ('High', 'Very High')`
    },
    corporateCustomers: {
      sql: `${CUBE}.customer_type IN ('Corporate', 'Enterprise')`
    }
  }
});
