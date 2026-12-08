// Variance Cube Schema for CFO Dashboard
// Open-source Cube.js schema replacing icCube Variance cube
// Main analysis cube with Actual vs Budget vs Forecast + Variance Bridge

cube(`Variance`, {
  title: `Portfolio Variance & P&L`,
  description: `Primary insurance financial performance cube comparing Actual, Budget, and Forecast across full P&L (gross/ceded/net premium, claims, expenses, investment income, taxes, net income), ratios, forecast accuracy, and 5-part variance bridge (price, volume, mix, FX, other).`,
  sql: `SELECT * FROM public.fact_variance`,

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
    ClosePeriod: {
      sql: `${CUBE}.close_period_key = ${ClosePeriod}.period_id`,
      relationship: `manyToOne`
    },
    Adjustment: {
      sql: `${CUBE}.adjustment_key = ${Adjustment}.adjustment_id`,
      relationship: `manyToOne`
    },
    VarianceReference: {
      sql: `${CUBE}.variance_reference_key = ${VarianceReference}.ref_id`,
      relationship: `manyToOne`
    },
    Settled: {
      sql: `${CUBE}.settled_key = ${Settled}.settled_id`,
      relationship: `manyToOne`
    },
    ActiveClose: {
      sql: `${CUBE}.active_close_key = ${ActiveClose}.active_close_id`,
      relationship: `manyToOne`
    }
  },

  measures: {
    // Actual Measures
    actualPremium: {
      sql: `actual_premium`,
      type: `sum`,
      format: `currency`,
      title: `Actual Premium`,
      description: `Actual gross written/earned insurance premium in base reporting currency.`
    },
    actualClaims: {
      sql: `actual_claims`,
      type: `sum`,
      format: `currency`,
      title: `Actual Claims`,
      description: `Actual gross incurred insurance claims.`
    },
    actualExpenses: {
      sql: `actual_expenses`,
      type: `sum`,
      format: `currency`,
      title: `Actual Expenses`,
      description: `Actual underwriting, commission, and administrative operating expenses.`
    },
    actualProfit: {
      sql: `actual_profit`,
      type: `sum`,
      format: `currency`,
      title: `Actual Profit`,
      description: `Actual gross underwriting profit (actual premium minus actual claims and expenses).`
    },
    actualCededPremium: {
      sql: `actual_ceded_premium`,
      type: `sum`,
      format: `currency`,
      title: `Actual Ceded Premium`,
      description: `Actual gross premium ceded to external reinsurance partners.`
    },
    actualNetPremium: {
      sql: `actual_net_premium`,
      type: `sum`,
      format: `currency`,
      title: `Actual Net Earned Premium`,
      description: `Actual net earned premium retained after reinsurance cessions.`
    },
    actualCededClaims: {
      sql: `actual_ceded_claims`,
      type: `sum`,
      format: `currency`,
      title: `Actual Reinsurance Recoveries`,
      description: `Actual claims recoveries collected or due from reinsurance treaties.`
    },
    actualNetClaims: {
      sql: `actual_net_claims`,
      type: `sum`,
      format: `currency`,
      title: `Actual Net Claims`,
      description: `Actual net incurred claims retained after reinsurance recoveries.`
    },
    actualInvestmentIncome: {
      sql: `actual_investment_income`,
      type: `sum`,
      format: `currency`,
      title: `Actual Investment Income`,
      description: `Actual investment income earned on float and reserves.`
    },
    actualTaxExpense: {
      sql: `actual_tax_expense`,
      type: `sum`,
      format: `currency`,
      title: `Actual Tax Expense`,
      description: `Actual corporate income tax expense.`
    },
    actualNetIncome: {
      sql: `actual_net_income`,
      type: `sum`,
      format: `currency`,
      title: `Actual Net Income`,
      description: `Actual bottom-line net income after reinsurance, investment income, and corporate tax.`
    },

    // Budget Measures
    budgetPremium: {
      sql: `budget_premium`,
      type: `sum`,
      format: `currency`,
      title: `Budget Premium`,
      description: `Budgeted gross earned/written insurance premium.`
    },
    budgetClaims: {
      sql: `budget_claims`,
      type: `sum`,
      format: `currency`,
      title: `Budget Claims`,
      description: `Budgeted gross incurred insurance claims.`
    },
    budgetExpenses: {
      sql: `budget_expenses`,
      type: `sum`,
      format: `currency`,
      title: `Budget Expenses`,
      description: `Budgeted operating and underwriting expenses.`
    },
    budgetProfit: {
      sql: `budget_profit`,
      type: `sum`,
      format: `currency`,
      title: `Budget Profit`,
      description: `Budgeted gross underwriting profit.`
    },
    budgetCededPremium: {
      sql: `budget_ceded_premium`,
      type: `sum`,
      format: `currency`,
      title: `Budget Ceded Premium`,
      description: `Budgeted premium ceded to reinsurers.`
    },
    budgetNetPremium: {
      sql: `budget_net_premium`,
      type: `sum`,
      format: `currency`,
      title: `Budget Net Earned Premium`,
      description: `Budgeted net earned premium retained after cessions.`
    },
    budgetCededClaims: {
      sql: `budget_ceded_claims`,
      type: `sum`,
      format: `currency`,
      title: `Budget Reinsurance Recoveries`,
      description: `Budgeted reinsurance claims recoveries.`
    },
    budgetNetClaims: {
      sql: `budget_net_claims`,
      type: `sum`,
      format: `currency`,
      title: `Budget Net Claims`,
      description: `Budgeted net claims after reinsurance recoveries.`
    },
    budgetInvestmentIncome: {
      sql: `budget_investment_income`,
      type: `sum`,
      format: `currency`,
      title: `Budget Investment Income`,
      description: `Budgeted investment income.`
    },
    budgetTaxExpense: {
      sql: `budget_tax_expense`,
      type: `sum`,
      format: `currency`,
      title: `Budget Tax Expense`,
      description: `Budgeted corporate tax expense.`
    },
    budgetNetIncome: {
      sql: `budget_net_income`,
      type: `sum`,
      format: `currency`,
      title: `Budget Net Income`,
      description: `Budgeted bottom-line net income.`
    },

    // Forecast Measures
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
      description: `Forecasted gross incurred claims.`
    },
    forecastExpenses: {
      sql: `forecast_expenses`,
      type: `sum`,
      format: `currency`,
      title: `Forecast Expenses`,
      description: `Forecasted underwriting and operating expenses.`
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
      description: `Forecasted net earned premium retained after cessions.`
    },
    forecastCededClaims: {
      sql: `forecast_ceded_claims`,
      type: `sum`,
      format: `currency`,
      title: `Forecast Reinsurance Recoveries`,
      description: `Forecasted claims recoveries from reinsurers.`
    },
    forecastNetClaims: {
      sql: `forecast_net_claims`,
      type: `sum`,
      format: `currency`,
      title: `Forecast Net Claims`,
      description: `Forecasted net claims retained after recoveries.`
    },
    forecastInvestmentIncome: {
      sql: `forecast_investment_income`,
      type: `sum`,
      format: `currency`,
      title: `Forecast Investment Income`,
      description: `Forecasted investment income.`
    },
    forecastTaxExpense: {
      sql: `forecast_tax_expense`,
      type: `sum`,
      format: `currency`,
      title: `Forecast Tax Expense`,
      description: `Forecasted corporate tax expense.`
    },
    forecastNetIncome: {
      sql: `forecast_net_income`,
      type: `sum`,
      format: `currency`,
      title: `Forecast Net Income`,
      description: `Forecasted bottom-line net income.`
    },

    // Budget Variance Measures
    budgetVarPremium: {
      sql: `budget_var_premium`,
      type: `sum`,
      format: `currency`,
      title: `Budget Variance Premium`,
      description: `Dollar variance between Actual Premium and Budget Premium (Actual minus Budget).`
    },
    budgetVarClaims: {
      sql: `budget_var_claims`,
      type: `sum`,
      format: `currency`,
      title: `Budget Variance Claims`,
      description: `Dollar variance between Actual Claims and Budget Claims.`
    },
    budgetVarExpenses: {
      sql: `budget_var_expenses`,
      type: `sum`,
      format: `currency`,
      title: `Budget Variance Expenses`,
      description: `Dollar variance between Actual Expenses and Budget Expenses.`
    },
    budgetVarProfit: {
      sql: `budget_var_profit`,
      type: `sum`,
      format: `currency`,
      title: `Budget Variance Profit`,
      description: `Dollar variance between Actual Profit and Budget Profit.`
    },
    budgetVarNetIncome: {
      sql: `budget_var_net_income`,
      type: `sum`,
      format: `currency`,
      title: `Budget Variance Net Income`,
      description: `Dollar variance between Actual Net Income and Budget Net Income.`
    },
    budgetVarPremiumPct: {
      sql: `(${budgetVarPremium} / NULLIF(${budgetPremium}, 0)) * 100`,
      type: `number`,
      title: `Budget Variance Premium %`,
      description: `Percentage variance of Actual Premium relative to Budget Premium.`
    },
    budgetVarClaimsPct: {
      sql: `(${budgetVarClaims} / NULLIF(${budgetClaims}, 0)) * 100`,
      type: `number`,
      title: `Budget Variance Claims %`,
      description: `Percentage variance of Actual Claims relative to Budget Claims.`
    },
    budgetVarExpensesPct: {
      sql: `(${budgetVarExpenses} / NULLIF(${budgetExpenses}, 0)) * 100`,
      type: `number`,
      title: `Budget Variance Expenses %`,
      description: `Percentage variance of Actual Expenses relative to Budget Expenses.`
    },
    budgetVarProfitPct: {
      sql: `(${budgetVarProfit} / NULLIF(${budgetProfit}, 0)) * 100`,
      type: `number`,
      title: `Budget Variance Profit %`,
      description: `Percentage variance of Actual Profit relative to Budget Profit.`
    },

    // Forecast Variance Measures
    forecastVarPremium: {
      sql: `forecast_var_premium`,
      type: `sum`,
      format: `currency`,
      title: `Forecast Variance Premium`,
      description: `Dollar variance between Actual Premium and Forecast Premium.`
    },
    forecastVarClaims: {
      sql: `forecast_var_claims`,
      type: `sum`,
      format: `currency`,
      title: `Forecast Variance Claims`,
      description: `Dollar variance between Actual Claims and Forecast Claims.`
    },
    forecastVarExpenses: {
      sql: `forecast_var_expenses`,
      type: `sum`,
      format: `currency`,
      title: `Forecast Variance Expenses`,
      description: `Dollar variance between Actual Expenses and Forecast Expenses.`
    },
    forecastVarProfit: {
      sql: `forecast_var_profit`,
      type: `sum`,
      format: `currency`,
      title: `Forecast Variance Profit`,
      description: `Dollar variance between Actual Profit and Forecast Profit.`
    },
    forecastVarNetIncome: {
      sql: `forecast_var_net_income`,
      type: `sum`,
      format: `currency`,
      title: `Forecast Variance Net Income`,
      description: `Dollar variance between Actual Net Income and Forecast Net Income.`
    },
    forecastVarPremiumPct: {
      sql: `(${forecastVarPremium} / NULLIF(${forecastPremium}, 0)) * 100`,
      type: `number`,
      title: `Forecast Variance Premium %`,
      description: `Percentage variance of Actual Premium relative to Forecast Premium.`
    },
    forecastVarClaimsPct: {
      sql: `(${forecastVarClaims} / NULLIF(${forecastClaims}, 0)) * 100`,
      type: `number`,
      title: `Forecast Variance Claims %`,
      description: `Percentage variance of Actual Claims relative to Forecast Claims.`
    },
    forecastVarExpensesPct: {
      sql: `(${forecastVarExpenses} / NULLIF(${forecastExpenses}, 0)) * 100`,
      type: `number`,
      title: `Forecast Variance Expenses %`,
      description: `Percentage variance of Actual Expenses relative to Forecast Expenses.`
    },
    forecastVarProfitPct: {
      sql: `(${forecastVarProfit} / NULLIF(${forecastProfit}, 0)) * 100`,
      type: `number`,
      title: `Forecast Variance Profit %`,
      description: `Percentage variance of Actual Profit relative to Forecast Profit.`
    },

    // Variance Bridge Measures (Premium components)
    priceVariance: {
      sql: `price_variance`,
      type: `sum`,
      format: `currency`,
      title: `Price Variance`,
      description: `Premium variance bridge component attributable to rate and pricing changes.`
    },
    volumeVariance: {
      sql: `volume_variance`,
      type: `sum`,
      format: `currency`,
      title: `Volume Variance`,
      description: `Premium variance bridge component attributable to policy count and exposure volume changes.`
    },
    mixVariance: {
      sql: `mix_variance`,
      type: `sum`,
      format: `currency`,
      title: `Mix Variance`,
      description: `Premium variance bridge component attributable to business line or product mix shifts.`
    },
    fxVariance: {
      sql: `fx_variance`,
      type: `sum`,
      format: `currency`,
      title: `FX Variance`,
      description: `Premium variance bridge component attributable to foreign currency exchange rate movements.`
    },
    otherVariance: {
      sql: `other_variance`,
      type: `sum`,
      format: `currency`,
      title: `Other Variance`,
      description: `Residual premium variance bridge component not explained by price, volume, mix, or FX.`
    },

    // Calculated Ratio Measures - Actual
    actualLossRatio: {
      title: `Actual Loss Ratio`,
      description: `Actual gross loss ratio computed as Actual Claims divided by Actual Premium (decimal ratio, e.g., 0.65 = 65%).`,
      type: `number`,
      format: `percent`,
      sql: `${actualClaims} / NULLIF(${actualPremium}, 0)`
    },
    actualExpenseRatio: {
      title: `Actual Expense Ratio`,
      description: `Actual expense ratio computed as Actual Expenses divided by Actual Premium.`,
      type: `number`,
      format: `percent`,
      sql: `${actualExpenses} / NULLIF(${actualPremium}, 0)`
    },
    actualCombinedRatio: {
      title: `Actual Combined Ratio`,
      description: `Actual gross combined ratio computed as (Actual Claims + Actual Expenses) divided by Actual Premium.`,
      type: `number`,
      format: `percent`,
      sql: `(${actualClaims} + ${actualExpenses}) / NULLIF(${actualPremium}, 0)`
    },
    actualProfitMargin: {
      title: `Actual Profit Margin`,
      description: `Actual gross underwriting profit margin computed as Actual Profit divided by Actual Premium.`,
      type: `number`,
      format: `percent`,
      sql: `${actualProfit} / NULLIF(${actualPremium}, 0)`
    },
    actualNetLossRatio: {
      title: `Actual Net Loss Ratio`,
      description: `Actual net loss ratio after reinsurance computed as Actual Net Claims divided by Actual Net Earned Premium.`,
      type: `number`,
      format: `percent`,
      sql: `${actualNetClaims} / NULLIF(${actualNetPremium}, 0)`
    },
    actualNetCombinedRatio: {
      title: `Actual Net Combined Ratio`,
      description: `Actual net combined ratio after reinsurance computed as (Actual Net Claims + Actual Expenses) divided by Actual Net Earned Premium.`,
      type: `number`,
      format: `percent`,
      sql: `(${actualNetClaims} + ${actualExpenses}) / NULLIF(${actualNetPremium}, 0)`
    },
    actualNetProfitMargin: {
      title: `Actual Net Profit Margin`,
      description: `Actual net profit margin computed as Actual Net Income divided by Actual Net Earned Premium.`,
      type: `number`,
      format: `percent`,
      sql: `${actualNetIncome} / NULLIF(${actualNetPremium}, 0)`
    },

    // Calculated Ratio Measures - Budget
    budgetLossRatio: {
      title: `Budget Loss Ratio`,
      description: `Budgeted gross loss ratio computed as Budget Claims divided by Budget Premium.`,
      type: `number`,
      format: `percent`,
      sql: `${budgetClaims} / NULLIF(${budgetPremium}, 0)`
    },
    budgetExpenseRatio: {
      title: `Budget Expense Ratio`,
      description: `Budgeted expense ratio computed as Budget Expenses divided by Budget Premium.`,
      type: `number`,
      format: `percent`,
      sql: `${budgetExpenses} / NULLIF(${budgetPremium}, 0)`
    },
    budgetCombinedRatio: {
      title: `Budget Combined Ratio`,
      description: `Budgeted combined ratio computed as (Budget Claims + Budget Expenses) divided by Budget Premium.`,
      type: `number`,
      format: `percent`,
      sql: `(${budgetClaims} + ${budgetExpenses}) / NULLIF(${budgetPremium}, 0)`
    },
    budgetProfitMargin: {
      title: `Budget Profit Margin`,
      description: `Budgeted underwriting profit margin computed as Budget Profit divided by Budget Premium.`,
      type: `number`,
      format: `percent`,
      sql: `${budgetProfit} / NULLIF(${budgetPremium}, 0)`
    },

    // Calculated Ratio Measures - Forecast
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

    // Variance Analysis Totals & Bridge
    totalBudgetVariance: {
      title: `Total Budget Variance`,
      description: `Combined sum of premium, claims, and expenses budget variances.`,
      type: `number`,
      format: `currency`,
      sql: `${budgetVarPremium} + ${budgetVarClaims} + ${budgetVarExpenses}`
    },
    totalForecastVariance: {
      title: `Total Forecast Variance`,
      description: `Combined sum of premium, claims, and expenses forecast variances.`,
      type: `number`,
      format: `currency`,
      sql: `${forecastVarPremium} + ${forecastVarClaims} + ${forecastVarExpenses}`
    },
    varianceBridgeTotal: {
      title: `Variance Bridge Total`,
      description: `Sum of all five premium variance bridge components (price + volume + mix + FX + other).`,
      type: `number`,
      format: `currency`,
      sql: `${priceVariance} + ${volumeVariance} + ${mixVariance} + ${fxVariance} + ${otherVariance}`
    },
    fullVarianceBridgePremium: {
      title: `Full Variance Bridge Premium`,
      description: `Total decomposed premium variance bridge across price, volume, mix, FX, and other drivers.`,
      type: `number`,
      format: `currency`,
      sql: `${priceVariance} + ${volumeVariance} + ${mixVariance} + ${fxVariance} + ${otherVariance}`
    },

    // Forecast Accuracy (%)
    forecastAccuracyPremium: {
      title: `Forecast Accuracy Premium`,
      description: `Percentage accuracy of the premium forecast relative to actual premium (0-100%).`,
      type: `number`,
      sql: `(1 - ABS(${forecastVarPremium}) / NULLIF(${actualPremium}, 0)) * 100`
    },
    forecastAccuracyClaims: {
      title: `Forecast Accuracy Claims`,
      description: `Percentage accuracy of the claims forecast relative to actual claims (0-100%).`,
      type: `number`,
      sql: `(1 - ABS(${forecastVarClaims}) / NULLIF(${actualClaims}, 0)) * 100`
    },
    forecastAccuracyExpenses: {
      title: `Forecast Accuracy Expenses`,
      description: `Percentage accuracy of the expense forecast relative to actual expenses (0-100%).`,
      type: `number`,
      sql: `(1 - ABS(${forecastVarExpenses}) / NULLIF(${actualExpenses}, 0)) * 100`
    },
    forecastAccuracyProfit: {
      title: `Forecast Accuracy Profit`,
      description: `Percentage accuracy of the underwriting profit forecast relative to actual profit (0-100%).`,
      type: `number`,
      sql: `(1 - ABS(${forecastVarProfit}) / NULLIF(ABS(${actualProfit}), 0)) * 100`
    },
    forecastAccuracyNetIncome: {
      title: `Forecast Accuracy Net Income`,
      description: `Percentage accuracy of the net income forecast relative to actual net income (0-100%).`,
      type: `number`,
      sql: `(1 - ABS(${forecastVarNetIncome}) / NULLIF(ABS(${actualNetIncome}), 0)) * 100`
    },

    // Ceded, Net, Investment & Tax Variance Measures
    budgetVarCededPremium: {
      title: `Budget Variance Ceded Premium`,
      description: `Dollar variance between Actual Ceded Premium and Budget Ceded Premium.`,
      type: `number`,
      format: `currency`,
      sql: `${actualCededPremium} - ${budgetCededPremium}`
    },
    budgetVarNetPremium: {
      title: `Budget Variance Net Premium`,
      description: `Dollar variance between Actual Net Earned Premium and Budget Net Earned Premium.`,
      type: `number`,
      format: `currency`,
      sql: `${actualNetPremium} - ${budgetNetPremium}`
    },
    budgetVarCededClaims: {
      title: `Budget Variance Reinsurance Recoveries`,
      description: `Dollar variance between Actual and Budget Reinsurance Recoveries.`,
      type: `number`,
      format: `currency`,
      sql: `${actualCededClaims} - ${budgetCededClaims}`
    },
    budgetVarNetClaims: {
      title: `Budget Variance Net Claims`,
      description: `Dollar variance between Actual Net Claims and Budget Net Claims.`,
      type: `number`,
      format: `currency`,
      sql: `${actualNetClaims} - ${budgetNetClaims}`
    },
    budgetVarInvestmentIncome: {
      title: `Budget Variance Investment Income`,
      description: `Dollar variance between Actual and Budget Investment Income.`,
      type: `number`,
      format: `currency`,
      sql: `${actualInvestmentIncome} - ${budgetInvestmentIncome}`
    },
    budgetVarTaxExpense: {
      title: `Budget Variance Tax Expense`,
      description: `Dollar variance between Actual and Budget Tax Expense.`,
      type: `number`,
      format: `currency`,
      sql: `${actualTaxExpense} - ${budgetTaxExpense}`
    },
    budgetVarNetIncomePct: {
      title: `Budget Variance Net Income %`,
      description: `Percentage variance of Actual Net Income relative to Budget Net Income.`,
      type: `number`,
      sql: `(${budgetVarNetIncome} / NULLIF(ABS(${budgetNetIncome}), 0)) * 100`
    },
    forecastVarCededPremium: {
      title: `Forecast Variance Ceded Premium`,
      description: `Dollar variance between Actual Ceded Premium and Forecast Ceded Premium.`,
      type: `number`,
      format: `currency`,
      sql: `${actualCededPremium} - ${forecastCededPremium}`
    },
    forecastVarNetPremium: {
      title: `Forecast Variance Net Premium`,
      description: `Dollar variance between Actual Net Earned Premium and Forecast Net Earned Premium.`,
      type: `number`,
      format: `currency`,
      sql: `${actualNetPremium} - ${forecastNetPremium}`
    },
    forecastVarCededClaims: {
      title: `Forecast Variance Reinsurance Recoveries`,
      description: `Dollar variance between Actual and Forecast Reinsurance Recoveries.`,
      type: `number`,
      format: `currency`,
      sql: `${actualCededClaims} - ${forecastCededClaims}`
    },
    forecastVarNetClaims: {
      title: `Forecast Variance Net Claims`,
      description: `Dollar variance between Actual Net Claims and Forecast Net Claims.`,
      type: `number`,
      format: `currency`,
      sql: `${actualNetClaims} - ${forecastNetClaims}`
    },
    forecastVarInvestmentIncome: {
      title: `Forecast Variance Investment Income`,
      description: `Dollar variance between Actual and Forecast Investment Income.`,
      type: `number`,
      format: `currency`,
      sql: `${actualInvestmentIncome} - ${forecastInvestmentIncome}`
    },
    forecastVarTaxExpense: {
      title: `Forecast Variance Tax Expense`,
      description: `Dollar variance between Actual and Forecast Tax Expense.`,
      type: `number`,
      format: `currency`,
      sql: `${actualTaxExpense} - ${forecastTaxExpense}`
    },
    forecastVarNetIncomePct: {
      title: `Forecast Variance Net Income %`,
      description: `Percentage variance of Actual Net Income relative to Forecast Net Income.`,
      type: `number`,
      sql: `(${forecastVarNetIncome} / NULLIF(ABS(${forecastNetIncome}), 0)) * 100`
    },

    // Realization % & Reinsurance / Net Ratios
    pctRealVsBudget: {
      title: `% Realized vs Budget`,
      description: `Actual Premium attainment percentage relative to Budget Premium ((Actual / Budget) * 100).`,
      type: `number`,
      sql: `(${actualPremium} / NULLIF(${budgetPremium}, 0)) * 100`
    },
    pctRealVsForecast: {
      title: `% Realized vs Forecast`,
      description: `Actual Premium attainment percentage relative to Forecast Premium ((Actual / Forecast) * 100).`,
      type: `number`,
      sql: `(${actualPremium} / NULLIF(${forecastPremium}, 0)) * 100`
    },
    actualCessionRatio: {
      title: `Actual Cession Ratio`,
      description: `Share of actual gross premium ceded to reinsurers.`,
      type: `number`,
      format: `percent`,
      sql: `${actualCededPremium} / NULLIF(${actualPremium}, 0)`
    },
    actualReinsuranceRecoveryRatio: {
      title: `Actual Reinsurance Recovery Ratio`,
      description: `Share of gross incurred claims recovered from reinsurers.`,
      type: `number`,
      format: `percent`,
      sql: `${actualCededClaims} / NULLIF(${actualClaims}, 0)`
    },
    actualEffectiveTaxRate: {
      title: `Actual Effective Tax Rate`,
      description: `Actual effective corporate tax rate relative to pre-tax income.`,
      type: `number`,
      format: `percent`,
      sql: `${actualTaxExpense} / NULLIF(${actualNetIncome} + ${actualTaxExpense}, 0)`
    },
    budgetNetLossRatio: {
      title: `Budget Net Loss Ratio`,
      description: `Budgeted net loss ratio after reinsurance.`,
      type: `number`,
      format: `percent`,
      sql: `${budgetNetClaims} / NULLIF(${budgetNetPremium}, 0)`
    },
    budgetNetCombinedRatio: {
      title: `Budget Net Combined Ratio`,
      description: `Budgeted net combined ratio after reinsurance.`,
      type: `number`,
      format: `percent`,
      sql: `(${budgetNetClaims} + ${budgetExpenses}) / NULLIF(${budgetNetPremium}, 0)`
    },
    budgetNetProfitMargin: {
      title: `Budget Net Profit Margin`,
      description: `Budgeted net income divided by budgeted net earned premium.`,
      type: `number`,
      format: `percent`,
      sql: `${budgetNetIncome} / NULLIF(${budgetNetPremium}, 0)`
    },
    forecastNetLossRatio: {
      title: `Forecast Net Loss Ratio`,
      description: `Forecasted net loss ratio after reinsurance.`,
      type: `number`,
      format: `percent`,
      sql: `${forecastNetClaims} / NULLIF(${forecastNetPremium}, 0)`
    },
    forecastNetCombinedRatio: {
      title: `Forecast Net Combined Ratio`,
      description: `Forecasted net combined ratio after reinsurance.`,
      type: `number`,
      format: `percent`,
      sql: `(${forecastNetClaims} + ${forecastExpenses}) / NULLIF(${forecastNetPremium}, 0)`
    },
    forecastNetProfitMargin: {
      title: `Forecast Net Profit Margin`,
      description: `Forecasted net income divided by forecasted net earned premium.`,
      type: `number`,
      format: `percent`,
      sql: `${forecastNetIncome} / NULLIF(${forecastNetPremium}, 0)`
    },

    // Enterprise Base, Prior-Year (YoY) & Realization Measures
    amount: {
      sql: `amount`,
      type: `sum`,
      format: `currency`,
      title: `Base Amount`,
      description: `Base variance transaction amount.`
    },
    transactions: {
      sql: `transactions`,
      type: `sum`,
      title: `Transactions`,
      description: `Count of underlying policy/accounting transactions.`
    },
    lastReceipt: {
      sql: `last_receipt`,
      type: `sum`,
      format: `currency`,
      title: `Last Receipt`,
      description: `Most recent premium receipt amount.`
    },
    lastRecord: {
      sql: `last_record`,
      type: `sum`,
      format: `currency`,
      title: `Last Record`,
      description: `Last recorded variance baseline amount.`
    },
    actual: {
      sql: `actual`,
      type: `sum`,
      format: `currency`,
      title: `Actual Revenue`,
      description: `Total recognized actual revenue/premium.`
    },
    priorYear: {
      sql: `prior_year`,
      type: `sum`,
      format: `currency`,
      title: `Prior Year Revenue`,
      description: `Comparable prior-year actual revenue baseline.`
    },
    budget: {
      sql: `budget`,
      type: `sum`,
      format: `currency`,
      title: `Budget Revenue`,
      description: `Budget baseline revenue.`
    },
    totalBudget: {
      sql: `total_budget`,
      type: `sum`,
      format: `currency`,
      title: `Total Budget`,
      description: `Total approved budget baseline.`
    },
    forecast: {
      sql: `forecast`,
      type: `sum`,
      format: `currency`,
      title: `Forecast Revenue`,
      description: `Rolling forecast baseline revenue.`
    },
    totalForecast: {
      sql: `total_forecast`,
      type: `sum`,
      format: `currency`,
      title: `Total Forecast`,
      description: `Total rolling forecast baseline.`
    },
    priorYearVariance: {
      sql: `prior_year_variance`,
      type: `sum`,
      format: `currency`,
      title: `Prior Year Variance`,
      description: `Year-over-year variance (Actual minus Prior Year).`
    },
    actualVsBudget: {
      sql: `actual_vs_budget`,
      type: `sum`,
      format: `currency`,
      title: `Actual vs Budget`,
      description: `Dollar difference between Actual and Budget.`
    },
    actualVsForecast: {
      sql: `actual_vs_forecast`,
      type: `sum`,
      format: `currency`,
      title: `Actual vs Forecast`,
      description: `Dollar difference between Actual and Forecast.`
    },
    actualVsPriorYear: {
      sql: `actual_vs_prior_year`,
      type: `sum`,
      format: `currency`,
      title: `Actual vs Prior Year`,
      description: `Year-over-year dollar growth (Actual minus Prior Year).`
    },
    pctRealVsPriorYear: {
      title: `% Realized vs Prior Year`,
      description: `Actual attainment relative to Prior Year ((Actual / Prior Year) * 100).`,
      type: `number`,
      sql: `(${actual} / NULLIF(${priorYear}, 0)) * 100`
    },
    priorYearGrowthPct: {
      title: `Revenue Growth vs Prior Year (%)`,
      description: `Percentage-point value of (Actual revenue - Prior Year revenue) / Prior Year revenue × 100. Null when the prior-year baseline is zero.`,
      type: `number`,
      sql: `((${actual} - ${priorYear}) / NULLIF(${priorYear}, 0)) * 100`
    },

    // 13 Insurance Revenue Recognition Components
    invoiced: {
      sql: `invoiced`,
      type: `sum`,
      format: `currency`,
      title: `Invoiced Revenue`,
      description: `Invoiced policy premium component.`
    },
    provisions: {
      sql: `provisions`,
      type: `sum`,
      format: `currency`,
      title: `Provisions`,
      description: `Accrued underwriting provisions component.`
    },
    issued: {
      sql: `issued`,
      type: `sum`,
      format: `currency`,
      title: `Issued Policies Revenue`,
      description: `Revenue from newly issued policies.`
    },
    periodRevenue: {
      sql: `period_revenue`,
      type: `sum`,
      format: `currency`,
      title: `Period Revenue`,
      description: `Earned revenue recognized in the accounting period.`
    },
    adHoc: {
      sql: `ad_hoc`,
      type: `sum`,
      format: `currency`,
      title: `Ad Hoc Adjustments`,
      description: `Ad hoc manual revenue adjustments.`
    },
    cessions: {
      sql: `cessions`,
      type: `sum`,
      format: `currency`,
      title: `Cessions`,
      description: `Treaty cession adjustments deducted from gross revenue.`
    },
    received: {
      sql: `received`,
      type: `sum`,
      format: `currency`,
      title: `Cash Received`,
      description: `Collected cash premium receipts component.`
    },
    ceded: {
      sql: `ceded`,
      type: `sum`,
      format: `currency`,
      title: `Ceded Deductions`,
      description: `Ceded reinsurance revenue deductions.`
    },
    deferrals: {
      sql: `deferrals`,
      type: `sum`,
      format: `currency`,
      title: `Deferrals`,
      description: `Unearned premium deferrals component.`
    },
    allocation: {
      sql: `allocation`,
      type: `sum`,
      format: `currency`,
      title: `Allocation`,
      description: `Inter-period or inter-unit revenue allocation component.`
    },
    outstanding: {
      sql: `outstanding`,
      type: `sum`,
      format: `currency`,
      title: `Outstanding Receivables`,
      description: `Outstanding uncollected premium balance component.`
    },
    provisionReversal: {
      sql: `provision_reversal`,
      type: `sum`,
      format: `currency`,
      title: `Provision Reversal`,
      description: `Released prior-period reserve provisions.`
    },
    netCancellation: {
      sql: `net_cancellation`,
      type: `sum`,
      format: `currency`,
      title: `Net Cancellations`,
      description: `Net impact of cancelled policies on recognized revenue.`
    },

    // Count
    recordCount: {
      type: `count`,
      title: `Record Count`,
      description: `Total number of fact_variance rows matching the query.`
    }
  },

  dimensions: {
    varianceKey: {
      sql: `variance_key`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Variance Key`,
      description: `Surrogate primary key for variance fact records.`
    },
    fiscalYear: {
      sql: `${CUBE}.fiscal_year`,
      type: `number`,
      title: `Fiscal Year`,
      description: `Fiscal year number for the variance record.`
    },
    fiscalQuarter: {
      sql: `${CUBE}.fiscal_quarter`,
      type: `number`,
      title: `Fiscal Quarter`,
      description: `Fiscal quarter number (1-4) for the variance record.`
    },
    batchId: {
      sql: `batch_id`,
      type: `string`,
      title: `Batch ID`,
      description: `ETL batch identifier for the variance load.`
    },
    sourceSystem: {
      sql: `source_system`,
      type: `string`,
      title: `Source System`,
      description: `Originating system for the variance record (e.g., VARIANCE_SYSTEM).`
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
      description: `Timestamp when the variance row was inserted.`
    },
    updatedAt: {
      sql: `${CUBE}.updated_at`,
      type: `time`,
      title: `Updated At`,
      description: `Timestamp when the variance row was last updated.`
    }
  },

  segments: {
    belowBudgetPremium: {
      sql: `${CUBE}.budget_var_premium < 0`
    },
    aboveBudgetPremium: {
      sql: `${CUBE}.budget_var_premium > 0`
    },
    elevatedLossRatioRecords: {
      sql: `${CUBE}.actual_claims > 0.70 * NULLIF(${CUBE}.actual_premium, 0)`
    }
  }
});
