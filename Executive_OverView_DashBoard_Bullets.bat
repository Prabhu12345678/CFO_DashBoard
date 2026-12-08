$headers = @{
  "Authorization" = "cfo-dashboard-secret-key-change-in-production"
  "Content-Type"  = "application/json"
}

$body = @{
  query = @{
    measures = @(
      "Variance.actualPremium",
      "Variance.actualClaims",
      "Variance.actualExpenses",
      "Variance.actualProfit",
      "Variance.actualCededPremium",
      "Variance.actualNetPremium",
      "Variance.actualCededClaims",
      "Variance.actualNetClaims",
      "Variance.actualInvestmentIncome",
      "Variance.actualTaxExpense",
      "Variance.actualNetIncome",
      "Variance.budgetPremium",
      "Variance.budgetClaims",
      "Variance.budgetExpenses",
      "Variance.budgetProfit",
      "Variance.budgetCededPremium",
      "Variance.budgetNetPremium",
      "Variance.budgetCededClaims",
      "Variance.budgetNetClaims",
      "Variance.budgetInvestmentIncome",
      "Variance.budgetTaxExpense",
      "Variance.budgetNetIncome",
      "Variance.forecastPremium",
      "Variance.forecastClaims",
      "Variance.forecastExpenses",
      "Variance.forecastProfit",
      "Variance.forecastNetPremium",
      "Variance.forecastNetClaims",
      "Variance.forecastInvestmentIncome",
      "Variance.forecastTaxExpense",
      "Variance.forecastNetIncome",
      "Variance.budgetVarPremium",
      "Variance.budgetVarClaims",
      "Variance.budgetVarExpenses",
      "Variance.budgetVarProfit",
      "Variance.budgetVarNetIncome",
      "Variance.forecastVarPremium",
      "Variance.forecastVarClaims",
      "Variance.forecastVarExpenses",
      "Variance.forecastVarProfit",
      "Variance.forecastVarNetIncome",
      "Variance.actualLossRatio",
      "Variance.actualCombinedRatio",
      "Variance.actualProfitMargin",
      "Variance.actualNetLossRatio",
      "Variance.actualNetCombinedRatio",
      "Variance.budgetLossRatio",
      "Variance.budgetCombinedRatio",
      "Variance.budgetProfitMargin",
      "Variance.forecastLossRatio",
      "Variance.forecastCombinedRatio",
      "Variance.forecastProfitMargin"
    )
    dimensions = @("BusinessLine.businessLineName")
    filters = @(
      @{
        member   = "Time.fiscalYear"
        operator = "gte"
        values   = @("2023")
      }
    )
    order = @{
      "BusinessLine.businessLineName" = "asc"
    }
  }
} | ConvertTo-Json -Depth 5

(Invoke-RestMethod -Uri "http://localhost:4000/cubejs-api/v1/load" -Method Post -Headers $headers -Body $body).data | Format-Table