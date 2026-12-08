// Active Close Dimension Cube for CFO Dashboard (Variance Analysis)

cube(`ActiveClose`, {
  title: `Active Close Flag`,
  description: `Indicates whether records belong to an Active (open) or Closed accounting period/policy cycle.`,
  sql: `SELECT * FROM public.dim_active_close`,

  measures: {
    recordCount: {
      type: `count`,
      title: `Active Close State Count`,
      description: `Number of active-close flag states.`
    }
  },

  dimensions: {
    activeCloseKey: {
      sql: `active_close_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Active Close Key`,
      description: `Surrogate primary key identifying the active-close state.`
    },
    activeCloseFlag: {
      sql: `active_close_flag`,
      type: `boolean`,
      title: `Is Active Close`,
      description: `True when the period/cycle is open and active.`
    },
    activeCloseName: {
      sql: `active_close_name`,
      type: `string`,
      title: `Active Close Status`,
      description: `Label (Active or Closed).`
    },
    description: {
      sql: `description`,
      type: `string`,
      title: `Description`,
      description: `Explanation of the active-close state.`
    }
  }
});
