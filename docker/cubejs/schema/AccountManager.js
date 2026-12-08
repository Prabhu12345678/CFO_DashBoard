// Account Manager Dimension Cube for CFO Dashboard

cube(`AccountManager`, {
  title: `Account Manager`,
  description: `Commercial underwriting and client relationship managers owning regional and global customer portfolios.`,
  sql: `SELECT * FROM public.dim_account_manager`,

  measures: {
    recordCount: {
      type: `count`,
      title: `Account Manager Count`,
      description: `Number of account managers.`
    }
  },

  dimensions: {
    amKey: {
      sql: `am_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Account Manager Key`,
      description: `Surrogate primary key identifying the account manager.`
    },
    amCode: {
      sql: `am_code`,
      type: `string`,
      title: `Account Manager Code`,
      description: `Unique identifier code for the account manager.`
    },
    amName: {
      sql: `am_name`,
      type: `string`,
      title: `Account Manager`,
      description: `Full name of the assigned account manager.`
    },
    amEmail: {
      sql: `am_email`,
      type: `string`,
      title: `Account Manager Email`,
      description: `Corporate email address of the account manager.`
    },
    territory: {
      sql: `territory`,
      type: `string`,
      title: `Territory`,
      description: `Geographic or segment portfolio territory managed.`
    },
    hireDate: {
      sql: `hire_date`,
      type: `time`,
      title: `Hire Date`,
      description: `Date when the account manager joined.`
    }
  }
});
