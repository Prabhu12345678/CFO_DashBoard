// Currency Dimension Cube for CFO Dashboard

cube(`Currency`, {
  title: `Currency`,
  description: `Currency reference dimension containing ISO currency codes, names, symbols, and base reporting currency indicator.`,
  sql: `SELECT * FROM public.dim_currency`,

  dimensions: {
    currencyKey: {
      sql: `currency_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Currency Key`,
      description: `Surrogate primary key identifying the currency.`
    },
    currencyCode: {
      sql: `currency_code`,
      type: `string`,
      title: `Currency Code`,
      description: `Three-letter ISO 4217 currency code (e.g., USD, EUR, GBP, CHF).`
    },
    currencyName: {
      sql: `currency_name`,
      type: `string`,
      title: `Currency Name`,
      description: `Full descriptive name of the currency.`
    },
    symbol: {
      sql: `symbol`,
      type: `string`,
      title: `Symbol`,
      description: `Currency display symbol (e.g., $, €, £).`
    },
    isBase: {
      sql: `is_base`,
      type: `boolean`,
      title: `Is Base Currency`,
      description: `Boolean flag indicating whether this is the consolidated base reporting currency (USD).`
    }
  }
});
