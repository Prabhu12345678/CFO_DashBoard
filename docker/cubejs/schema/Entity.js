// Entity Dimension Cube for CFO Dashboard

cube(`Entity`, {
  title: `Reporting Entity`,
  description: `Consolidated legal entities, holding companies, subsidiaries, and operating divisions for group financial reporting.`,
  sql: `SELECT * FROM public.dim_entity`,

  measures: {
    recordCount: {
      type: `count`,
      title: `Entity Count`,
      description: `Number of reporting entities.`
    }
  },

  dimensions: {
    entityKey: {
      sql: `entity_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Entity Key`,
      description: `Surrogate primary key identifying the reporting entity.`
    },
    entityCode: {
      sql: `entity_code`,
      type: `string`,
      title: `Entity Code`,
      description: `Unique identifier code for the reporting entity.`
    },
    entityName: {
      sql: `entity_name`,
      type: `string`,
      title: `Entity`,
      description: `Name of the legal entity or reporting division.`
    },
    entityType: {
      sql: `entity_type`,
      type: `string`,
      title: `Entity Type`,
      description: `Classification (Legal Entity, Division, Branch, Profit Center).`
    },
    consolidationFlag: {
      sql: `consolidation_flag`,
      type: `boolean`,
      title: `Consolidated`,
      description: `Whether the entity is included in group financial consolidation.`
    }
  }
});
