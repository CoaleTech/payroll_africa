"""Kenya Salary Slip end-to-end: HRMS builds the slip, payroll_africa fills statutory rows and PAYE.

Needs a bench site with ERPNext + HRMS + payroll_africa installed and a Kenya/KES company:

    bench --site <test-site> run-tests --module payroll_africa.tests.test_kenya_salary_slip

Everything is created inside the test transaction and rolled back by FrappeTestCase.
"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt

COMPANY = "_Test Kimzone Co"
STRUCTURE = "_PA Kenya Test Structure"
PERIOD = "_PA Kenya Test 2026"
POSTING_DATE = "2026-02-28"  # Feb 2026, 28 days
STATUTORY = ("NSSF Employee", "SHIF", "Housing Levy", "PAYE")

# (gross, NSSF, SHIF, AHL, PAYE) worked by hand from the KRA monthly bands
# 24,000@10% / 32,333@25% / 500,000@30% / 800,000@32.5% / above@35%,
# less personal relief 2,400 and insurance relief min(15% of SHIF, 5,000).
CASES = {
	"live_dry_run": (90126.61, 5408, 2478, 1352, 16278.23),
	"below_first_band": (25000, 1500, 688, 375, 0),
	"payslip_58091": (58091, 3485, 1598, 871, 7784.75),
	"second_band": (30000, 1800, 825, 450, 607.50),
	"shif_minimum": (5000, 300, 300, 75, 0),
	"nssf_capped": (150000, 6480, 4125, 2250, 32908.10),
	"band_32_5": (700000, 6480, 19250, 10500, 192721.10),
	"band_35_insurance_capped": (1300000, 6480, 35750, 19500, 388277.85),
}


class TestKenyaSalarySlip(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")

		settings = frappe.get_doc("Payroll Africa Settings")
		settings.enabled = 1
		settings.enable_kenya = 1
		settings.save()

		kps = frappe.get_doc("Kenya Payroll Settings")
		kps.update(
			{
				"personal_relief": 2400,
				"insurance_relief_rate": 15,
				"insurance_relief_cap": 5000,
				"shif_rate": 2.75,
				"shif_minimum": 300,
				"ahl_employee_rate": 1.5,
				"ahl_employer_rate": 1.5,
				"nssf_tier1_rate": 6,
				"nssf_tier1_cap": 540,
				"nssf_tier1_upper_limit": 9000,
				"nssf_tier2_rate": 6,
				"nssf_tier2_cap": 5940,
				"nita_amount": 50,
			}
		)
		kps.save()

		# Mirror the live configuration: taxable Basic Salary, statutory deductions exempt from
		# income tax and kept on the slip, and a submitted Kenya PAYE slab.
		for component, values in {
			"Basic Salary": {"is_tax_applicable": 1},
			"NSSF Employee": {"exempted_from_income_tax": 1},
			"SHIF": {"exempted_from_income_tax": 1},
			"Housing Levy": {
				"exempted_from_income_tax": 1,
				"remove_if_zero_valued": 0,
				"amount_based_on_formula": 0,
				"formula": None,
			},
			"PAYE": {
				"variable_based_on_taxable_salary": 1,
				"amount_based_on_formula": 0,
				"formula": None,
				"amount": 0,
			},
		}.items():
			frappe.db.set_value("Salary Component", component, values)
		slab = frappe.get_doc("Income Tax Slab", "Kenya PAYE 2025")
		if slab.docstatus == 0:
			slab.submit()

		cls.holiday_list = frappe.get_doc(
			{
				"doctype": "Holiday List",
				"holiday_list_name": "_PA Kenya Test Holidays",
				"from_date": "2026-01-01",
				"to_date": "2026-12-31",
			}
		).insert()

		cls.period = frappe.get_doc(
			{
				"doctype": "Payroll Period",
				"name": PERIOD,
				"company": COMPANY,
				"start_date": "2026-01-01",
				"end_date": "2026-12-31",
			}
		).insert()

		cls.structure = frappe.get_doc(
			{
				"doctype": "Salary Structure",
				"name": STRUCTURE,
				"company": COMPANY,
				"currency": "KES",
				"payroll_frequency": "Monthly",
				"is_active": "Yes",
				"earnings": [
					{"salary_component": "Basic Salary", "amount_based_on_formula": 1, "formula": "base"}
				],
				"deductions": [
					{"salary_component": c} if c == "PAYE" else {"salary_component": c, "amount": 0}
					for c in STATUTORY
				],
			}
		).insert()
		cls.structure.submit()
		cls._employee_count = 0

	def _make_slip(self, gross, two_pass=False):
		"""Employee + assignment (base=gross, Kenya PAYE 2025 slab) + computed, saved Salary Slip."""
		type(self)._employee_count += 1
		employee = frappe.get_doc(
			{
				"doctype": "Employee",
				"first_name": f"PAKenya{type(self)._employee_count}",
				"company": COMPANY,
				"gender": "Male",
				"date_of_birth": "1990-05-08",
				"date_of_joining": "2025-01-01",
				"holiday_list": self.holiday_list.name,
				"status": "Active",
			}
		).insert()

		ssa = frappe.get_doc(
			{
				"doctype": "Salary Structure Assignment",
				"employee": employee.name,
				"salary_structure": STRUCTURE,
				"company": COMPANY,
				"currency": "KES",
				"from_date": "2026-01-01",
				"base": gross,
				"income_tax_slab": "Kenya PAYE 2025",
				"payroll_payable_account": frappe.db.get_value(
					"Company", COMPANY, "default_payroll_payable_account"
				),
			}
		).insert()
		ssa.submit()

		if two_pass:
			# Salary Slip form: "get structure" computes once, Save validates (computes) again.
			from hrms.payroll.doctype.salary_structure.salary_structure import make_salary_slip

			slip = make_salary_slip(STRUCTURE, employee=employee.name, posting_date=POSTING_DATE)
		else:
			# Payroll Entry: one insert, so one calculation on a slip with no rows yet.
			slip = frappe.get_doc(
				{
					"doctype": "Salary Slip",
					"employee": employee.name,
					"company": COMPANY,
					"posting_date": POSTING_DATE,
					"start_date": "2026-02-01",
					"end_date": POSTING_DATE,
				}
			)
		slip.insert()
		return slip

	@staticmethod
	def _amounts(slip):
		return {row.salary_component: row.amount for row in slip.deductions}

	def _assert_case(self, slip, case):
		_, nssf, shif, ahl, paye = CASES[case]
		amounts = self._amounts(slip)
		self.assertAlmostEqual(amounts["NSSF Employee"], nssf, delta=0.01)
		self.assertAlmostEqual(amounts["SHIF"], shif, delta=0.01)
		self.assertAlmostEqual(amounts["Housing Levy"], ahl, delta=0.01)
		self.assertAlmostEqual(amounts["PAYE"], paye, delta=0.01)
		# one row per statutory component, never a duplicate
		names = [row.salary_component for row in slip.deductions]
		self.assertEqual(len(names), len(set(names)))

	def test_each_case(self):
		for case, values in CASES.items():
			with self.subTest(case=case):
				slip = self._make_slip(values[0])
				self.assertAlmostEqual(slip.gross_pay, values[0], delta=0.01)
				self._assert_case(slip, case)

	def test_resave_does_not_change_amounts(self):
		slip = self._make_slip(CASES["live_dry_run"][0])
		before = self._amounts(slip)
		for _ in range(2):
			slip = frappe.get_doc("Salary Slip", slip.name)
			slip.save()
			self.assertEqual(self._amounts(slip), before)
		self.assertAlmostEqual(before["PAYE"], 16278.23, delta=0.01)

	def test_net_pay_uses_paye(self):
		slip = self._make_slip(CASES["live_dry_run"][0])
		total = sum(flt(row.amount) for row in slip.deductions if not row.statistical_component)
		self.assertAlmostEqual(slip.total_deduction, total, delta=0.01)
		self.assertAlmostEqual(slip.net_pay, slip.gross_pay - total, delta=0.01)

	def test_paye_independent_of_slab_tax_exemption_flag(self):
		"""Live repro: with allow_tax_exemption off HRMS ignores NSSF/SHIF/AHL and gave 18,728.91."""
		frappe.db.set_value("Income Tax Slab", "Kenya PAYE 2025", "allow_tax_exemption", 0)
		slip = self._make_slip(CASES["live_dry_run"][0])
		self._assert_case(slip, "live_dry_run")

	def test_salary_slip_form_flow(self):
		"""Get-structure (one calculation) followed by Save (a second) gives the same amounts."""
		slip = self._make_slip(CASES["live_dry_run"][0], two_pass=True)
		self._assert_case(slip, "live_dry_run")
