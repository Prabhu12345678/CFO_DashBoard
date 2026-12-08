// Market Specialty Dimension Cube for CFO Dashboard

cube(`MarketSpecialty`, {
  title: `Market Specialty`,
  description: `Market and geographic specialty segmentation (e.g., Retail USA, Corporate Europe, Affinity Global).`,
  sql: `SELECT * FROM public.dim_market_specialty`,

  measures: {
    recordCount: {
      type: `count`,
      title: `Market Specialty Count`,
      description: `Number of market specialty classifications.`
    }
  },

  dimensions: {
    msKey: {
      sql: `ms_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Market Specialty Key`,
      description: `Surrogate primary key identifying the market specialty.`
    },
    msCode: {
      sql: `ms_code`,
      type: `string`,
      title: `Market Specialty Code`,
      description: `Unique code identifying the market specialty.`
    },
    msName: {
      sql: `ms_name`,
      type: `string`,
      title: `Market Specialty`,
      description: `Display name of the market specialty.`
    },
    marketSegment: {
      sql: `market_segment`,
      type: `string`,
      title: `Market Segment`,
      description: `Customer segment focus (Retail, SME, Corporate, Enterprise, Affinity).`
    },
    geography: {
      sql: `geography`,
      type: `string`,
      title: `Geography`,
      description: `Target geography (USA, Europe, Global).`
    }
  }
});
