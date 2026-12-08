// Forecast Cube Schema for CFO Dashboard
// Open-source Cube.js schema replacing icCube Forecast cube

cube(`Forecast`, {
  title: `Forecast`,
  description: `Rolling financial forecast cube containing projected gross/ceded/net premiums, claims, expenses, profit, investment income, taxes, net income, and forecast ratios.`,
  sql: `SELECT * FROM public.fact_forecast`,

  joins: {
    BusinessLine: {
      sql: `${CUBE}.business_line_key = ${BusinessLine}.bl_id`,
      relationship: `manyToOne`
    },
    Country: {
      sql: `${CUBE}.country_key = ${Country}.country_id`,
      relationship: `manyToOne`
    },
    Customer: {
      sql: `${CUBE}.customer_key = ${Customer}.customer_id`,
      relationship: `manyToOne`
    },
    Policy: {
      sql: `${CUBE}.policy_key = ${Policy}.policy_id`,
      relationship: `manyToOne`
    },
    Product: {
      sql: `${CUBE}.product_key = ${Product}.product_id`,
      relationship: `manyToOne`
    },
    Channel: {
      sql: `${CUBE}.channel_key = ${Channel}.channel_id`,
      relationship: `manyToOne`
    },
    Reinsurance: {
      sql: `${CUBE}.reinsurance_key = ${Reinsurance}.reinsurance_id`,
      relationship: `manyToOne`
    },
    Time: {
      sql: `${CUBE}.time_key = ${Time}.date_id`,
      relationship: `manyToOne`
    },
    Currency: {
      sql: `${CUBE}.currency_key = ${Currency}.currency_id`,
      relationship: `manyToOne`
    },
    Company: {
      sql: `${CUBE}.company_key = ${Company}.company_id`,
      relationship: `manyToOne`
    },
    AccountManager: {
      sql: `${CUBE}.account_manager_key = ${AccountManager}.am_id`,
      relationship: `manyToOne`
    },
    BusinessUnit: {
      sql: `${CUBE}.business_unit_key = ${BusinessUnit}.bu_id`,
      relationship: `manyToOne`
    },
    Office: {
      sql: `${CUBE}.office_key = ${Office}.office_id`,
      relationship: `manyToOne`
    },
    Entity: {
      sql: `${CUBE}.entity_key = ${Entity}.entity_id`,
      relationship: `manyToOne`
    },
    RevenueType: {
      sql: `${CUBE}.revenue_type_key = ${RevenueType}.revenue_type_id`,
      relationship: `manyToOne`
    },
    BusinessType: {
      sql: `${CUBE}.business_type_key = ${BusinessType}.business_type_id`,
      relationship: `manyToOne`
    },
    Specialty: {
      sql: `${CUBE}.specialty_key = ${Specialty}.specialty_id`,
      relationship: `manyToOne`
    },
    ProductSpecialty: {
      sql: `${CUBE}.product_specialty_key = ${ProductSpecialty}.ps_id`,
      relationship: `manyToOne`
    },
    MarketSpecialty: {
      sql: `${CUBE}.market_specialty_key = ${MarketSpecialty}.ms_id`,
      relationship: `manyToOne`
    },
    Segment: {
      sql: `${CUBE}.segment_key = ${Segment}.segment_id`,
      relationship: `manyToOne`
    },
    Frequency: {
      sql: `${CUBE}.frequency_key = ${Frequency}.frequency_id`,
      relationship: `manyToOne`
    },
    AllocationDate: {
      sql: `${CUBE}.allocation_date_key = ${AllocationDate}.alloc_date_id`,
      relationship: `manyToOne`
    },
    ForecastVersion: {
      sql: `${CUBE}.forecast_version_key = ${ForecastVersion}.version_id`,
      relationship: `manyToOne`
    },
    ForecastReference: {
      sql: `${CUBE}.forecast_reference_key = ${ForecastReference}.ref_id`,
      relationship: `manyToOne`
    }
  },

  measures: {
    forecastPremium: {
      sql: `forecast_premium`,
      type: `sum`,
      format: `currency`,
      title: `Forecast Premium`,
      description: `Forecasted gross earned/written insurance premium.`
    },
    forecastClaims: {
      sql: `forecast_claims`,
      type: `sum`,
      format: `currency`,
      title: `Forecast Claims`,
      description: `Forecasted gross incurred insurance claims.`
    },
    forecastExpenses: {
      sql: `forecast_expenses`,
      type: `sum`,
      format: `currency`,
      title: `Forecast Expenses`,
      description: `Forecasted underwriting and administrative operating expenses.`
    },
    forecastProfit: {
      sql: `forecast_profit`,
      type: `sum`,
      format: `currency`,
      title: `Forecast Profit`,
      description: `Forecasted gross underwriting profit.`
    },
    forecastCededPremium: {
      sql: `forecast_ceded_premium`,
      type: `sum`,
      format: `currency`,
      title: `Forecast Ceded Premium`,
      description: `Forecasted premium ceded to reinsurers.`
    },
    forecastNetPremium: {
      sql: `forecast_net_premium`,
      type: `sum`,
      format: `currency`,
      title: `Forecast Net Earned Premium`,
      description: `Forecasted net earned premium retained after reinsurance cessions.`
    },
    forecastCededClaims: {
      sql: `forecast_ceded_claims`,
      type: `sum`,
      format: `currency`,
      title: `Forecast Reinsurance Recoveries`,
      description: `Forecasted claims recoveries from reinsurance treaties.`
    },
    forecastNetClaims: {
      sql: `forecast_net_claims`,
      type: `sum`,
      format: `currency`,
      title: `Forecast Net Claims`,
      description: `Forecasted net incurred claims after reinsurance recoveries.`
    },
    forecastInvestmentIncome: {
      sql: `forecast_investment_income`,
      type: `sum`,
      format: `currency`,
      title: `Forecast Investment Income`,
      description: `Forecasted investment return on insurance assets.`
    },
    forecastTaxExpense: {
      sql: `forecast_tax_expense`,
      type: `sum`,
      format: `currency`,
      title: `Forecast Tax Expense`,
      description: `Forecasted corporate income tax expense.`
    },
    forecastNetIncome: {
      sql: `forecast_net_income`,
      type: `sum`,
      format: `currency`,
      title: `Forecast Net Income`,
      description: `Forecasted bottom-line net income.`
    },

    // Calculated Measures
    forecastLossRatio: {
      title: `Forecast Loss Ratio`,
      description: `Forecasted gross loss ratio computed as Forecast Claims divided by Forecast Premium.`,
      type: `number`,
      format: `percent`,
      sql: `${forecastClaims} / NULLIF(${forecastPremium}, 0)`
    },
    forecastExpenseRatio: {
      title: `Forecast Expense Ratio`,
      description: `Forecasted expense ratio computed as Forecast Expenses divided by Forecast Premium.`,
      type: `number`,
      format: `percent`,
      sql: `${forecastExpenses} / NULLIF(${forecastPremium}, 0)`
    },
    forecastCombinedRatio: {
      title: `Forecast Combined Ratio`,
      description: `Forecasted combined ratio computed as (Forecast Claims + Forecast Expenses) divided by Forecast Premium.`,
      type: `number`,
      format: `percent`,
      sql: `(${forecastClaims} + ${forecastExpenses}) / NULLIF(${forecastPremium}, 0)`
    },
    forecastProfitMargin: {
      title: `Forecast Profit Margin`,
      description: `Forecasted underwriting profit margin computed as Forecast Profit divided by Forecast Premium.`,
      type: `number`,
      format: `percent`,
      sql: `${forecastProfit} / NULLIF(${forecastPremium}, 0)`
    },
    forecastNetLossRatio: {
      title: `Forecast Net Loss Ratio`,
      description: `Forecasted net loss ratio after reinsurance computed as Forecast Net Claims divided by Forecast Net Earned Premium.`,
      type: `number`,
      format: `percent`,
      sql: `${forecastNetClaims} / NULLIF(${forecastNetPremium}, 0)`
    },
    forecastNetCombinedRatio: {
      title: `Forecast Net Combined Ratio`,
      description: `Forecasted net combined ratio computed as (Forecast Net Claims + Forecast Expenses) divided by Forecast Net Earned Premium.`,
      type: `number`,
      format: `percent`,
      sql: `(${forecastNetClaims} + ${forecastExpenses}) / NULLIF(${forecastNetPremium}, 0)`
    },
    forecastNetProfitMargin: {
      title: `Forecast Net Profit Margin`,
      description: `Forecasted net profit margin computed as Forecast Net Income divided by Forecast Net Earned Premium.`,
      type: `number`,
      format: `percent`,
      sql: `${forecastNetIncome} / NULLIF(${forecastNetPremium}, 0)`
    },
    forecastCessionRatio: {
      title: `Forecast Cession Ratio`,
      description: `Share of forecasted gross premium ceded to reinsurers (Forecast Ceded Premium / Forecast Premium).`,
      type: `number`,
      format: `percent`,
      sql: `${forecastCededPremium} / NULLIF(${forecastPremium}, 0)`
    },
    forecastEffectiveTaxRate: {
      title: `Forecast Effective Tax Rate`,
      description: `Forecasted effective tax rate relative to pre-tax income.`,
      type: `number`,
      format: `percent`,
      sql: `${forecastTaxExpense} / NULLIF(${forecastNetIncome} + ${forecastTaxExpense}, 0)`
    },

    // Enterprise Forecast Comparison Measures
    amount: {
      sql: `amount`,
      type: `sum`,
      format: `currency`,
      title: `Base Amount`,
      description: `Base forecast amount.`
    },
    lastRecord: {
      sql: `last_record`,
      type: `sum`,
      format: `currency`,
      title: `Last Record`,
      description: `Last recorded forecast value.`
    },
    forecast: {
      sql: `forecast`,
      type: `sum`,
      format: `currency`,
      title: `Forecast Total`,
      description: `Current rolling forecast total amount.`
    },
    totalBudget: {
      sql: `total_budget`,
      type: `sum`,
      format: `currency`,
      title: `Total Budget Baseline`,
      description: `Approved total budget linked from the Budget cube for variance comparison.`
    },
    budgetVariance: {
      sql: `budget_variance`,
      type: `sum`,
      format: `currency`,
      title: `Forecast vs Budget Variance`,
      description: `Difference between rolling Forecast and Total Budget (Forecast - Total Budget).`
    },

    // Count
    recordCount: {
      type: `count`,
      title: `Record Count`,
      description: `Total number of fact_forecast rows matching the query.`
    }
  },

  dimensions: {
    forecastKey: {
      sql: `forecast_key`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Forecast Key`,
      description: `Surrogate primary key for forecast fact records.`
    },
    fiscalYear: {
      sql: `${CUBE}.fiscal_year`,
      type: `number`,
      title: `Fiscal Year`,
      description: `Fiscal year number for the forecast entry.`
    },
    fiscalQuarter: {
      sql: `${CUBE}.fiscal_quarter`,
      type: `number`,
      title: `Fiscal Quarter`,
      description: `Fiscal quarter number (1-4) for the forecast entry.`
    },
    forecastVersion: {
      sql: `forecast_version`,
      type: `string`,
      title: `Forecast Version`,
      description: `Version identifier of the rolling forecast cycle.`
    },
    batchId: {
      sql: `batch_id`,
      type: `string`,
      title: `Batch ID`,
      description: `ETL batch identifier for the forecast load.`
    },
    sourceSystem: {
      sql: `source_system`,
      type: `string`,
      title: `Source System`,
      description: `Originating system for the forecast record (e.g., FORECAST_SYSTEM).`
    },
    loadType: {
      sql: `load_type`,
      type: `string`,
      title: `Load Type`,
      description: `ETL load mode (FULL or INCREMENTAL).`
    },
    createdAt: {
      sql: `${CUBE}.created_at`,
      type: `time`,
      title: `Created At`,
      description: `Timestamp when the forecast row was inserted.`
    },
    updatedAt: {
      sql: `${CUBE}.updated_at`,
      type: `time`,
      title: `Updated At`,
      description: `Timestamp when the forecast row was last updated.`
    }
  }
});
