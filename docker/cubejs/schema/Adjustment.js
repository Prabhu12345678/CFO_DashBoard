// Adjustment Dimension Cube for CFO Dashboard (Variance Analysis)

cube(`Adjustment`, {
  title: `Accounting Adjustment`,
  description: `Variance adjustment classifications including IBNR Reserve, Premium Deficiency Reserve, Reinsurance Recovery, FX, and Accrual adjustments.`,
  sql: `SELECT * FROM public.dim_adjustment`,

  measures: {
    recordCount: {
      type: `count`,
      title: `Adjustment Count`,
      description: `Number of adjustment categories.`
    }
  },

  dimensions: {
    adjustmentKey: {
      sql: `adjustment_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Adjustment Key`,
      description: `Surrogate primary key identifying the accounting adjustment.`
    },
    adjustmentCode: {
      sql: `adjustment_code`,
      type: `string`,
      title: `Adjustment Code`,
      description: `Short adjustment code (IBNR, PDR, REINS-REC, FX, ACCRUAL, etc.).`
    },
    adjustmentName: {
      sql: `adjustment_name`,
      type: `string`,
      title: `Adjustment Name`,
      description: `Display name of the accounting adjustment.`
    },
    adjustmentType: {
      sql: `adjustment_type`,
      type: `string`,
      title: `Adjustment Type`,
      description: `Financial area affected (Reserve, Premium, Commission, Claim, Expense, Reinsurance, Other).`
    },
    impactDirection: {
      sql: `impact_direction`,
      type: `string`,
      title: `Impact Direction`,
      description: `Direction of financial impact (Positive, Negative, Neutral).`
    }
  }
});
