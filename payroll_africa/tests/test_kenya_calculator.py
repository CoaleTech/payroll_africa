import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock

from payroll_africa.calculators.kenya import KenyaCalculator


def make_settings():
	"""Create mock Kenya Payroll Settings (SHIF/AHL/PAYE 2025; NSSF Year 4, Feb 2026)."""
	settings = MagicMock()
	settings.shif_rate = 2.75
	settings.shif_minimum = 300
	settings.ahl_employee_rate = 1.5
	settings.ahl_employer_rate = 1.5
	settings.nssf_tier1_rate = 6
	settings.nssf_tier1_cap = 540
	settings.nssf_tier1_upper_limit = 9000
	settings.nssf_tier2_rate = 6
	settings.nssf_tier2_cap = 5940
	settings.nita_amount = 50
	settings.personal_relief = 2400
	settings.insurance_relief_rate = 15
	settings.insurance_relief_cap = 5000
	# Monthly bands as stored in Kenya Payroll Settings (note the KES 1 gaps in from_amount).
	settings.paye_bands = [
		SimpleNamespace(from_amount=0, to_amount=24000, rate=10),
		SimpleNamespace(from_amount=24001, to_amount=32333, rate=25),
		SimpleNamespace(from_amount=32334, to_amount=500000, rate=30),
		SimpleNamespace(from_amount=500001, to_amount=800000, rate=32.5),
		SimpleNamespace(from_amount=800001, to_amount=0, rate=35),
	]
	return settings


def make_row(component, amount, **flags):
	row = dict(
		salary_component=component,
		amount=amount,
		is_tax_applicable=0,
		statistical_component=0,
		exempted_from_income_tax=0,
		variable_based_on_taxable_salary=0,
	)
	row.update(flags)
	return SimpleNamespace(**row)


def make_salary_slip(gross_pay, basic_pay=None, earnings=None, deductions=None):
	"""Create mock Salary Slip; earnings default to one taxable Basic Salary row equal to gross."""
	slip = MagicMock()
	slip.gross_pay = gross_pay
	if earnings is None:
		earnings = [make_row("Basic Salary", basic_pay if basic_pay is not None else gross_pay, is_tax_applicable=1)]
	slip.earnings = earnings
	slip.deductions = deductions or []
	return slip


def get_amount(results, key):
	return round(results[key]["amount"], 2)


class TestKenyaCalculator(unittest.TestCase):

	def setUp(self):
		self.settings = make_settings()
		self.calculator = KenyaCalculator(self.settings)

	def test_nssf_tier1_only(self):
		"""Gross 9,000 - all within Tier I (LEL)."""
		slip = make_salary_slip(9000)
		results = self.calculator.compute(slip)

		# Tier I: 9000 * 6% = 540 (at cap); Tier II: 0
		self.assertEqual(get_amount(results, "NSSF Employee"), 540.0)
		self.assertEqual(get_amount(results, "NSSF Employer"), 540.0)
		self.assertFalse(results["NSSF Employee"]["is_employer_only"])
		self.assertTrue(results["NSSF Employer"]["is_employer_only"])

	def test_nssf_with_tier2(self):
		"""Gross 30,000 - Tier I capped + partial Tier II."""
		slip = make_salary_slip(30000)
		results = self.calculator.compute(slip)

		# Tier I: 540 (cap); Tier II: (30000 - 9000) * 6% = 1260 (below cap 5940)
		self.assertEqual(get_amount(results, "NSSF Employee"), 1800.0)
		self.assertEqual(get_amount(results, "NSSF Employer"), 1800.0)

	def test_nssf_mid_band(self):
		"""Gross 50,000 - Tier II accruing, below its cap."""
		slip = make_salary_slip(50000)
		results = self.calculator.compute(slip)

		# Tier I: 540 (cap); Tier II: (50000 - 9000) * 6% = 2460 (below cap 5940)
		self.assertEqual(get_amount(results, "NSSF Employee"), 3000.0)
		self.assertEqual(get_amount(results, "NSSF Employer"), 3000.0)

	def test_nssf_both_tiers_capped(self):
		"""Gross 150,000 - both tiers at their caps (max NSSF 6,480)."""
		slip = make_salary_slip(150000)
		results = self.calculator.compute(slip)

		# Tier I: 540 (cap); Tier II: capped at 5940 -> total 6480
		self.assertEqual(get_amount(results, "NSSF Employee"), 6480.0)
		self.assertEqual(get_amount(results, "NSSF Employer"), 6480.0)

	def test_shif_normal(self):
		"""SHIF at 2.75% of gross."""
		slip = make_salary_slip(50000)
		results = self.calculator.compute(slip)

		# 50000 * 2.75% = 1375
		self.assertEqual(get_amount(results, "SHIF"), 1375.0)
		self.assertFalse(results["SHIF"]["is_employer_only"])

	def test_shif_minimum(self):
		"""SHIF should not go below minimum."""
		slip = make_salary_slip(5000)
		results = self.calculator.compute(slip)

		# 5000 * 2.75% = 137.5, but minimum is 300
		self.assertEqual(get_amount(results, "SHIF"), 300.0)

	def test_shif_zero_gross(self):
		"""SHIF should be 0 when gross is 0."""
		slip = make_salary_slip(0)
		results = self.calculator.compute(slip)
		self.assertEqual(get_amount(results, "SHIF"), 0.0)

	def test_housing_levy(self):
		"""Housing Levy at 1.5% each for employee and employer."""
		slip = make_salary_slip(100000)
		results = self.calculator.compute(slip)

		# 100000 * 1.5% = 1500
		self.assertEqual(get_amount(results, "Housing Levy"), 1500.0)
		self.assertEqual(get_amount(results, "Employer Housing Levy"), 1500.0)
		self.assertFalse(results["Housing Levy"]["is_employer_only"])
		self.assertTrue(results["Employer Housing Levy"]["is_employer_only"])

	def test_nita(self):
		"""NITA is flat KES 50 employer-only."""
		slip = make_salary_slip(100000)
		results = self.calculator.compute(slip)

		self.assertEqual(get_amount(results, "NITA"), 50.0)
		self.assertTrue(results["NITA"]["is_employer_only"])

	def test_full_computation_50k(self):
		"""Full computation for KES 50,000 gross."""
		slip = make_salary_slip(50000)
		results = self.calculator.compute(slip)

		# NSSF: Tier I 540 (cap) + Tier II (50000-9000)*6%=2460 = 3000
		self.assertEqual(get_amount(results, "NSSF Employee"), 3000.0)

		# SHIF: 50000 * 2.75% = 1375
		self.assertEqual(get_amount(results, "SHIF"), 1375.0)

		# Housing Levy: 50000 * 1.5% = 750
		self.assertEqual(get_amount(results, "Housing Levy"), 750.0)
		self.assertEqual(get_amount(results, "Employer Housing Levy"), 750.0)

		# NITA: 50
		self.assertEqual(get_amount(results, "NITA"), 50.0)

		# Total employee deductions (before PAYE): 3000 + 1375 + 750 = 5125
		employee_deductions = sum(
			v["amount"] for k, v in results.items() if not v["is_employer_only"] and k != "PAYE"
		)
		self.assertEqual(round(employee_deductions, 2), 5125.0)

	def test_all_components_present(self):
		"""All expected components should be in results."""
		slip = make_salary_slip(50000)
		results = self.calculator.compute(slip)

		expected = {
			"NSSF Employee",
			"NSSF Employer",
			"SHIF",
			"Housing Levy",
			"Employer Housing Levy",
			"NITA",
			"PAYE",
		}
		self.assertEqual(set(results.keys()), expected)
		self.assertFalse(results["PAYE"]["is_employer_only"])

	# --- PAYE -------------------------------------------------------------

	def test_paye_live_dry_run_case(self):
		"""Gross 90,126.61: whole-shilling NSSF/SHIF/AHL (5,408 / 2,478 / 1,352), taxable 80,888.61, less 2,400 and SHIF relief 371.70."""
		results = self.calculator.compute(make_salary_slip(90126.61))

		self.assertEqual(get_amount(results, "NSSF Employee"), 5408)
		self.assertEqual(get_amount(results, "SHIF"), 2478)
		self.assertEqual(get_amount(results, "Housing Levy"), 1352)
		self.assertAlmostEqual(results["PAYE"]["amount"], 16278.23, delta=0.01)

	def test_paye_nil_below_first_band(self):
		"""Taxable 22,437.50: band tax 2,243.75 is wiped out by personal relief."""
		results = self.calculator.compute(make_salary_slip(25000))
		self.assertEqual(results["PAYE"]["amount"], 0)

	def test_paye_nil_on_zero_gross(self):
		self.assertEqual(self.calculator.compute(make_salary_slip(0))["PAYE"]["amount"], 0)

	def test_paye_second_band(self):
		"""Gross 30,000: taxable 26,925 -> 3,131.25 - 2,400 - 123.75 insurance relief."""
		results = self.calculator.compute(make_salary_slip(30000))
		self.assertAlmostEqual(results["PAYE"]["amount"], 607.50, delta=0.01)

	def test_paye_32_5_percent_band(self):
		"""Gross 700,000: taxable 663,770 reaches the 32.5% band."""
		results = self.calculator.compute(make_salary_slip(700000))
		self.assertAlmostEqual(results["PAYE"]["amount"], 192721.10, delta=0.01)

	def test_paye_35_percent_band_with_insurance_relief_cap(self):
		"""Gross 1,300,000: 35% band; 15% of SHIF (5,362.50) is capped at 5,000."""
		results = self.calculator.compute(make_salary_slip(1300000))
		self.assertAlmostEqual(results["PAYE"]["amount"], 388277.85, delta=0.01)

	def test_paye_bands_are_contiguous(self):
		"""Taxable exactly on a band edge is taxed once, with no KES 1 gap at the next from_amount."""
		self.assertAlmostEqual(
			self.calculator._compute_paye(32333, insurance_premium=0), 2400 + 8333 * 0.25 - 2400, places=2
		)

	def test_paye_uses_only_tax_applicable_earnings(self):
		"""A non-taxable allowance raises gross (and NSSF/SHIF/AHL) but not taxable pay."""
		earnings = [
			make_row("Basic Salary", 80000, is_tax_applicable=1),
			make_row("Reimbursement", 20000, is_tax_applicable=0),
		]
		taxed = self.calculator.compute(make_salary_slip(100000, earnings=earnings))["PAYE"]["amount"]
		all_taxable = self.calculator.compute(make_salary_slip(100000))["PAYE"]["amount"]
		self.assertLess(taxed, all_taxable)

	def test_paye_taxes_gross_when_no_earning_is_flagged_taxable(self):
		"""Kimzone-style structures leave Is Tax Applicable off; PAYE must not collapse to 0."""
		unflagged = [make_row("Basic Salary", 90126.61)]
		paye = self.calculator.compute(make_salary_slip(90126.61, earnings=unflagged))["PAYE"]["amount"]
		self.assertAlmostEqual(paye, 16278.23, delta=0.01)

	def test_paye_honours_other_exempt_deductions(self):
		"""A pre-tax deduction the calculator does not compute (e.g. pension) reduces taxable pay."""
		plain = self.calculator.compute(make_salary_slip(100000))["PAYE"]["amount"]
		pension = make_row("Pension", 10000, exempted_from_income_tax=1)
		with_pension = self.calculator.compute(make_salary_slip(100000, deductions=[pension]))["PAYE"]["amount"]
		self.assertAlmostEqual(plain - with_pension, 10000 * 0.30, delta=0.01)

	def test_paye_reuses_existing_tax_row_name(self):
		"""A slip that already carries a variable-tax row under another name gets PAYE on that row."""
		legacy = make_row("Income Tax", 0, variable_based_on_taxable_salary=1)
		results = self.calculator.compute(make_salary_slip(50000, deductions=[legacy]))
		self.assertIn("Income Tax", results)
		self.assertNotIn("PAYE", results)


if __name__ == "__main__":
	unittest.main()
