// Segment Dimension Cube for CFO Dashboard

cube(`Segment`, {
  title: `Market Segment`,
  description: `Customer portfolio tiering across Retail, SME, Corporate, Enterprise, and Affinity segments.`,
  sql: `SELECT * FROM public.dim_segment`,

  measures: {
    recordCount: {
      type: `count`,
      title: `Segment Count`,
      description: `Number of market segments.`
    }
  },

  dimensions: {
    segmentKey: {
      sql: `segment_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Segment Key`,
      description: `Surrogate primary key identifying the market segment.`
    },
    segmentCode: {
      sql: `segment_code`,
      type: `string`,
      title: `Segment Code`,
      description: `Short segment code (RET, SME, CORP, ENT, AFF).`
    },
    segmentName: {
      sql: `segment_name`,
      type: `string`,
      title: `Segment Name`,
      description: `Commercial customer segment name.`
    },
    segmentTier: {
      sql: `segment_tier`,
      type: `string`,
      title: `Segment Tier`,
      description: `Tier classification (Tier 1 to Tier 4).`
    },
    minPremium: {
      sql: `min_premium`,
      type: `number`,
      title: `Min Segment Premium`,
      description: `Minimum annual premium threshold for the segment.`
    },
    maxPremium: {
      sql: `max_premium`,
      type: `number`,
      title: `Max Segment Premium`,
      description: `Maximum annual premium threshold for the segment.`
    }
  }
});
