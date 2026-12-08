// Budget Version Dimension Cube for CFO Dashboard

cube(`BudgetVersion`, {
  title: `Budget Version`,
  description: `Approved and revised annual budget version metadata including fiscal year, status, approval date, and effective period.`,
  sql: `SELECT * FROM public.dim_budget_version`,

  measures: {
    recordCount: {
      type: `count`,
      title: `Budget Version Count`,
      description: `Number of budget version records matching the query.`
    }
  },

  dimensions: {
    versionKey: {
      sql: `version_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Budget Version Key`,
      description: `Surrogate primary key identifying the budget version.`
    },
    versionCode: {
      sql: `version_code`,
      type: `string`,
      title: `Version Code`,
      description: `Unique code identifying the budget version (e.g., BUD-2024-APPROVED).`
    },
    versionName: {
      sql: `version_name`,
      type: `string`,
      title: `Version Name`,
      description: `Descriptive display name of the budget version.`
    },
    fiscalYear: {
      sql: `${CUBE}.fiscal_year`,
      type: `number`,
      title: `Fiscal Year`,
      description: `Fiscal year covered by the budget version.`
    },
    versionType: {
      sql: `version_type`,
      type: `string`,
      title: `Version Type`,
      description: `Lifecycle classification of the budget (e.g., Approved, Final, Revised).`
    },
    status: {
      sql: `status`,
      type: `string`,
      title: `Status`,
      description: `Current status of the budget version (e.g., Active, Archived).`
    },
    approvedDate: {
      sql: `approved_date`,
      type: `time`,
      title: `Approved Date`,
      description: `Date when the budget version was approved.`
    },
    effectiveFrom: {
      sql: `effective_from`,
      type: `time`,
      title: `Effective From`,
      description: `Start date for which the budget version is effective.`
    },
    effectiveTo: {
      sql: `effective_to`,
      type: `time`,
      title: `Effective To`,
      description: `End date for which the budget version is effective.`
    },
    description: {
      sql: `description`,
      type: `string`,
      title: `Description`,
      description: `Notes describing the scope of the budget version.`
    }
  },

  segments: {
    activeVersions: {
      sql: `${CUBE}.status = 'Active'`
    }
  }
});
