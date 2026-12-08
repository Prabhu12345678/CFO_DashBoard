// Company Dimension Cube for CFO Dashboard

cube(`Company`, {
  title: `Company & Legal Entity`,
  description: `Operating insurance and reinsurance legal entities across USA and Europe, including regulatory bodies and company classification.`,
  sql: `SELECT * FROM public.dim_company`,

  measures: {
    recordCount: {
      type: `count`,
      title: `Company Count`,
      description: `Number of operating companies.`
    }
  },

  dimensions: {
    companyKey: {
      sql: `company_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Company Key`,
      description: `Surrogate primary key identifying the company.`
    },
    companyCode: {
      sql: `company_code`,
      type: `string`,
      title: `Company Code`,
      description: `Unique business code identifying the company (e.g., INS-US-001).`
    },
    companyName: {
      sql: `company_name`,
      type: `string`,
      title: `Company`,
      description: `Display name of the insurance or reinsurance company.`
    },
    legalEntity: {
      sql: `legal_entity`,
      type: `string`,
      title: `Legal Entity`,
      description: `Registered legal entity name.`
    },
    companyType: {
      sql: `company_type`,
      type: `string`,
      title: `Company Type`,
      description: `Entity role (Insurance, Reinsurance, Broker).`
    },
    regulatoryBody: {
      sql: `regulatory_body`,
      type: `string`,
      title: `Regulatory Body`,
      description: `Governing financial regulator (e.g., NAIC, FCA/PRA, BaFin, ACPR, EIOPA).`
    }
  }
});
