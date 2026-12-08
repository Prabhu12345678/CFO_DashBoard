// Distribution Channel Dimension Cube for CFO Dashboard

cube(`Channel`, {
  title: `Distribution Channel`,
  description: `Distribution channel dimension representing how insurance policies are sold (e.g., Broker, Agent, Direct, Digital, Bancassurance).`,
  sql: `SELECT * FROM public.dim_distribution_channel`,

  dimensions: {
    channelKey: {
      sql: `channel_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Channel Key`,
      description: `Surrogate primary key identifying the distribution channel.`
    },
    channelName: {
      sql: `channel_name`,
      type: `string`,
      title: `Channel`,
      description: `Name of the sales/distribution channel (e.g., Broker, Direct, Bancassurance, Digital).`
    },
    channelCode: {
      sql: `channel_code`,
      type: `string`,
      title: `Channel Code`,
      description: `Short alphanumeric code for the distribution channel.`
    },
    channelType: {
      sql: `channel_type`,
      type: `string`,
      title: `Channel Type`,
      description: `Classification of the distribution channel (e.g., Intermediated, Direct).`
    },
    commissionRate: {
      sql: `commission_rate`,
      type: `number`,
      title: `Commission Rate`,
      description: `Standard commission rate associated with the distribution channel.`
    }
  }
});
