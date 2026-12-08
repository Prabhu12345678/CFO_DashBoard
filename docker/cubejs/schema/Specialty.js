// Specialty Dimension Cube for CFO Dashboard

cube(`Specialty`, {
  title: `Underwriting Specialty`,
  description: `Granular insurance underwriting specialties beneath Health, Motor & Fleet, and Travel lines.`,
  sql: `SELECT * FROM public.dim_specialty`,

  measures: {
    recordCount: {
      type: `count`,
      title: `Specialty Count`,
      description: `Number of underwriting specialties.`
    }
  },

  dimensions: {
    specialtyKey: {
      sql: `specialty_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Specialty Key`,
      description: `Surrogate primary key identifying the specialty.`
    },
    specialtyCode: {
      sql: `specialty_code`,
      type: `string`,
      title: `Specialty Code`,
      description: `Unique code identifying the underwriting specialty.`
    },
    specialtyName: {
      sql: `specialty_name`,
      type: `string`,
      title: `Specialty`,
      description: `Name of the underwriting specialty (e.g., Group Health, Fleet, Business Travel).`
    },
    description: {
      sql: `description`,
      type: `string`,
      title: `Description`,
      description: `Description of coverages included in the specialty.`
    }
  }
});
