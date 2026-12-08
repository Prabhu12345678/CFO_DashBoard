// Reinsurance Dimension Cube for CFO Dashboard

cube(`Reinsurance`, {
  title: `Reinsurance Treaty`,
  description: `Reinsurance counterparty and treaty dimension detailing reinsurer names, treaty types, attachment points, limits, and commissions.`,
  sql: `SELECT * FROM public.dim_reinsurance`,

  dimensions: {
    reinsuranceKey: {
      sql: `reinsurance_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Reinsurance Key`,
      description: `Surrogate primary key identifying the reinsurance treaty.`
    },
    reinsurerName: {
      sql: `reinsurer_name`,
      type: `string`,
      title: `Reinsurer`,
      description: `Name of the external reinsurance counterparty (e.g., Munich Re, Swiss Re, Hannover Re, SCOR).`
    },
    reinsuranceCode: {
      sql: `reinsurance_code`,
      type: `string`,
      title: `Reinsurance Code`,
      description: `Unique code identifying the reinsurance arrangement.`
    },
    treatyType: {
      sql: `treaty_type`,
      type: `string`,
      title: `Treaty Type`,
      description: `Structure of the reinsurance treaty (e.g., Quota Share, Excess of Loss, Stop Loss).`
    },
    treatyName: {
      sql: `treaty_name`,
      type: `string`,
      title: `Treaty Name`,
      description: `Descriptive name of the reinsurance treaty contract.`
    },
    attachmentPoint: {
      sql: `attachment_point`,
      type: `number`,
      title: `Attachment Point`,
      description: `Loss retention threshold above which the reinsurance treaty responds.`
    },
    limitAmount: {
      sql: `limit_amount`,
      type: `number`,
      title: `Limit Amount`,
      description: `Maximum recovery limit provided by the reinsurance treaty.`
    },
    commissionRate: {
      sql: `commission_rate`,
      type: `number`,
      title: `Commission Rate`,
      description: `Ceding commission rate received from the reinsurer.`
    }
  },

  segments: {
    proportionalTreaties: {
      sql: `${CUBE}.treaty_type = 'Proportional'`
    },
    nonProportionalTreaties: {
      sql: `${CUBE}.treaty_type = 'Non-Proportional'`
    }
  }
});
