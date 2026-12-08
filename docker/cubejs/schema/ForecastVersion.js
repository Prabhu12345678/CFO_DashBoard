// Forecast Version Dimension Cube for CFO Dashboard

cube(`ForecastVersion`, {
  title: `Forecast Version`,
  description: `Rolling monthly/quarterly forecast version metadata including forecast cycle month, fiscal year, version type, and status.`,
  sql: `SELECT * FROM public.dim_forecast_version`,

  measures: {
    recordCount: {
      type: `count`,
      title: `Forecast Version Count`,
      description: `Number of forecast version records matching the query.`
    }
  },

  dimensions: {
    versionKey: {
      sql: `version_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Forecast Version Key`,
      description: `Surrogate primary key identifying the forecast version.`
    },
    versionCode: {
      sql: `version_code`,
      type: `string`,
      title: `Version Code`,
      description: `Unique code identifying the forecast cycle (e.g., FCST-2024-M06).`
    },
    versionName: {
      sql: `version_name`,
      type: `string`,
      title: `Version Name`,
      description: `Descriptive display name of the forecast version.`
    },
    fiscalYear: {
      sql: `${CUBE}.fiscal_year`,
      type: `number`,
      title: `Fiscal Year`,
      description: `Fiscal year covered by the forecast version.`
    },
    forecastMonth: {
      sql: `forecast_month`,
      type: `number`,
      title: `Forecast Month`,
      description: `Calendar/cycle month (1-12) in which the re-forecast was issued.`
    },
    versionType: {
      sql: `version_type`,
      type: `string`,
      title: `Version Type`,
      description: `Forecast cadence type (e.g., Monthly Re-forecast, Quarterly Re-forecast, Year-End).`
    },
    status: {
      sql: `status`,
      type: `string`,
      title: `Status`,
      description: `Current status of the forecast version (e.g., Active, Archived).`
    },
    approvedDate: {
      sql: `approved_date`,
      type: `time`,
      title: `Approved Date`,
      description: `Date when the forecast version was approved.`
    },
    effectiveFrom: {
      sql: `effective_from`,
      type: `time`,
      title: `Effective From`,
      description: `Start date for which the forecast version applies.`
    },
    effectiveTo: {
      sql: `effective_to`,
      type: `time`,
      title: `Effective To`,
      description: `End date for which the forecast version applies.`
    },
    description: {
      sql: `description`,
      type: `string`,
      title: `Description`,
      description: `Notes describing assumptions for the forecast version.`
    }
  },

  segments: {
    activeVersions: {
      sql: `${CUBE}.status = 'Active'`
    }
  }
});
