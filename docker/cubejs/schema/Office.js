// Office Dimension Cube for CFO Dashboard

cube(`Office`, {
  title: `Office Location`,
  description: `Underwriting and service office locations across North America and Europe (head offices, branches, service centers).`,
  sql: `SELECT * FROM public.dim_office`,

  measures: {
    recordCount: {
      type: `count`,
      title: `Office Count`,
      description: `Number of office locations.`
    }
  },

  dimensions: {
    officeKey: {
      sql: `office_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Office Key`,
      description: `Surrogate primary key identifying the office.`
    },
    officeCode: {
      sql: `office_code`,
      type: `string`,
      title: `Office Code`,
      description: `Short code identifying the office (e.g., US-NYC-HQ, GB-LON-HQ).`
    },
    officeName: {
      sql: `office_name`,
      type: `string`,
      title: `Office`,
      description: `Display name of the office location.`
    },
    city: {
      sql: `city`,
      type: `string`,
      title: `City`,
      description: `City where the office operates.`
    },
    stateProvince: {
      sql: `state_province`,
      type: `string`,
      title: `State / Province`,
      description: `State or province where the office is located.`
    },
    officeType: {
      sql: `office_type`,
      type: `string`,
      title: `Office Type`,
      description: `Facility classification (Head Office, Branch, Service Center).`
    },
    timezone: {
      sql: `timezone`,
      type: `string`,
      title: `Timezone`,
      description: `IANA timezone of the office.`
    }
  }
});
