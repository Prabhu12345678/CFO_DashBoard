// Curated Cube Views for CFO Dashboard Semantic Layer
// Exposes flat, unambiguous semantic surfaces across star-schema joins for LLM & BI consumers.

view(`PortfolioPerformanceView`, {
  title: `Portfolio Performance & Variance View`,
  description: `Curated flat semantic view combining Actual, Budget, and Forecast P&L, Variance Bridge, Ratios, and Forecast Accuracy across Business Line, Country, Customer, Product, Channel, Reinsurance, Currency, and Fiscal/Calendar Time.`,
  cubes: [
    {
      joinPath: Variance,
      includes: [
        `actualPremium`,
        `actualClaims`,
        `actualExpenses`,
        `actualProfit`,
        `actualCededPremium`,
        `actualNetPremium`,
        `actualCededClaims`,
        `actualNetClaims`,
        `actualInvestmentIncome`,
        `actualTaxExpense`,
        `actualNetIncome`,
        `budgetPremium`,
        `budgetClaims`,
        `budgetExpenses`,
        `budgetProfit`,
        `budgetCededPremium`,
        `budgetNetPremium`,
        `budgetCededClaims`,
        `budgetNetClaims`,
        `budgetInvestmentIncome`,
        `budgetTaxExpense`,
        `budgetNetIncome`,
        `forecastPremium`,
        `forecastClaims`,
        `forecastExpenses`,
        `forecastProfit`,
        `forecastCededPremium`,
        `forecastNetPremium`,
        `forecastCededClaims`,
        `forecastNetClaims`,
        `forecastInvestmentIncome`,
        `forecastTaxExpense`,
        `forecastNetIncome`,
        `budgetVarPremium`,
        `budgetVarClaims`,
        `budgetVarExpenses`,
        `budgetVarProfit`,
        `budgetVarNetIncome`,
        `budgetVarPremiumPct`,
        `budgetVarClaimsPct`,
        `budgetVarExpensesPct`,
        `budgetVarProfitPct`,
        `budgetVarNetIncomePct`,
        `forecastVarPremium`,
        `forecastVarClaims`,
        `forecastVarExpenses`,
        `forecastVarProfit`,
        `forecastVarNetIncome`,
        `forecastVarPremiumPct`,
        `forecastVarClaimsPct`,
        `forecastVarExpensesPct`,
        `forecastVarProfitPct`,
        `forecastVarNetIncomePct`,
        `priceVariance`,
        `volumeVariance`,
        `mixVariance`,
        `fxVariance`,
        `otherVariance`,
        `varianceBridgeTotal`,
        `totalBudgetVariance`,
        `totalForecastVariance`,
        `pctRealVsBudget`,
        `pctRealVsForecast`,
        `priorYear`,
        `priorYearVariance`,
        `actualVsPriorYear`,
        `pctRealVsPriorYear`,
        `priorYearGrowthPct`,
        `actualLossRatio`,
        `actualExpenseRatio`,
        `actualCombinedRatio`,
        `actualProfitMargin`,
        `actualNetLossRatio`,
        `actualNetCombinedRatio`,
        `actualNetProfitMargin`,
        `actualCessionRatio`,
        `budgetLossRatio`,
        `budgetExpenseRatio`,
        `budgetCombinedRatio`,
        `budgetProfitMargin`,
        `budgetNetLossRatio`,
        `budgetNetCombinedRatio`,
        `budgetNetProfitMargin`,
        `forecastLossRatio`,
        `forecastExpenseRatio`,
        `forecastCombinedRatio`,
        `forecastProfitMargin`,
        `forecastNetLossRatio`,
        `forecastNetCombinedRatio`,
        `forecastNetProfitMargin`,
        `forecastAccuracyPremium`,
        `forecastAccuracyClaims`,
        `forecastAccuracyExpenses`,
        `forecastAccuracyProfit`,
        `forecastAccuracyNetIncome`,
        `recordCount`
      ]
    },
    {
      joinPath: Variance.BusinessLine,
      includes: [`businessLineName`, `businessLineCode`, `businessLineCategory`]
    },
    {
      joinPath: Variance.Country,
      includes: [`countryName`, `countryCode`, `region`, `subRegion`, `baseCurrency`]
    },
    {
      joinPath: Variance.Customer,
      includes: [`customerName`, `customerSegment`, `riskProfile`, `industry`]
    },
    {
      joinPath: Variance.Product,
      includes: [`productName`, `coverageType`]
    },
    {
      joinPath: Variance.Channel,
      includes: [`channelName`, `channelType`]
    },
    {
      joinPath: Variance.Reinsurance,
      includes: [`reinsurerName`, `treatyType`]
    },
    {
      joinPath: Variance.Currency,
      includes: [`currencyCode`, `currencyName`]
    },
    {
      joinPath: Variance.Time,
      includes: [
        `dateValue`,
        `fiscalYear`,
        `fiscalHalfYear`,
        `fiscalQuarter`,
        `fiscalMonth`,
        `fiscalPeriod`,
        `fiscalYearHalf`,
        `fiscalYearMonth`,
        `fiscalYearQuarter`,
        `yearMonth`,
        `monthShortName`,
        `season`,
        `isBusinessDay`,
        `year`
      ]
    }
  ]
});

view(`PolicyVarianceView`, {
  title: `Policy-Level Variance & Drill-Down View`,
  description: `Curated flat semantic view for policy-level drill-through combining policy identifiers and status with customer, business line, country, product, channel, and actual vs budget/forecast metrics.`,
  cubes: [
    {
      joinPath: Variance,
      includes: [
        `actualPremium`,
        `actualClaims`,
        `actualExpenses`,
        `actualProfit`,
        `actualNetIncome`,
        `budgetPremium`,
        `budgetProfit`,
        `forecastPremium`,
        `budgetVarPremium`,
        `budgetVarProfit`,
        `forecastVarPremium`,
        `actualLossRatio`,
        `recordCount`
      ]
    },
    {
      joinPath: Variance.Policy,
      includes: [`policyNumber`, `policyType`, `coverageLevel`, `policyStatus`, `sumInsured`, `premiumAmount`]
    },
    {
      joinPath: Variance.Customer,
      includes: [`customerName`, `customerSegment`, `riskProfile`]
    },
    {
      joinPath: Variance.BusinessLine,
      includes: [`businessLineName`]
    },
    {
      joinPath: Variance.Country,
      includes: [`countryName`, `region`]
    },
    {
      joinPath: Variance.Product,
      includes: [`productName`]
    },
    {
      joinPath: Variance.Channel,
      includes: [`channelName`]
    },
    {
      joinPath: Variance.Time,
      includes: [`dateValue`, `fiscalYear`, `fiscalQuarter`, `fiscalPeriod`, `yearMonth`]
    }
  ]
});

view(`BalanceSheetSolvencyView`, {
  title: `Balance Sheet & Solvency View`,
  description: `Curated flat semantic view for point-in-time and time-series balance sheet assets, claims/unearned reserves, liabilities, shareholders' equity, SCR, and solvency coverage ratio across business line, country, currency, and time.`,
  cubes: [
    {
      joinPath: BalanceSheet,
      includes: [
        `cashAndEquivalents`,
        `investmentPortfolio`,
        `premiumsReceivable`,
        `reinsuranceRecoverables`,
        `deferredAcquisitionCosts`,
        `totalAssets`,
        `claimsReserves`,
        `unearnedPremiumReserves`,
        `reinsurancePayables`,
        `otherLiabilities`,
        `totalLiabilities`,
        `shareholdersEquity`,
        `requiredSolvencyCapital`,
        `solvencyRatio`,
        `reserveLeverageRatio`,
        `budgetTotalAssets`,
        `budgetClaimsReserves`,
        `budgetTotalLiabilities`,
        `budgetEquity`,
        `forecastTotalAssets`,
        `forecastClaimsReserves`,
        `forecastTotalLiabilities`,
        `forecastEquity`,
        `equityVarBudget`,
        `reservesVarBudget`,
        `isMonthEnd`,
        `isQuarterEnd`,
        `isHalfYearEnd`,
        `isYearEnd`,
        `isLatestSnapshot`,
        `recordCount`
      ]
    },
    {
      joinPath: BalanceSheet.BusinessLine,
      includes: [`businessLineName`, `businessLineCode`]
    },
    {
      joinPath: BalanceSheet.Country,
      includes: [`countryName`, `region`]
    },
    {
      joinPath: BalanceSheet.Currency,
      includes: [`currencyCode`, `currencyName`]
    },
    {
      joinPath: BalanceSheet.Time,
      includes: [
        `dateValue`,
        `fiscalYear`,
        `fiscalHalfYear`,
        `fiscalQuarter`,
        `fiscalMonth`,
        `fiscalPeriod`,
        `fiscalYearHalf`,
        `yearMonth`,
        `monthShortName`
      ]
    }
  ]
});

view(`BudgetPlanningView`, {
  title: `Budget Planning & Allocation View`,
  description: `Curated flat semantic view for approved budget allocations across gross/ceded/net premiums, claims, expenses, investment income, taxes, ratios, business lines, countries, customers, products, channels, and budget versions.`,
  cubes: [
    {
      joinPath: Budget,
      includes: [
        `budgetPremium`,
        `budgetClaims`,
        `budgetExpenses`,
        `budgetProfit`,
        `budgetCededPremium`,
        `budgetNetPremium`,
        `budgetCededClaims`,
        `budgetNetClaims`,
        `budgetInvestmentIncome`,
        `budgetTaxExpense`,
        `budgetNetIncome`,
        `budgetLossRatio`,
        `budgetExpenseRatio`,
        `budgetCombinedRatio`,
        `budgetProfitMargin`,
        `budgetNetLossRatio`,
        `budgetNetCombinedRatio`,
        `budgetNetProfitMargin`,
        `budgetCessionRatio`,
        `startingBudget`,
        `netLoss`,
        `newBusiness`,
        `totalPortfolio`,
        `totalBudget`,
        `monthlyBudgetTotal`,
        `priorYearOneOff`,
        `termination`,
        `timing`,
        `fluctuation`,
        `otherAdjustments`,
        `budgetVersion`,
        `batchId`,
        `sourceSystem`,
        `recordCount`
      ]
    },
    {
      joinPath: Budget.Company,
      includes: [`companyName`, `companyType`]
    },
    {
      joinPath: Budget.BusinessUnit,
      includes: [`buName`]
    },
    {
      joinPath: Budget.Segment,
      includes: [`segmentName`, `segmentTier`]
    },
    {
      joinPath: Budget.LossReason,
      includes: [`lossReasonName`, `lossCategory`]
    },
    {
      joinPath: Budget.BudgetVersion,
      includes: [`versionCode`, `versionName`, `versionType`, `status`]
    },
    {
      joinPath: Budget.BudgetReference,
      includes: [`refCode`, `refDescription`, `refCategory`]
    },
    {
      joinPath: Budget.BusinessLine,
      includes: [`businessLineName`, `businessLineCode`, `businessLineCategory`]
    },
    {
      joinPath: Budget.Country,
      includes: [`countryName`, `region`, `subRegion`]
    },
    {
      joinPath: Budget.Customer,
      includes: [`customerName`, `customerSegment`, `riskProfile`]
    },
    {
      joinPath: Budget.Product,
      includes: [`productName`, `coverageType`]
    },
    {
      joinPath: Budget.Channel,
      includes: [`channelName`, `channelType`]
    },
    {
      joinPath: Budget.Reinsurance,
      includes: [`reinsurerName`, `treatyType`]
    },
    {
      joinPath: Budget.Currency,
      includes: [`currencyCode`, `currencyName`]
    },
    {
      joinPath: Budget.Time,
      includes: [`dateValue`, `fiscalYear`, `fiscalQuarter`, `fiscalPeriod`, `yearMonth`]
    }
  ]
});

view(`ForecastTrackingView`, {
  title: `Rolling Forecast Tracking View`,
  description: `Curated flat semantic view for rolling financial forecasts across gross/ceded/net premiums, claims, expenses, investment income, taxes, ratios, forecast versions, business lines, countries, customers, products, and channels.`,
  cubes: [
    {
      joinPath: Forecast,
      includes: [
        `forecastPremium`,
        `forecastClaims`,
        `forecastExpenses`,
        `forecastProfit`,
        `forecastCededPremium`,
        `forecastNetPremium`,
        `forecastCededClaims`,
        `forecastNetClaims`,
        `forecastInvestmentIncome`,
        `forecastTaxExpense`,
        `forecastNetIncome`,
        `forecastLossRatio`,
        `forecastExpenseRatio`,
        `forecastCombinedRatio`,
        `forecastProfitMargin`,
        `forecastNetLossRatio`,
        `forecastNetCombinedRatio`,
        `forecastNetProfitMargin`,
        `forecastCessionRatio`,
        `forecast`,
        `totalBudget`,
        `budgetVariance`,
        `forecastVersion`,
        `batchId`,
        `sourceSystem`,
        `recordCount`
      ]
    },
    {
      joinPath: Forecast.Company,
      includes: [`companyName`, `companyType`]
    },
    {
      joinPath: Forecast.BusinessUnit,
      includes: [`buName`]
    },
    {
      joinPath: Forecast.Segment,
      includes: [`segmentName`, `segmentTier`]
    },
    {
      joinPath: Forecast.ForecastVersion,
      includes: [`versionCode`, `versionName`, `forecastMonth`, `versionType`, `status`]
    },
    {
      joinPath: Forecast.ForecastReference,
      includes: [`refCode`, `refDescription`, `refCategory`]
    },
    {
      joinPath: Forecast.BusinessLine,
      includes: [`businessLineName`, `businessLineCode`, `businessLineCategory`]
    },
    {
      joinPath: Forecast.Country,
      includes: [`countryName`, `region`, `subRegion`]
    },
    {
      joinPath: Forecast.Customer,
      includes: [`customerName`, `customerSegment`, `riskProfile`]
    },
    {
      joinPath: Forecast.Product,
      includes: [`productName`, `coverageType`]
    },
    {
      joinPath: Forecast.Channel,
      includes: [`channelName`, `channelType`]
    },
    {
      joinPath: Forecast.Reinsurance,
      includes: [`reinsurerName`, `treatyType`]
    },
    {
      joinPath: Forecast.Currency,
      includes: [`currencyCode`, `currencyName`]
    },
    {
      joinPath: Forecast.Time,
      includes: [`dateValue`, `fiscalYear`, `fiscalQuarter`, `fiscalPeriod`, `yearMonth`]
    }
  ]
});

view(`EnterpriseVarianceView`, {
  title: `Enterprise Variance, Revenue Components & Org Hierarchy View`,
  description: `Full enterprise variance and revenue-recognition view covering all 13 revenue components (invoiced, provisions, issued, deferrals, cessions, outstanding, cancellations), prior-year YoY metrics, and organizational dimensions (Company, Business Unit, Entity, Account Manager, Office, Segment, Specialty, Close Period, Adjustment, Settlement).`,
  cubes: [
    {
      joinPath: Variance,
      includes: [
        `actualPremium`,
        `actual`,
        `priorYear`,
        `budget`,
        `totalBudget`,
        `forecast`,
        `totalForecast`,
        `budgetVarPremium`,
        `forecastVarPremium`,
        `priorYearVariance`,
        `actualVsPriorYear`,
        `pctRealVsBudget`,
        `pctRealVsForecast`,
        `pctRealVsPriorYear`,
        `priorYearGrowthPct`,
        `transactions`,
        `lastReceipt`,
        `invoiced`,
        `provisions`,
        `issued`,
        `periodRevenue`,
        `adHoc`,
        `cessions`,
        `received`,
        `ceded`,
        `deferrals`,
        `allocation`,
        `outstanding`,
        `provisionReversal`,
        `netCancellation`,
        `recordCount`
      ]
    },
    {
      joinPath: Variance.Company,
      includes: [`companyName`, `companyCode`, `companyType`, `regulatoryBody`]
    },
    {
      joinPath: Variance.BusinessUnit,
      includes: [`buName`, `buCode`]
    },
    {
      joinPath: Variance.AccountManager,
      includes: [`amName`, `territory`]
    },
    {
      joinPath: Variance.Office,
      includes: [`officeName`, `city`, `officeType`]
    },
    {
      joinPath: Variance.Entity,
      includes: [`entityName`, `entityType`, `consolidationFlag`]
    },
    {
      joinPath: Variance.Segment,
      includes: [`segmentName`, `segmentTier`]
    },
    {
      joinPath: Variance.Specialty,
      includes: [`specialtyName`]
    },
    {
      joinPath: Variance.RevenueType,
      includes: [`revenueTypeName`, `revenueCategory`]
    },
    {
      joinPath: Variance.BusinessType,
      includes: [`businessTypeName`, `businessTypeGroup`]
    },
    {
      joinPath: Variance.ClosePeriod,
      includes: [`periodCode`, `periodName`, `status`, `isCurrent`]
    },
    {
      joinPath: Variance.Adjustment,
      includes: [`adjustmentName`, `adjustmentType`, `impactDirection`]
    },
    {
      joinPath: Variance.Settled,
      includes: [`settledName`, `settlementType`]
    },
    {
      joinPath: Variance.ActiveClose,
      includes: [`activeCloseName`]
    },
    {
      joinPath: Variance.BusinessLine,
      includes: [`businessLineName`]
    },
    {
      joinPath: Variance.Country,
      includes: [`countryName`, `region`]
    },
    {
      joinPath: Variance.Time,
      includes: [`dateValue`, `fiscalYear`, `fiscalQuarter`, `fiscalPeriod`, `yearMonth`]
    }
  ]
});
