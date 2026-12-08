curl -s -X POST http://localhost:4000/cubejs-api/v1/load \
  -H "Authorization: cfo-dashboard-secret-key-change-in-production" \
  -H "Content-Type: application/json" \
  -d '{
  "measures": [
    "Variance.actualPremium",
    "Variance.actualClaims",
    "Variance.actualExpenses",
    "Variance.actualProfit",
    "Variance.actualNetPremium",
    "Variance.actualNetClaims",
    "Variance.actualInvestmentIncome",
    "Variance.actualTaxExpense",
    "Variance.actualNetIncome",
    "Variance.budgetPremium",
    "Variance.budgetClaims",
    "Variance.budgetExpenses",
    "Variance.budgetProfit",
    "Variance.budgetNetIncome",
    "Variance.forecastPremium",
    "Variance.forecastClaims",
    "Variance.forecastExpenses",
    "Variance.forecastProfit",
    "Variance.forecastNetIncome",
    "Variance.budgetVarPremium",
    "Variance.budgetVarClaims",
    "Variance.budgetVarExpenses",
    "Variance.budgetVarProfit",
    "Variance.forecastVarPremium",
    "Variance.forecastVarClaims",
    "Variance.forecastVarExpenses",
    "Variance.forecastVarProfit",
    "Variance.priceVariance",
    "Variance.volumeVariance",
    "Variance.mixVariance",
    "Variance.fxVariance",
    "Variance.otherVariance"
  ],
  "dimensions": [
    "Policy.policyNumber",
    "Policy.coverageLevel",
    "Policy.policyStatus",
    "Customer.customerName",
    "Customer.customerSegment",
    "Product.productName",
    "Channel.channelName",
    "Country.countryName",
    "BusinessLine.businessLineName",
    "Time.fiscalYear",
    "Time.fiscalQuarter"
  ],
  "filters": [
    {
      "member": "Time.fiscalYear",
      "operator": "gte",
      "values": [
        "2023"
      ]
    }
  ],
  "order": {
    "Variance.actualPremium": "desc"
  },
  "limit": 100
}'