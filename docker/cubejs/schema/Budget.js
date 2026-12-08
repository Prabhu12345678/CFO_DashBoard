// Budget Cube Schema for CFO Dashboard
// Open-source Cube.js schema replacing icCube Budget cube

cube(`Budget`, {
  title: `Budget`,
  description: `Approved annual insurance financial plan containing budgeted gross/ceded/net premiums, claims, operating expenses, underwriting profit, investment income, taxes, net income, and target ratios.`,
  sql: `SELECT * FROM public.fact_budget`,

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
    LossReason: {
      sql: `${CUBE}.loss_reason_key = ${LossReason}.loss_reason_id`,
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
    BudgetVersion: {
      sql: `${CUBE}.budget_version_key = ${BudgetVersion}.version_id`,
      relationship: `manyToOne`
    },
    BudgetReference: {
      sql: `${CUBE}.budget_reference_key = ${BudgetReference}.ref_id`,
      relationship: `manyToOne`
    }
  },

  measures: {
    budgetPremium: {
      sql: `budget_premium`,
      type: `sum`,
      format: `currency`,
      title: `Budget Premium`,
      description: `Budgeted gross written/earned insurance premium in base reporting currency.`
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
      description: `Budgeted underwriting and administrative operating expenses.`
    },
    budgetProfit: {
      sql: `budget_profit`,
      type: `sum`,
      format: `currency`,
      title: `Budget Profit`,
      description: `Budgeted gross underwriting profit (budget premium minus budget claims and expenses).`
    },
    budgetCededPremium: {
      sql: `budget_ceded_premium`,
      type: `sum`,
      format: `currency`,
      title: `Budget Ceded Premium`,
      description: `Budgeted premium ceded to reinsurance counterparties.`
    },
    budgetNetPremium: {
      sql: `budget_net_premium`,
      type: `sum`,
      format: `currency`,
      title: `Budget Net Earned Premium`,
      description: `Budgeted net earned premium retained after reinsurance cessions.`
    },
    budgetCededClaims: {
      sql: `budget_ceded_claims`,
      type: `sum`,
      format: `currency`,
      title: `Budget Reinsurance Recoveries`,
      description: `Budgeted claims recoveries expected from reinsurers.`
    },
    budgetNetClaims: {
      sql: `budget_net_claims`,
      type: `sum`,
      format: `currency`,
      title: `Budget Net Claims`,
      description: `Budgeted net incurred claims after reinsurance recoveries.`
    },
    budgetInvestmentIncome: {
      sql: `budget_investment_income`,
      type: `sum`,
      format: `currency`,
      title: `Budget Investment Income`,
      description: `Budgeted investment return earned on float and reserves.`
    },
    budgetTaxExpense: {
      sql: `budget_tax_expense`,
      type: `sum`,
      format: `currency`,
      title: `Budget Tax Expense`,
      description: `Budgeted corporate income tax expense.`
    },
    budgetNetIncome: {
      sql: `budget_net_income`,
      type: `sum`,
      format: `currency`,
      title: `Budget Net Income`,
      description: `Budgeted bottom-line net income after reinsurance, investment income, and corporate taxes.`
    },

    // Calculated Measures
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
      description: `Budgeted combined underwriting ratio computed as (Budget Claims + Budget Expenses) divided by Budget Premium.`,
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
    budgetNetLossRatio: {
      title: `Budget Net Loss Ratio`,
      description: `Budgeted net loss ratio after reinsurance computed as Budget Net Claims divided by Budget Net Earned Premium.`,
      type: `number`,
      format: `percent`,
      sql: `${budgetNetClaims} / NULLIF(${budgetNetPremium}, 0)`
    },
    budgetNetCombinedRatio: {
      title: `Budget Net Combined Ratio`,
      description: `Budgeted net combined ratio computed as (Budget Net Claims + Budget Expenses) divided by Budget Net Earned Premium.`,
      type: `number`,
      format: `percent`,
      sql: `(${budgetNetClaims} + ${budgetExpenses}) / NULLIF(${budgetNetPremium}, 0)`
    },
    budgetNetProfitMargin: {
      title: `Budget Net Profit Margin`,
      description: `Budgeted net profit margin computed as Budget Net Income divided by Budget Net Earned Premium.`,
      type: `number`,
      format: `percent`,
      sql: `${budgetNetIncome} / NULLIF(${budgetNetPremium}, 0)`
    },
    budgetCessionRatio: {
      title: `Budget Cession Ratio`,
      description: `Share of budgeted gross premium ceded to reinsurers (Budget Ceded Premium / Budget Premium).`,
      type: `number`,
      format: `percent`,
      sql: `${budgetCededPremium} / NULLIF(${budgetPremium}, 0)`
    },
    budgetEffectiveTaxRate: {
      title: `Budget Effective Tax Rate`,
      description: `Budgeted effective tax rate relative to pre-tax income.`,
      type: `number`,
      format: `percent`,
      sql: `${budgetTaxExpense} / NULLIF(${budgetNetIncome} + ${budgetTaxExpense}, 0)`
    },

    // Enterprise Budget Build-Up & Planning Measures
    amount: {
      sql: `amount`,
      type: `sum`,
      format: `currency`,
      title: `Base Amount`,
      description: `Base budget planning amount.`
    },
    priorYearOneOff: {
      sql: `prior_year_one_off`,
      type: `sum`,
      format: `currency`,
      title: `Prior Year One-Off`,
      description: `Non-recurring prior-year one-off adjustment removed from baseline.`
    },
    termination: {
      sql: `termination`,
      type: `sum`,
      format: `currency`,
      title: `Termination Adjustment`,
      description: `Budgeted premium reduction from policy terminations.`
    },
    lastRecord: {
      sql: `last_record`,
      type: `sum`,
      format: `currency`,
      title: `Last Record`,
      description: `Last recorded baseline budget value.`
    },
    actual: {
      sql: `actual`,
      type: `sum`,
      format: `currency`,
      title: `Prior Actual Baseline`,
      description: `Actual run-rate baseline used to initialize starting budget.`
    },
    deferrals: {
      sql: `deferrals`,
      type: `sum`,
      format: `currency`,
      title: `Deferrals`,
      description: `Earned premium deferral adjustment included in starting budget.`
    },
    startingBudget: {
      sql: `starting_budget`,
      type: `sum`,
      format: `currency`,
      title: `Starting Budget`,
      description: `Initial portfolio budget (Actual baseline + Deferrals).`
    },
    loss: {
      sql: `loss`,
      type: `sum`,
      format: `currency`,
      title: `Policy Attrition Loss`,
      description: `Budgeted premium attrition/loss before internal unit transfers.`
    },
    unitTransfer: {
      sql: `unit_transfer`,
      type: `sum`,
      format: `currency`,
      title: `Unit Transfer`,
      description: `Portfolio transfers between internal business units.`
    },
    netLoss: {
      sql: `net_loss`,
      type: `sum`,
      format: `currency`,
      title: `Net Portfolio Loss`,
      description: `Net attrition loss after unit transfers (Loss - Unit Transfer).`
    },
    timing: {
      sql: `timing`,
      type: `sum`,
      format: `currency`,
      title: `Timing Adjustment`,
      description: `Budget phasing and timing adjustment.`
    },
    fluctuation: {
      sql: `fluctuation`,
      type: `sum`,
      format: `currency`,
      title: `Fluctuation Adjustment`,
      description: `Rate/FX fluctuation adjustment in budget build-up.`
    },
    otherAdjustments: {
      sql: `other_adjustments`,
      type: `sum`,
      format: `currency`,
      title: `Other Adjustments`,
      description: `Miscellaneous portfolio adjustments in budget build-up.`
    },
    portfolioOneOff: {
      sql: `portfolio_one_off`,
      type: `sum`,
      format: `currency`,
      title: `Portfolio One-Off`,
      description: `Non-recurring portfolio-level budget adjustment.`
    },
    newBusinessOneOff: {
      sql: `new_business_one_off`,
      type: `sum`,
      format: `currency`,
      title: `New Business One-Off`,
      description: `Expected one-off new business production.`
    },
    recurringNewBusiness: {
      sql: `recurring_new_business`,
      type: `sum`,
      format: `currency`,
      title: `Recurring New Business`,
      description: `Expected recurring new policy production.`
    },
    newBusiness: {
      sql: `new_business`,
      type: `sum`,
      format: `currency`,
      title: `Total New Business`,
      description: `Combined new business budget (New Business One-Off + Recurring New Business).`
    },
    totalPortfolio: {
      sql: `total_portfolio`,
      type: `sum`,
      format: `currency`,
      title: `Total Portfolio Budget`,
      description: `Starting Budget + Net Loss + Portfolio Adjustments + New Business.`
    },
    totalBudget: {
      sql: `total_budget`,
      type: `sum`,
      format: `currency`,
      title: `Total Budget`,
      description: `Final approved total budget (Total Portfolio + Monthly Adjustment).`
    },
    monthlyAdjustment: {
      sql: `monthly_adjustment`,
      type: `sum`,
      format: `currency`,
      title: `Monthly Adjustment`,
      description: `Monthly allocation adjustment applied to Total Portfolio.`
    },
    monthlyBudgetTotal: {
      sql: `monthly_budget_total`,
      type: `sum`,
      format: `currency`,
      title: `Monthly Budget Total`,
      description: `Pro-rata monthly budget share (Total Budget / 12).`
    },

    // Count
    recordCount: {
      type: `count`,
      title: `Record Count`,
      description: `Total number of fact_budget rows matching the query.`
    }
  },

  dimensions: {
    budgetKey: {
      sql: `budget_key`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Budget Key`,
      description: `Surrogate primary key for budget fact records.`
    },
    fiscalYear: {
      sql: `${CUBE}.fiscal_year`,
      type: `number`,
      title: `Fiscal Year`,
      description: `Fiscal year number for the budget entry.`
    },
    fiscalQuarter: {
      sql: `${CUBE}.fiscal_quarter`,
      type: `number`,
      title: `Fiscal Quarter`,
      description: `Fiscal quarter number (1-4) for the budget entry.`
    },
    budgetVersion: {
      sql: `batch_id`,
      type: `string`,
      title: `Budget Version`,
      description: `Batch identifier or version tag of the approved budget load.`
    },
    batchId: {
      sql: `batch_id`,
      type: `string`,
      title: `Batch ID`,
      description: `ETL batch identifier for the budget load.`
    },
    sourceSystem: {
      sql: `source_system`,
      type: `string`,
      title: `Source System`,
      description: `Originating system for the budget record (e.g., BUDGET_SYSTEM).`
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
      description: `Timestamp when the budget row was inserted.`
    },
    updatedAt: {
      sql: `${CUBE}.updated_at`,
      type: `time`,
      title: `Updated At`,
      description: `Timestamp when the budget row was last updated.`
    }
  }
});
