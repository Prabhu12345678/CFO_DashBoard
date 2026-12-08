from agent.services.catalog_question import compile_catalog_question


def cube(name, *, measures=(), dimensions=(), joins=()):
    def members(fields):
        return [{"name": f"{name}.{field}", "shortTitle": label} for field, label in fields]

    return {
        "name": name,
        "measures": members(measures),
        "dimensions": members(dimensions),
        "joins": [{"target": target} for target in joins],
    }


CATALOG = [
    cube("Budget", measures=(("budgetClaims", "Budget Claims"), ("timing", "Timing Adjustment")),
         joins=("BusinessLine", "Country", "Time", "BudgetVersion")),
    cube("Forecast", measures=(("forecastClaims", "Forecast Claims"),), joins=("Country", "Time")),
    cube("BudgetPlanningView", measures=(("budgetClaims", "Budget Claims"),),
         dimensions=(("countryName", "Country"),)),
    cube("BusinessLine", dimensions=(("businessLineName", "Business Line"),)),
    cube("Country", dimensions=(("countryName", "Country"),)),
    cube("Time", dimensions=(("fiscalYear", "Fiscal Year"), ("dateValue", "Date"))),
    cube("BudgetVersion", dimensions=(("fiscalYear", "Fiscal Year"), ("versionName", "Version Name"))),
]


def test_catalog_scope_keeps_view_members_local():
    assert compile_catalog_question(
        "Report budget claims for the Budget Planning View, grouped by country.", CATALOG,
    ) == {
        "measures": ["BudgetPlanningView.budgetClaims"],
        "dimensions": ["BudgetPlanningView.countryName"],
    }


def test_catalog_compiler_resolves_measures_across_facts_at_a_shared_grain():
    assert compile_catalog_question(
        "Compare timing adjustment from the budget plan and forecast claims from the forecast plan, grouped by country in FY2026.",
        CATALOG,
    ) == {
        "measures": ["Budget.timing", "Forecast.forecastClaims"],
        "dimensions": ["Country.countryName"],
        "filters": [{"member": "Time.fiscalYear", "operator": "equals", "values": ["2026"]}],
    }
    assert compile_catalog_question(
        "Compare timing adjustment from the budget plan and forecast claims from the forecast plan, grouped by version name.",
        CATALOG,
    ) is None


def test_catalog_ranking_retains_scope_tie_break_and_boolean_filter():
    query = compile_catalog_question(
        "Which 4 combinations have the lowest budget claims in the budget plan? "
        "Report budget claims and timing adjustment, grouped by country and version name in fiscal year 2026 "
        "where either business line is Health or country is France. "
        "Break ties by country and version name in ascending order.",
        CATALOG,
    )
    assert query == {
        "measures": ["Budget.budgetClaims", "Budget.timing"],
        "dimensions": ["Country.countryName", "BudgetVersion.versionName"],
        "filters": [
            {"member": "Time.fiscalYear", "operator": "equals", "values": ["2026"]},
            {"or": [
                {"member": "BusinessLine.businessLineName", "operator": "equals", "values": ["Health"]},
                {"member": "Country.countryName", "operator": "equals", "values": ["France"]},
            ]},
        ],
        "order": {"Budget.budgetClaims": "asc", "Country.countryName": "asc", "BudgetVersion.versionName": "asc"},
        "limit": 4,
    }
    assert list(query["order"]) == ["Budget.budgetClaims", "Country.countryName", "BudgetVersion.versionName"]


def test_catalog_series_keeps_requested_grain_and_both_date_boundaries():
    query = compile_catalog_question(
        "Show forecast claims week by week for the forecast plan for fiscal year 2026, "
        "from January 1, 2026 through January 31, 2026. Sort from earliest to latest.",
        CATALOG,
    )
    assert query == {
        "measures": ["Forecast.forecastClaims"],
        "filters": [{"member": "Time.fiscalYear", "operator": "equals", "values": ["2026"]}],
        "timeDimensions": [{
            "dimension": "Time.dateValue", "granularity": "week", "dateRange": ["2026-01-01", "2026-01-31"],
        }],
        "order": {"Time.dateValue": "asc"},
    }


def test_unresolved_catalog_scope_or_filter_defers_to_the_existing_agent():
    assert compile_catalog_question("Show budget claims for Germany.", CATALOG) is None
    assert compile_catalog_question(
        "Show budget claims for the budget plan limited to customer Example.", CATALOG,
    ) is None
    assert compile_catalog_question(
        "Show budget claims for the budget plan. Sort by weather in ascending order.", CATALOG,
    ) is None



def test_unscoped_query_uses_unique_live_member_labels():
    assert compile_catalog_question("What was Forecast.forecastClaims by country?", CATALOG) == {
        "measures": ["Forecast.forecastClaims"], "dimensions": ["Country.countryName"],
    }


def test_distinct_values_and_answer_use_returned_cells():
    from agent.services.catalog_context import catalog_answer, dimension_listing
    query = dimension_listing("List distinct Country.countryName", CATALOG)
    assert query == {"dimensions": ["Country.countryName"], "order": {"Country.countryName": "asc"}}
    answer, _, _ = catalog_answer([{"Country.countryName": "Germany"}], query, CATALOG)
    assert "Germany" in answer and "Budget" not in answer
