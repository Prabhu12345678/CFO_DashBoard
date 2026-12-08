// Balance Sheet Cube Schema for CFO Dashboard
// Point-in-time insurance balance sheet positions by Business Line, Country, Currency, and Time

cube(`BalanceSheet`, {
  title: `Balance Sheet & Solvency`,
  description: `Point-in-time insurance balance sheet cube tracking assets, claims and unearned premium reserves, liabilities, shareholders' equity, required solvency capital (SCR), solvency coverage ratio, and budget/forecast baselines.`,
  sql: `SELECT * FROM public.fact_balance_sheet`,

  joins: {
    BusinessLine: {
      sql: `${CUBE}.business_line_key = ${BusinessLine}.bl_id`,
      relationship: `manyToOne`
    },
    Country: {
      sql: `${CUBE}.country_key = ${Country}.country_id`,
      relationship: `manyToOne`
    },
    Time: {
      sql: `${CUBE}.time_key = ${Time}.date_id`,
      relationship: `manyToOne`
    },
    Currency: {
      sql: `${CUBE}.currency_key = ${Currency}.currency_id`,
      relationship: `manyToOne`
    }
  },

  measures: {
    // Assets (Actual)
    cashAndEquivalents: {
      sql: `cash_and_equivalents`,
      type: `sum`,
      format: `currency`,
      title: `Cash & Equivalents`,
      description: `Unrestricted cash and short-term liquid cash equivalents held on the balance sheet.`
    },
    investmentPortfolio: {
      sql: `investment_portfolio`,
      type: `sum`,
      format: `currency`,
      title: `Investment Portfolio`,
      description: `Invested fixed-income, bond, and liquid asset portfolio backing insurance reserves.`
    },
    premiumsReceivable: {
      sql: `premiums_receivable`,
      type: `sum`,
      format: `currency`,
      title: `Premiums Receivable`,
      description: `Earned or billed insurance premiums receivable from policyholders and brokers.`
    },
    reinsuranceRecoverables: {
      sql: `reinsurance_recoverables`,
      type: `sum`,
      format: `currency`,
      title: `Reinsurance Recoverables`,
      description: `Amounts recoverable from reinsurers on paid and unpaid claims.`
    },
    deferredAcquisitionCosts: {
      sql: `deferred_acquisition_costs`,
      type: `sum`,
      format: `currency`,
      title: `Deferred Acquisition Costs`,
      description: `Capitalized policy acquisition costs amortized over the coverage period.`
    },
    totalAssets: {
      sql: `total_assets`,
      type: `sum`,
      format: `currency`,
      title: `Total Assets`,
      description: `Total balance sheet assets (equals Total Liabilities plus Shareholders' Equity).`
    },

    // Liabilities (Actual)
    claimsReserves: {
      sql: `claims_reserves`,
      type: `sum`,
      format: `currency`,
      title: `Claims Reserves (Case + IBNR)`,
      description: `Technical reserves for reported case claims and Incurred But Not Reported (IBNR) claims.`
    },
    unearnedPremiumReserves: {
      sql: `unearned_premium_reserves`,
      type: `sum`,
      format: `currency`,
      title: `Unearned Premium Reserves`,
      description: `Portion of written premiums corresponding to unexpired future coverage periods.`
    },
    reinsurancePayables: {
      sql: `reinsurance_payables`,
      type: `sum`,
      format: `currency`,
      title: `Reinsurance Payables`,
      description: `Ceded premium and treaty balances payable to reinsurance counterparties.`
    },
    otherLiabilities: {
      sql: `other_liabilities`,
      type: `sum`,
      format: `currency`,
      title: `Other Liabilities`,
      description: `Accrued taxes, operating payables, and miscellaneous liabilities.`
    },
    totalLiabilities: {
      sql: `total_liabilities`,
      type: `sum`,
      format: `currency`,
      title: `Total Liabilities`,
      description: `Total balance sheet liabilities including technical reserves and payables.`
    },

    // Equity & Solvency (Actual)
    shareholdersEquity: {
      sql: `shareholders_equity`,
      type: `sum`,
      format: `currency`,
      title: `Shareholders' Equity`,
      description: `Available capital / net worth equal to Total Assets minus Total Liabilities.`
    },
    requiredSolvencyCapital: {
      sql: `required_solvency_capital`,
      type: `sum`,
      format: `currency`,
      title: `Required Solvency Capital (SCR)`,
      description: `Regulatory Solvency Capital Requirement (SCR) needed to cover underwriting and market risk.`
    },
    solvencyRatio: {
      sql: `${shareholdersEquity} / NULLIF(${requiredSolvencyCapital}, 0)`,
      type: `number`,
      format: `percent`,
      title: `Solvency Coverage Ratio`,
      description: `Regulatory solvency coverage ratio computed as Shareholders' Equity divided by Required Solvency Capital (SCR).`
    },
    reserveLeverageRatio: {
      sql: `${claimsReserves} / NULLIF(${shareholdersEquity}, 0)`,
      type: `number`,
      title: `Reserves to Equity Ratio`,
      description: `Ratio of Claims Reserves to Shareholders' Equity measuring reserve leverage.`
    },

    // Budget & Forecast Baselines
    budgetTotalAssets: {
      sql: `budget_total_assets`,
      type: `sum`,
      format: `currency`,
      title: `Budget Total Assets`,
      description: `Budgeted point-in-time total assets.`
    },
    budgetClaimsReserves: {
      sql: `budget_claims_reserves`,
      type: `sum`,
      format: `currency`,
      title: `Budget Claims Reserves`,
      description: `Budgeted claims reserves (Case + IBNR).`
    },
    budgetTotalLiabilities: {
      sql: `budget_total_liabilities`,
      type: `sum`,
      format: `currency`,
      title: `Budget Total Liabilities`,
      description: `Budgeted total balance sheet liabilities.`
    },
    budgetEquity: {
      sql: `budget_equity`,
      type: `sum`,
      format: `currency`,
      title: `Budget Equity`,
      description: `Budgeted shareholders' equity.`
    },
    forecastTotalAssets: {
      sql: `forecast_total_assets`,
      type: `sum`,
      format: `currency`,
      title: `Forecast Total Assets`,
      description: `Forecasted point-in-time total assets.`
    },
    forecastClaimsReserves: {
      sql: `forecast_claims_reserves`,
      type: `sum`,
      format: `currency`,
      title: `Forecast Claims Reserves`,
      description: `Forecasted claims reserves (Case + IBNR).`
    },
    forecastTotalLiabilities: {
      sql: `forecast_total_liabilities`,
      type: `sum`,
      format: `currency`,
      title: `Forecast Total Liabilities`,
      description: `Forecasted total balance sheet liabilities.`
    },
    forecastEquity: {
      sql: `forecast_equity`,
      type: `sum`,
      format: `currency`,
      title: `Forecast Equity`,
      description: `Forecasted shareholders' equity.`
    },

    // Variance vs Budget
    equityVarBudget: {
      sql: `${shareholdersEquity} - ${budgetEquity}`,
      type: `number`,
      format: `currency`,
      title: `Equity Variance vs Budget`,
      description: `Dollar difference between actual Shareholders' Equity and Budget Equity.`
    },
    reservesVarBudget: {
      sql: `${claimsReserves} - ${budgetClaimsReserves}`,
      type: `number`,
      format: `currency`,
      title: `Claims Reserves Variance vs Budget`,
      description: `Dollar difference between actual Claims Reserves and Budget Claims Reserves.`
    },

    recordCount: {
      type: `count`,
      title: `Snapshot Record Count`,
      description: `Total number of balance sheet snapshot rows matching the query.`
    }
  },

  dimensions: {
    balanceSheetKey: {
      sql: `balance_sheet_key`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Balance Sheet Key`,
      description: `Surrogate primary key for balance sheet snapshot records.`
    },
    fiscalYear: {
      sql: `${CUBE}.fiscal_year`,
      type: `number`,
      title: `Fiscal Year`,
      description: `Fiscal year of the balance sheet snapshot.`
    },
    fiscalQuarter: {
      sql: `${CUBE}.fiscal_quarter`,
      type: `number`,
      title: `Fiscal Quarter`,
      description: `Fiscal quarter (1-4) of the balance sheet snapshot.`
    },
    isMonthEnd: {
      sql: `is_month_end`,
      type: `boolean`,
      title: `Is Month End`,
      description: `True if the snapshot represents a month-end closing balance.`
    },
    isQuarterEnd: {
      sql: `is_quarter_end`,
      type: `boolean`,
      title: `Is Quarter End`,
      description: `True if the snapshot represents a quarter-end closing balance.`
    },
    isHalfYearEnd: {
      sql: `is_half_year_end`,
      type: `boolean`,
      title: `Is Half-Year End`,
      description: `True if the snapshot represents a half-year-end closing balance.`
    },
    isYearEnd: {
      sql: `is_year_end`,
      type: `boolean`,
      title: `Is Year End`,
      description: `True if the snapshot represents a fiscal year-end closing balance.`
    },
    isLatestSnapshot: {
      sql: `is_latest_snapshot`,
      type: `boolean`,
      title: `Is Latest Snapshot`,
      description: `True for the most recent balance sheet snapshot; filter equals 'true' for current point-in-time positions.`
    }
  }
});
