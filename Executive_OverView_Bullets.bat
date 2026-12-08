$headers = @{
  "Authorization" = "cfo-dashboard-secret-key-change-in-production"
  "Content-Type"  = "application/json"
}

$body = @{
  query = @{
    measures = @(
      "Variance.budgetPremium",
      "Variance.forecastPremium",
      "Variance.actualPremium",
      "Variance.budgetVarPremium",
      "Variance.budgetVarPremiumPct",
      "Variance.forecastVarPremium",
      "Variance.forecastVarPremiumPct",
      "Variance.pctRealVsBudget"
    )
    filters = @(
      @{
        member   = "Time.fiscalYear"
        operator = "gte"
        values   = @("2023")
      }
    )
  }
} | ConvertTo-Json -Depth 5

(Invoke-RestMethod -Uri "http://localhost:4000/cubejs-api/v1/load" -Method Post -Headers $headers -Body $body).data | Format-List