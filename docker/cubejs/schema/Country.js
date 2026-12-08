// Country Dimension Cube for CFO Dashboard

cube(`Country`, {
  title: `Country & Region`,
  description: `Geographic dimension covering countries, regions (North America, Europe), sub-regions, and local base currencies.`,
  sql: `SELECT * FROM public.dim_country`,

  dimensions: {
    countryKey: {
      sql: `country_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Country Key`,
      description: `Surrogate primary key identifying the country.`
    },
    countryName: {
      sql: `country_name`,
      type: `string`,
      title: `Country`,
      description: `Full country name (e.g., United States of America, Germany, United Kingdom, France).`
    },
    countryCode: {
      sql: `country_code`,
      type: `string`,
      title: `Country Code`,
      description: `ISO country code.`
    },
    region: {
      sql: `region`,
      type: `string`,
      title: `Region`,
      description: `Geographic macro-region (e.g., North America, Europe).`
    },
    subRegion: {
      sql: `sub_region`,
      type: `string`,
      title: `Sub Region`,
      description: `Geographic sub-region within the macro-region.`
    },
    baseCurrency: {
      sql: `currency_code`,
      type: `string`,
      title: `Base Currency`,
      description: `ISO 4217 currency code used in the country.`
    },
    currencySymbol: {
      sql: `currency_symbol`,
      type: `string`,
      title: `Currency Symbol`,
      description: `Display symbol for the country's local currency.`
    }
  }
});
