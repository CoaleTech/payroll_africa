from frappe.utils import flt

from payroll_africa.calculators.base import BaseCalculator


class KenyaCalculator(BaseCalculator):
	"""Kenya statutory deduction calculator (2025 rates)."""

	def compute(self, salary_slip):
		gross = self.get_gross_pay(salary_slip)
		results = {}

		# 1. NSSF Employee (deducted before PAYE - exempted_from_income_tax=1)
		nssf = self._compute_nssf(gross)
		results["NSSF Employee"] = {"amount": nssf["employee"], "is_employer_only": False}

		# 2. SHIF (deducted before PAYE)
		shif_rate = flt(self.settings.shif_rate) / 100
		shif_min = flt(self.settings.shif_minimum)
		shif = flt(max(gross * shif_rate, shif_min), 0) if gross > 0 else 0
		results["SHIF"] = {"amount": shif, "is_employer_only": False}

		# 3. Housing Levy - employee portion only (deducted before PAYE per 2025 rules)
		emp_ahl = flt(gross * (flt(self.settings.ahl_employee_rate) / 100), 0)
		results["Housing Levy"] = {"amount": emp_ahl, "is_employer_only": False}

		# 4. PAYE - computed here, not by HRMS. HRMS evaluates its variable-tax component
		# before this engine fills the statutory rows, so it never sees them as exempt, and
		# it annualises over the remaining payroll period, which distorts a mid-year start.
		# Kenya PAYE is a plain monthly computation, and Kenya Payroll Settings is the
		# single source of truth for bands and reliefs (the Income Tax Slab is not used for
		# the amount, so personal relief is applied exactly once, here).
		pre_tax = [flt(nssf["employee"], 2), flt(shif, 2), flt(emp_ahl, 2)]
		taxable = self._get_taxable_pay(salary_slip, gross) - sum(pre_tax) - self._other_exempt_deductions(
			salary_slip
		)
		results[self._get_paye_component(salary_slip)] = {
			"amount": self._compute_paye(taxable, insurance_premium=flt(shif, 2)),
			"is_employer_only": False,
		}

		# Employer-only components
		results["NSSF Employer"] = {"amount": nssf["employer"], "is_employer_only": True}

		empr_ahl = flt(gross * (flt(self.settings.ahl_employer_rate) / 100), 0)
		results["Employer Housing Levy"] = {"amount": empr_ahl, "is_employer_only": True}

		nita = flt(self.settings.nita_amount)
		if nita > 0:
			results["NITA"] = {"amount": nita, "is_employer_only": True}

		return results

	def _get_taxable_pay(self, salary_slip, gross):
		"""Sum of tax-applicable earnings; gross when none is flagged (e.g. a structure that
		leaves Is Tax Applicable off and taxes through its own formula)."""
		taxable = sum(flt(r.amount) for r in salary_slip.earnings or [] if r.is_tax_applicable and not r.statistical_component)
		return taxable or gross

	def _other_exempt_deductions(self, salary_slip):
		"""Pre-tax deductions on the slip that this calculator does not compute (e.g. a pension row)."""
		own = {"NSSF Employee", "SHIF", "Housing Levy"}
		return sum(
			flt(r.amount)
			for r in salary_slip.deductions or []
			if r.exempted_from_income_tax and not r.statistical_component and r.salary_component not in own
		)

	def _get_paye_component(self, salary_slip):
		"""Reuse the slip's existing tax row (any name) so PAYE is never posted twice."""
		for row in salary_slip.deductions or []:
			if row.variable_based_on_taxable_salary:
				return row.salary_component
		return "PAYE"

	def _compute_paye(self, taxable, insurance_premium=0):
		"""Monthly PAYE on `taxable` pay using Kenya Payroll Settings bands.

		Bands are treated as contiguous (each starts where the previous one ends); the
		KES 1 gaps in the stored from_amount values are display artefacts. Personal and
		insurance relief are TAX CREDITS (KRA), not income deductions. Insurance relief
		is insurance_relief_rate % of the premium (SHIF) capped at insurance_relief_cap.
		"""
		if taxable <= 0:
			return 0

		tax = 0
		lower = 0
		for band in self.settings.paye_bands or []:
			upper = flt(band.to_amount)
			top = min(taxable, upper) if upper else taxable
			tax += (top - lower) * flt(band.rate) / 100
			if not upper or taxable <= upper:
				break
			lower = upper

		insurance_relief = min(
			flt(insurance_premium) * flt(self.settings.insurance_relief_rate) / 100,
			flt(self.settings.insurance_relief_cap),
		)
		return flt(max(tax - flt(self.settings.personal_relief) - insurance_relief, 0), 2)

	def _compute_nssf(self, gross):
		"""Compute NSSF Tier I + Tier II per NSSF Act 2013 (2025 rates).

		Tier I: rate% of gross up to LEL, capped at nssf_tier1_cap.
		Tier II: rate% of gross above LEL, capped at nssf_tier2_cap.
		Employer contribution mirrors employee in both tiers.
		"""
		s = self.settings

		tier1_rate = flt(s.nssf_tier1_rate) / 100
		tier2_rate = flt(s.nssf_tier2_rate) / 100
		lel = flt(s.nssf_tier1_upper_limit)   # Lower Earnings Limit
		tier1_cap = flt(s.nssf_tier1_cap)     # Max Tier I contribution
		tier2_cap = flt(s.nssf_tier2_cap)     # Max Tier II contribution

		# Tier I: rate of earnings up to LEL, subject to cap
		tier1_base = min(gross, lel) if gross > 0 else 0
		tier1 = min(tier1_base * tier1_rate, tier1_cap) if tier1_cap else tier1_base * tier1_rate

		# Tier II: rate of earnings above LEL, subject to cap
		tier2_base = max(gross - lel, 0) if gross > 0 else 0
		tier2 = min(tier2_base * tier2_rate, tier2_cap) if tier2_cap else tier2_base * tier2_rate

		total = flt(tier1 + tier2, 0)  # payslips round NSSF to whole shillings
		return {
			"employee": total,
			"employer": total,  # employer matches employee
		}
