#!/usr/bin/env python3
"""
CFO Dashboard - Insurance Data Generators
Generates realistic insurance data for Budget, Forecast, and Variance cubes
"""

import random
import math
from datetime import date, datetime, timedelta
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field
from faker import Faker
import numpy as np

fake = Faker()

# =============================================================================
# CONFIGURATION CLASSES
# =============================================================================

@dataclass
class GenerationConfig:
    """Configuration for data generation"""
    scale_factor: float = 1.0
    seed: int = 42

    # Customer distribution
    customers_total: int = 500
    customers_by_region: Dict[str, int] = field(default_factory=lambda: {"USA": 250, "Europe": 250})
    customers_by_segment: Dict[str, int] = field(default_factory=lambda: {
        "Retail": 200, "SME": 150, "Corporate": 100, "Enterprise": 30, "Affinity": 20
    })

    # Policy configuration
    policies_per_customer_avg: float = 3.0
    policies_max_per_customer: int = 10
    policies_by_business_line: Dict[str, float] = field(default_factory=lambda: {
        "Health": 0.35, "Motor & Fleet": 0.45, "Travel": 0.20
    })

    # Budget configuration
    budget_base_premium_range: Dict[str, Tuple[float, float]] = field(default_factory=lambda: {
        "Health": (500, 50000),
        "Motor & Fleet": (800, 100000),
        "Travel": (50, 5000)
    })
    budget_loss_ratio_target: Dict[str, float] = field(default_factory=lambda: {
        "Health": 0.72, "Motor & Fleet": 0.78, "Travel": 0.45
    })
    budget_new_business_rate: float = 0.15
    budget_portfolio_growth: float = 0.08
    budget_quarterly_adjustment: float = 0.02

    # Forecast configuration
    forecast_trend: float = 0.03
    forecast_seasonality: Dict[str, List[float]] = field(default_factory=lambda: {
        "Health": [1.0, 1.02, 1.05, 1.03, 1.02, 0.98, 0.97, 0.98, 1.02, 1.03, 1.02, 1.0],
        "Motor & Fleet": [1.1, 1.0, 1.05, 1.0, 0.95, 0.9, 0.85, 0.9, 1.0, 1.05, 1.1, 1.15],
        "Travel": [0.8, 0.85, 1.1, 1.3, 1.4, 1.2, 1.1, 1.0, 1.1, 1.3, 1.0, 1.5]
    })
    forecast_noise: float = 0.05
    forecast_reforecast_adj: float = 0.02

    # Variance configuration
    variance_accuracy: float = 0.95
    variance_claim_seasonality: Dict[str, List[float]] = field(default_factory=lambda: {
        "Health": [1.0, 1.05, 1.1, 1.05, 1.0, 0.95, 0.9, 0.95, 1.0, 1.05, 1.0, 1.05],
        "Motor & Fleet": [1.2, 1.1, 1.0, 0.95, 0.9, 0.85, 0.8, 0.85, 0.95, 1.0, 1.1, 1.2],
        "Travel": [0.5, 0.6, 1.2, 1.5, 1.8, 1.3, 1.2, 1.0, 1.3, 1.6, 0.8, 1.0]
    })
    variance_provision_rate: float = 0.12
    variance_outstanding_rate: float = 0.08


# =============================================================================
# DIMENSION DATA CLASSES
# =============================================================================

@dataclass
class DimensionData:
    """Container for all dimension reference data"""
    countries: List[Dict] = field(default_factory=list)
    companies: List[Dict] = field(default_factory=list)
    customers: List[Dict] = field(default_factory=list)
    account_managers: List[Dict] = field(default_factory=list)
    business_units: List[Dict] = field(default_factory=list)
    business_lines: List[Dict] = field(default_factory=list)
    offices: List[Dict] = field(default_factory=list)
    policies: List[Dict] = field(default_factory=list)
    revenue_types: List[Dict] = field(default_factory=list)
    business_types: List[Dict] = field(default_factory=list)
    specialties: List[Dict] = field(default_factory=list)
    product_specialties: List[Dict] = field(default_factory=list)
    market_specialties: List[Dict] = field(default_factory=list)
    segments: List[Dict] = field(default_factory=list)
    loss_reasons: List[Dict] = field(default_factory=list)
    frequencies: List[Dict] = field(default_factory=list)
    budget_versions: List[Dict] = field(default_factory=list)
    budget_references: List[Dict] = field(default_factory=list)
    forecast_versions: List[Dict] = field(default_factory=list)
    forecast_references: List[Dict] = field(default_factory=list)
    variance_references: List[Dict] = field(default_factory=list)
    close_periods: List[Dict] = field(default_factory=list)
    adjustments: List[Dict] = field(default_factory=list)
    settled: List[Dict] = field(default_factory=list)
    active_close: List[Dict] = field(default_factory=list)
    entities: List[Dict] = field(default_factory=list)
    dates: List[Dict] = field(default_factory=list)
    allocation_dates: List[Dict] = field(default_factory=list)


# =============================================================================
# UTILITY FUNCTIONS
# =============================================================================

def weighted_choice(choices: Dict[Any, float]) -> Any:
    """Select a random choice based on weights"""
    total = sum(choices.values())
    r = random.uniform(0, total)
    upto = 0
    for choice, weight in choices.items():
        if upto + weight >= r:
            return choice
        upto += weight
    return list(choices.keys())[-1]

def lognormal_sample(mean: float, sigma: float, min_val: float = 0, max_val: float = float('inf')) -> float:
    """Sample from log-normal distribution with bounds"""
    val = np.random.lognormal(mean, sigma)
    return max(min_val, min(max_val, val))

def seasonal_factor(seasonality: List[float], month: int) -> float:
    """Get seasonal factor for a given month (1-12)"""
    return seasonality[(month - 1) % 12]

def trend_factor(base_date: date, reference_date: date, annual_trend: float) -> float:
    """Calculate trend factor based on time difference"""
    days_diff = (base_date - reference_date).days
    years_diff = days_diff / 365.25
    return (1 + annual_trend) ** years_diff


# =============================================================================
# MAIN GENERATOR CLASS
# =============================================================================

class InsuranceDataGenerator:
    """Main generator for insurance data across all cubes"""

    def __init__(self, config: GenerationConfig = None):
        self.config = config or GenerationConfig()
        random.seed(self.config.seed)
        np.random.seed(self.config.seed)
        self.dimensions = DimensionData()
        self._load_reference_data()

    def _load_reference_data(self):
        """Load reference data from database or use defaults"""
        # This would typically load from the database
        # For now, we'll use the seed data as reference
        pass

    def set_dimensions(self, dimensions: DimensionData):
        """Set dimension reference data"""
        self.dimensions = dimensions

    # -------------------------------------------------------------------------
    # POLICY GENERATION
    # -------------------------------------------------------------------------

    def generate_policies_for_customer(self, customer: Dict,
                                        start_date: date = date(2020, 1, 1),
                                        end_date: date = date(2024, 12, 31)) -> List[Dict]:
        """Generate policies for a single customer"""
        policies = []

        # Determine number of policies
        n_policies = min(
            max(1, int(np.random.poisson(self.config.policies_per_customer_avg))),
            self.config.policies_max_per_customer
        )

        # Get business lines for this customer based on segment
        segment = customer.get('segment_id', 1)
        bl_weights = self.config.policies_by_business_line.copy()

        # Adjust weights by segment
        if segment == 1:  # Retail - more personal lines
            bl_weights["Health"] = 0.4
            bl_weights["Motor & Fleet"] = 0.4
            bl_weights["Travel"] = 0.2
        elif segment in [2, 3]:  # SME/Corporate - more commercial
            bl_weights["Health"] = 0.3
            bl_weights["Motor & Fleet"] = 0.5
            bl_weights["Travel"] = 0.2
        elif segment == 4:  # Enterprise - heavy commercial
            bl_weights["Health"] = 0.25
            bl_weights["Motor & Fleet"] = 0.6
            bl_weights["Travel"] = 0.15

        for i in range(n_policies):
            bl_name = weighted_choice(bl_weights)
            bl = next((b for b in self.dimensions.business_lines if b['bl_name'] == bl_name), None)
            if not bl:
                continue

            # Inception date
            days_range = (end_date - start_date).days
            inception = start_date + timedelta(days=random.randint(0, max(0, days_range - 365)))

            # Expiry date (1 year typically)
            expiry = inception + timedelta(days=365)

            # Premium based on business line and customer segment
            base_range = self.config.budget_base_premium_range.get(bl_name, (1000, 10000))
            segment_multiplier = {1: 0.5, 2: 2.0, 3: 10.0, 4: 50.0, 5: 3.0}.get(segment, 1.0)
            premium = lognormal_sample(
                math.log(base_range[1] * segment_multiplier),
                0.8,
                base_range[0] * segment_multiplier,
                base_range[1] * segment_multiplier * 10
            )

            policy = {
                'policy_number': f"POL-{customer['customer_code']}-{i+1:04d}",
                'policy_type': bl_name,
                'customer_id': customer['customer_id'],
                'business_line_id': bl['bl_id'],
                'business_unit_id': customer.get('business_unit_id') or
                                   random.choice(self.dimensions.business_units)['bu_id'],
                'office_id': random.choice(self.dimensions.offices)['office_id'],
                'inception_date': inception,
                'expiry_date': expiry,
                'renewal_date': expiry,
                'premium_amount': round(premium, 2),
                'sum_insured': round(premium * random.uniform(50, 200), 2),
                'currency_code': customer.get('currency_code', 'USD'),
                'status': weighted_choice({'Active': 0.85, 'Lapsed': 0.10, 'Cancelled': 0.03, 'Expired': 0.02}),
                'distribution_channel': weighted_choice({'Direct': 0.3, 'Broker': 0.5, 'Agent': 0.15, 'Digital': 0.05})
            }
            policies.append(policy)

        return policies

    # -------------------------------------------------------------------------
    # BUDGET DATA GENERATION
    # -------------------------------------------------------------------------

    def generate_budget_data(self,
                             budget_version_id: int,
                             fiscal_year: int,
                             policies: List[Dict],
                             date_dimension: List[Dict]) -> List[Dict]:
        """Generate budget fact data for a specific version and year"""
        budget_records = []

        # Filter policies active during fiscal year
        fy_start = date(fiscal_year, 1, 1)
        fy_end = date(fiscal_year, 12, 31)

        active_policies = [
            p for p in policies
            if p['inception_date'] <= fy_end and p['expiry_date'] >= fy_start
        ]

        for policy in active_policies:
            # Get business line
            bl = next((b for b in self.dimensions.business_lines if b['bl_id'] == policy['business_line_id']), None)
            if not bl:
                continue

            bl_name = bl['bl_name']
            base_premium = policy['premium_amount']

            # Generate monthly budget entries
            for month in range(1, 13):
                month_date = date(fiscal_year, month, 1)
                date_id = int(month_date.strftime('%Y%m%d'))

                # Seasonal adjustment
                season_factor = seasonal_factor(
                    self.config.forecast_seasonality.get(bl_name, [1.0]*12),
                    month
                )

                # Growth trend
                trend = trend_factor(month_date, date(2020, 1, 1), self.config.budget_portfolio_growth)

                # Monthly premium
                monthly_premium = base_premium / 12 * season_factor * trend

                # Budget build-up calculations
                actual = monthly_premium * random.uniform(0.95, 1.05)
                deferrals = actual * random.uniform(0.02, 0.08)
                starting_budget = actual + deferrals

                # Loss adjustments
                loss_ratio_target = self.config.budget_loss_ratio_target.get(bl_name, 0.7)
                loss = starting_budget * loss_ratio_target * random.uniform(0.8, 1.2)
                unit_transfer = loss * random.uniform(0.05, 0.15)
                net_loss = loss - unit_transfer

                # Portfolio adjustments
                timing = starting_budget * random.uniform(-0.03, 0.03)
                fluctuation = starting_budget * random.uniform(-0.02, 0.02)
                other_adj = starting_budget * random.uniform(-0.01, 0.01)
                portfolio_one_off = starting_budget * random.uniform(-0.02, 0.02) if random.random() < 0.1 else 0

                portfolio_adj = timing + fluctuation + other_adj + portfolio_one_off

                # New business
                new_biz_rate = self.config.budget_new_business_rate
                new_biz_one_off = starting_budget * new_biz_rate * random.uniform(0.3, 0.7)
                recurring_new_biz = starting_budget * new_biz_rate * random.uniform(0.7, 1.0)
                new_business = new_biz_one_off + recurring_new_biz

                # Final budget
                total_portfolio = starting_budget + net_loss + portfolio_adj + new_business
                monthly_adj = total_portfolio * random.uniform(-0.01, 0.01)
                total_budget = total_portfolio + monthly_adj
                monthly_budget_total = total_budget / 12

                # Base measures
                amount = monthly_premium
                prior_year_one_off = amount * random.uniform(0.01, 0.05) if month == 1 else 0
                termination = amount * random.uniform(0.02, 0.08)
                last_record = 1 if month == 12 else 0

                # Determine dimension keys
                budget_record = {
                    'date_id': date_id,
                    'allocation_date_id': self._get_allocation_date_id(date_id, 'Accrual'),
                    'country_id': policy.get('country_id', 1),
                    'company_id': policy.get('company_id', 1),
                    'customer_id': policy['customer_id'],
                    'account_manager_id': policy.get('account_manager_id', 1),
                    'business_unit_id': policy.get('business_unit_id', 1),
                    'business_line_id': policy['business_line_id'],
                    'office_id': policy.get('office_id', 1),
                    'policy_id': policy['policy_id'],
                    'revenue_type_id': self._get_revenue_type_id('GWP'),
                    'business_type_id': self._get_business_type_id('RNW' if random.random() > 0.2 else 'NB'),
                    'specialty_id': self._get_specialty_id(bl_name),
                    'product_specialty_id': self._get_product_specialty_id(bl_name),
                    'market_specialty_id': self._get_market_specialty_id(policy),
                    'segment_id': policy.get('segment_id', 1),
                    'loss_reason_id': self._get_loss_reason_id() if net_loss > 0 else None,
                    'frequency_id': self._get_frequency_id('MTH'),
                    'budget_version_id': budget_version_id,
                    'budget_reference_id': self._get_budget_reference_id('BASE'),
                    'entity_id': policy.get('entity_id', 1),
                    # Measures
                    'amount': round(amount, 4),
                    'prior_year_one_off': round(prior_year_one_off, 4),
                    'termination': round(termination, 4),
                    'last_record': last_record,
                    'actual': round(actual, 4),
                    'deferrals': round(deferrals, 4),
                    'starting_budget': round(starting_budget, 4),
                    'loss': round(loss, 4),
                    'unit_transfer': round(unit_transfer, 4),
                    'net_loss': round(net_loss, 4),
                    'timing': round(timing, 4),
                    'fluctuation': round(fluctuation, 4),
                    'other_adjustments': round(other_adj, 4),
                    'portfolio_one_off': round(portfolio_one_off, 4),
                    'new_business_one_off': round(new_biz_one_off, 4),
                    'recurring_new_business': round(recurring_new_biz, 4),
                    'new_business': round(new_business, 4),
                    'total_portfolio': round(total_portfolio, 4),
                    'total_budget': round(total_budget, 4),
                    'monthly_adjustment': round(monthly_adj, 4),
                    'monthly_budget_total': round(monthly_budget_total, 4),
                    'batch_id': f"BUDGET_{fiscal_year}_{budget_version_id}",
                    'source_system': 'BUDGET_SYSTEM',
                    'load_type': 'INCREMENTAL'
                }
                budget_records.append(budget_record)

        return budget_records

    # -------------------------------------------------------------------------
    # FORECAST DATA GENERATION
    # -------------------------------------------------------------------------

    def generate_forecast_data(self,
                               forecast_version_id: int,
                               fiscal_year: int,
                               forecast_month: int,
                               policies: List[Dict],
                               budget_data: List[Dict]) -> List[Dict]:
        """Generate forecast fact data"""
        forecast_records = []

        # Create budget lookup for total_budget
        budget_lookup = {}
        for b in budget_data:
            key = (b['policy_id'], b['date_id'])
            budget_lookup[key] = b['total_budget']

        for policy in policies:
            bl = next((b for b in self.dimensions.business_lines if b['bl_id'] == policy['business_line_id']), None)
            if not bl:
                continue

            bl_name = bl['bl_name']
            base_premium = policy['premium_amount']

            # Generate for remaining months of fiscal year
            for month in range(forecast_month, 13):
                month_date = date(fiscal_year, month, 1)
                date_id = int(month_date.strftime('%Y%m%d'))

                # Forecast factors
                season_factor = seasonal_factor(
                    self.config.forecast_seasonality.get(bl_name, [1.0]*12),
                    month
                )
                trend = trend_factor(month_date, date(2020, 1, 1), self.config.forecast_trend)
                noise = random.uniform(1 - self.config.forecast_noise, 1 + self.config.forecast_noise)

                # Re-forecast adjustment (gets more accurate as year progresses)
                months_elapsed = month - forecast_month
                reforecast_adj = 1 + (self.config.forecast_reforecast_adj * months_elapsed *
                                     (1 if random.random() > 0.5 else -1))

                monthly_forecast = base_premium / 12 * season_factor * trend * noise * reforecast_adj

                # Get budget for this policy/month
                budget_key = (policy['policy_id'], date_id)
                total_budget = budget_lookup.get(budget_key, monthly_forecast * 1.05)

                budget_variance = monthly_forecast - total_budget

                forecast_record = {
                    'date_id': date_id,
                    'allocation_date_id': self._get_allocation_date_id(date_id, 'Accrual'),
                    'country_id': policy.get('country_id', 1),
                    'company_id': policy.get('company_id', 1),
                    'customer_id': policy['customer_id'],
                    'account_manager_id': policy.get('account_manager_id', 1),
                    'business_unit_id': policy.get('business_unit_id', 1),
                    'business_line_id': policy['business_line_id'],
                    'office_id': policy.get('office_id', 1),
                    'policy_id': policy['policy_id'],
                    'revenue_type_id': self._get_revenue_type_id('GWP'),
                    'business_type_id': self._get_business_type_id('RNW' if random.random() > 0.2 else 'NB'),
                    'specialty_id': self._get_specialty_id(bl_name),
                    'product_specialty_id': self._get_product_specialty_id(bl_name),
                    'market_specialty_id': self._get_market_specialty_id(policy),
                    'segment_id': policy.get('segment_id', 1),
                    'frequency_id': self._get_frequency_id('MTH'),
                    'forecast_version_id': forecast_version_id,
                    'forecast_reference_id': self._get_forecast_reference_id('BASE'),
                    'entity_id': policy.get('entity_id', 1),
                    # Measures
                    'amount': round(monthly_forecast, 4),
                    'last_record': 1 if month == 12 else 0,
                    'forecast': round(monthly_forecast, 4),
                    'total_budget': round(total_budget, 4),
                    'budget_variance': round(budget_variance, 4),
                    'batch_id': f"FORECAST_{fiscal_year}M{forecast_month:02d}",
                    'source_system': 'FORECAST_SYSTEM',
                    'load_type': 'INCREMENTAL'
                }
                forecast_records.append(forecast_record)

        return forecast_records

    # -------------------------------------------------------------------------
    # VARIANCE DATA GENERATION
    # -------------------------------------------------------------------------

    def generate_variance_data(self,
                               close_period_id: int,
                               fiscal_year: int,
                               month: int,
                               policies: List[Dict],
                               budget_data: List[Dict],
                               forecast_data: List[Dict]) -> List[Dict]:
        """Generate variance fact data"""
        variance_records = []

        # Create lookups
        budget_lookup = {}
        for b in budget_data:
            key = (b['policy_id'], b['date_id'])
            budget_lookup[key] = b

        forecast_lookup = {}
        for f in forecast_data:
            key = (f['policy_id'], f['date_id'])
            forecast_lookup[key] = f

        for policy in policies:
            bl = next((b for b in self.dimensions.business_lines if b['bl_id'] == policy['business_line_id']), None)
            if not bl:
                continue

            bl_name = bl['bl_name']
            base_premium = policy['premium_amount']

            month_date = date(fiscal_year, month, 1)
            date_id = int(month_date.strftime('%Y%m%d'))

            # Get budget and forecast for this policy/month
            budget_key = (policy['policy_id'], date_id)
            budget_rec = budget_lookup.get(budget_key)
            forecast_rec = forecast_lookup.get(budget_key)

            budget_amount = budget_rec['total_budget'] if budget_rec else base_premium / 12
            forecast_amount = forecast_rec['forecast'] if forecast_rec else budget_amount * 1.02

            # Actual generation with variance
            accuracy = self.config.variance_accuracy
            claim_season = seasonal_factor(
                self.config.variance_claim_seasonality.get(bl_name, [1.0]*12),
                month
            )

            # Actual = Budget * Accuracy * Seasonality * Random noise
            actual = budget_amount * accuracy * claim_season * random.uniform(0.95, 1.05)

            # Prior year (simulated)
            prior_year = budget_amount * random.uniform(0.9, 1.1)

            # Variance calculations
            budget_variance = actual - budget_amount
            forecast_variance = actual - forecast_amount
            prior_year_variance = actual - prior_year

            actual_vs_budget = budget_variance
            actual_vs_forecast = forecast_variance
            actual_vs_prior_year = prior_year_variance

            pct_real_vs_budget = (actual / budget_amount * 100) if budget_amount != 0 else 0
            pct_real_vs_forecast = (actual / forecast_amount * 100) if forecast_amount != 0 else 0
            pct_real_vs_prior_year = (actual / prior_year * 100) if prior_year != 0 else 0

            total_budget = budget_amount
            total_forecast = forecast_amount
            total_budget_variance = actual - total_budget
            total_forecast_variance = actual - total_forecast

            # Revenue components
            invoiced = actual * random.uniform(0.95, 1.05)
            provisions = actual * self.config.variance_provision_rate * random.uniform(0.8, 1.2)
            issued = actual * random.uniform(0.9, 1.1)
            period_rev = actual * random.uniform(0.98, 1.02)
            ad_hoc = actual * random.uniform(0, 0.05) if random.random() < 0.1 else 0
            cessions = actual * random.uniform(0.05, 0.15)
            received = actual * random.uniform(0.9, 1.0)
            ceded = actual * random.uniform(0.03, 0.1)
            deferrals = actual * random.uniform(0.02, 0.08)
            allocation = actual * random.uniform(-0.02, 0.02)
            outstanding = actual * self.config.variance_outstanding_rate * random.uniform(0.5, 1.5)
            prov_reversal = provisions * random.uniform(0.1, 0.3) if random.random() < 0.3 else 0
            net_cancel = actual * random.uniform(-0.02, 0.02)

            variance_record = {
                'date_id': date_id,
                'close_period_id': close_period_id,
                'country_id': policy.get('country_id', 1),
                'company_id': policy.get('company_id', 1),
                'customer_id': policy['customer_id'],
                'account_manager_id': policy.get('account_manager_id', 1),
                'business_unit_id': policy.get('business_unit_id', 1),
                'business_line_id': policy['business_line_id'],
                'office_id': policy.get('office_id', 1),
                'policy_id': policy['policy_id'],
                'revenue_type_id': self._get_revenue_type_id('NEP'),
                'business_type_id': self._get_business_type_id('RNW' if random.random() > 0.2 else 'NB'),
                'specialty_id': self._get_specialty_id(bl_name),
                'product_specialty_id': self._get_product_specialty_id(bl_name),
                'market_specialty_id': self._get_market_specialty_id(policy),
                'frequency_id': self._get_frequency_id('MTH'),
                'adjustment_id': self._get_adjustment_id() if random.random() < 0.2 else None,
                'reference_id': self._get_variance_reference_id('ACT'),
                'settled_id': 1 if random.random() > 0.15 else 2,
                'active_close_id': 1,
                'entity_id': policy.get('entity_id', 1),
                # Base measures
                'amount': round(actual, 4),
                'transactions': random.randint(1, 5),
                'last_receipt': round(actual * random.uniform(0.8, 1.0), 4),
                'last_record': 1,
                # Financial measures
                'actual': round(actual, 4),
                'prior_year': round(prior_year, 4),
                'budget': round(budget_amount, 4),
                'total_budget': round(total_budget, 4),
                'forecast': round(forecast_amount, 4),
                'total_forecast': round(total_forecast, 4),
                # Revenue components
                'invoiced': round(invoiced, 4),
                'provisions': round(provisions, 4),
                'issued': round(issued, 4),
                'period_revenue': round(period_rev, 4),
                'ad_hoc': round(ad_hoc, 4),
                'cessions': round(cessions, 4),
                'received': round(received, 4),
                'ceded': round(ceded, 4),
                'deferrals': round(deferrals, 4),
                'allocation': round(allocation, 4),
                'outstanding': round(outstanding, 4),
                'provision_reversal': round(prov_reversal, 4),
                'net_cancellation': round(net_cancel, 4),
                # Variance measures
                'budget_variance': round(budget_variance, 4),
                'forecast_variance': round(forecast_variance, 4),
                'prior_year_variance': round(prior_year_variance, 4),
                'actual_vs_budget': round(actual_vs_budget, 4),
                'actual_vs_forecast': round(actual_vs_forecast, 4),
                'actual_vs_prior_year': round(actual_vs_prior_year, 4),
                'pct_real_vs_budget': round(pct_real_vs_budget, 4),
                'pct_real_vs_forecast': round(pct_real_vs_forecast, 4),
                'pct_real_vs_prior_year': round(pct_real_vs_prior_year, 4),
                'total_budget_variance': round(total_budget_variance, 4),
                'total_forecast_variance': round(total_forecast_variance, 4),
                'batch_id': f"VARIANCE_{fiscal_year}M{month:02d}",
                'source_system': 'VARIANCE_SYSTEM',
                'load_type': 'INCREMENTAL'
            }
            variance_records.append(variance_record)

        return variance_records

    # -------------------------------------------------------------------------
    # HELPER METHODS FOR DIMENSION LOOKUPS
    # -------------------------------------------------------------------------

    def _get_allocation_date_id(self, date_id: int, alloc_type: str) -> int:
        """Get allocation date ID"""
        # In real implementation, query the database
        # For now, return a synthetic ID
        return date_id * 4 + hash(alloc_type) % 4

    def _get_revenue_type_id(self, code: str) -> int:
        rt = next((r for r in self.dimensions.revenue_types if r['revenue_type_code'] == code), None)
        return rt['revenue_type_id'] if rt else 1

    def _get_business_type_id(self, code: str) -> int:
        bt = next((b for b in self.dimensions.business_types if b['business_type_code'] == code), None)
        return bt['business_type_id'] if bt else 1

    def _get_specialty_id(self, bl_name: str) -> int:
        specs = [s for s in self.dimensions.specialties
                 if s.get('business_line_id') == next((b['bl_id'] for b in self.dimensions.business_lines if b['bl_name'] == bl_name), 1)]
        return random.choice(specs)['specialty_id'] if specs else 1

    def _get_product_specialty_id(self, bl_name: str) -> int:
        ps = [p for p in self.dimensions.product_specialties]
        return random.choice(ps)['ps_id'] if ps else 1

    def _get_market_specialty_id(self, policy: Dict) -> int:
        ms = [m for m in self.dimensions.market_specialties]
        return random.choice(ms)['ms_id'] if ms else 1

    def _get_frequency_id(self, code: str) -> int:
        f = next((f for f in self.dimensions.frequencies if f['frequency_code'] == code), None)
        return f['frequency_id'] if f else 1

    def _get_loss_reason_id(self) -> int:
        return random.choice(self.dimensions.loss_reasons)['loss_reason_id'] if self.dimensions.loss_reasons else 1

    def _get_budget_reference_id(self, code: str) -> int:
        br = next((b for b in self.dimensions.budget_references if b['ref_code'] == code), None)
        return br['ref_id'] if br else 1

    def _get_forecast_reference_id(self, code: str) -> int:
        fr = next((f for f in self.dimensions.forecast_references if f['ref_code'] == code), None)
        return fr['ref_id'] if fr else 1

    def _get_variance_reference_id(self, code: str) -> int:
        vr = next((v for v in self.dimensions.variance_references if v['ref_code'] == code), None)
        return vr['ref_id'] if vr else 1

    def _get_adjustment_id(self) -> int:
        return random.choice(self.dimensions.adjustments)['adjustment_id'] if self.dimensions.adjustments else 1


# =============================================================================
# MAIN ENTRY POINT
# =============================================================================

def generate_all_data(config: GenerationConfig = None) -> Tuple[List[Dict], List[Dict], List[Dict], List[Dict]]:
    """Generate complete dataset for all cubes"""
    config = config or GenerationConfig()
    generator = InsuranceDataGenerator(config)

    # This would load actual dimension data from database
    # For now, return empty lists as placeholder
    return [], [], [], []


if __name__ == '__main__':
    # Test generation
    config = GenerationConfig(scale_factor=0.1, seed=42)
    generator = InsuranceDataGenerator(config)

    # Create sample policy
    sample_customer = {
        'customer_id': 1,
        'customer_code': 'CUS-TEST-001',
        'segment_id': 2,
        'account_manager_id': 1,
        'country_id': 1,
        'business_unit_id': 1,
        'office_id': 1,
        'policy_id': 1,
        'entity_id': 1,
        'segment_id': 2
    }

    policies = generator.generate_policies_for_customer(sample_customer)
    print(f"Generated {len(policies)} sample policies")
    for p in policies[:3]:
        print(f"  {p['policy_number']}: {p['policy_type']} - ${p['premium_amount']:,.2f}")