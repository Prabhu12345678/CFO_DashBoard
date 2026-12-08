// Settled Dimension Cube for CFO Dashboard (Variance Analysis)

cube(`Settled`, {
  title: `Settlement Status`,
  description: `Indicates whether claims/premium balances are Settled, Unsettled, or Disputed.`,
  sql: `SELECT * FROM public.dim_settled`,

  measures: {
    recordCount: {
      type: `count`,
      title: `Settlement Status Count`,
      description: `Number of settlement status types.`
    }
  },

  dimensions: {
    settledKey: {
      sql: `settled_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Settled Key`,
      description: `Surrogate primary key identifying the settlement status.`
    },
    settledFlag: {
      sql: `settled_flag`,
      type: `boolean`,
      title: `Settled Flag`,
      description: `Boolean indicator showing whether balances are settled.`
    },
    settledName: {
      sql: `settled_name`,
      type: `string`,
      title: `Settlement Status`,
      description: `Settlement status label (Settled, Unsettled, Settled - Disputed).`
    },
    settlementType: {
      sql: `settlement_type`,
      type: `string`,
      title: `Settlement Type`,
      description: `Settlement category (Full, Partial, Disputed).`
    }
  }
});
