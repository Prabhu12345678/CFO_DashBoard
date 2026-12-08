// Loss Reason Dimension Cube for CFO Dashboard (Budget Planning)

cube(`LossReason`, {
  title: `Policy Loss / Attrition Reason`,
  description: `Reason codes explaining budgeted policy attrition and termination assumptions (Price Competition, Coverage Gaps, Claims Experience, Regulatory Change).`,
  sql: `SELECT * FROM public.dim_loss_reason`,

  measures: {
    recordCount: {
      type: `count`,
      title: `Loss Reason Count`,
      description: `Number of loss/attrition reason categories.`
    }
  },

  dimensions: {
    lossReasonKey: {
      sql: `loss_reason_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Loss Reason Key`,
      description: `Surrogate primary key identifying the loss reason.`
    },
    lossReasonCode: {
      sql: `loss_reason_code`,
      type: `string`,
      title: `Loss Reason Code`,
      description: `Short code identifying the attrition driver (PRICE, COVER, SERV, CLAIMS, etc.).`
    },
    lossReasonName: {
      sql: `loss_reason_name`,
      type: `string`,
      title: `Loss Reason`,
      description: `Descriptive name of the policy loss or non-renewal reason.`
    },
    lossCategory: {
      sql: `loss_category`,
      type: `string`,
      title: `Loss Category`,
      description: `Voluntary vs Involuntary attrition classification.`
    }
  }
});
