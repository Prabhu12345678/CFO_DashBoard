// Policy Dimension Cube for CFO Dashboard

cube(`Policy`, {
  title: `Policy`,
  description: `Insurance policy master dimension containing policy number, type, coverage level, status, sum insured, and effective dates.`,
  sql: `SELECT * FROM public.dim_policy`,

  dimensions: {
    policyKey: {
      sql: `policy_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Policy Key`,
      description: `Surrogate primary key identifying the insurance policy.`
    },
    policyNumber: {
      sql: `policy_number`,
      type: `string`,
      title: `Policy Number`,
      description: `Unique policy identifier code (e.g., POL-HLTH-0001).`
    },
    policyType: {
      sql: `policy_type`,
      type: `string`,
      title: `Policy Type`,
      description: `Classification of the insurance policy contract.`
    },
    coverageLevel: {
      sql: `COALESCE(policy_type, 'Standard')`,
      type: `string`,
      title: `Coverage Level`,
      description: `Tier or level of insurance coverage provided by the policy.`
    },
    policyStatus: {
      sql: `status`,
      type: `string`,
      title: `Policy Status`,
      description: `Current lifecycle status of the policy (e.g., Active, Expired, Cancelled).`
    },
    premiumAmount: {
      sql: `premium_amount`,
      type: `number`,
      title: `Premium Amount`,
      description: `Contracted policy premium amount.`
    },
    sumInsured: {
      sql: `sum_insured`,
      type: `number`,
      title: `Sum Insured`,
      description: `Maximum insured coverage limit on the policy.`
    },
    inceptionDate: {
      sql: `inception_date`,
      type: `time`,
      title: `Inception Date`,
      description: `Date when policy coverage took effect.`
    },
    expiryDate: {
      sql: `expiry_date`,
      type: `time`,
      title: `Expiry Date`,
      description: `Date when policy coverage expires.`
    },
    renewalDate: {
      sql: `renewal_date`,
      type: `time`,
      title: `Renewal Date`,
      description: `Scheduled renewal date for the policy.`
    },
    customerKey: {
      sql: `customer_id`,
      type: `number`,
      shown: false,
      title: `Customer Foreign Key`,
      description: `Foreign key linking the policy to the Customer dimension.`
    },
    businessLineKey: {
      sql: `business_line_id`,
      type: `number`,
      shown: false,
      title: `Business Line Foreign Key`,
      description: `Foreign key linking the policy to the BusinessLine dimension.`
    },
    currencyCode: {
      sql: `currency_code`,
      type: `string`,
      title: `Currency Code`,
      description: `ISO currency code in which the policy is denominated.`
    },
    distributionChannel: {
      sql: `distribution_channel`,
      type: `string`,
      title: `Distribution Channel`,
      description: `Channel through which the policy was underwritten.`
    }
  },

  segments: {
    activePolicies: {
      sql: `${CUBE}.status = 'Active'`
    },
    lapsedOrCancelledPolicies: {
      sql: `${CUBE}.status IN ('Lapsed', 'Cancelled')`
    }
  }
});
