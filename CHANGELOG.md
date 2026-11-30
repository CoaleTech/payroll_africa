# Changelog

All notable changes to Payroll Africa are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Payroll Entry > Employees grid shows Gross Pay, PAYE, NSSF, SHA, Housing Levy, NITA (Employer), Other Deductions and Net Pay per employee, read from the entry's Salary Slips on every load (blank until slips are created). NSSF holds the employee pension / social-security deduction of any country (NSSF, INSS, NAPSA, Pension), SHA the health deduction (SHA, SHIF, CBHI, NHIMA, NHIS, Health Insurance) and Housing Levy the employee affordable housing levy (the employer share is not a deduction); everything else employee-borne is Other Deductions. NITA is employer-borne and is not part of the gross-to-net arithmetic. Migrate adds eight read-only custom fields on Payroll Employee Detail and lists only the employee name (not ID, department or designation) in the grid to make room.

### Changed
- Raw SQL replaced with Frappe Query Builder / ORM: all report queries (shared helpers `slip_rows`, `component_lines`, `deduction_details` in `report/utils.py`; `standard_slip_conditions` and the per-report `get_conditions` SQL-string builders are removed), the Salary Component link query in `api.py`, and the `fix_custom_field_names` patch. Report output is unchanged.
- `version-15` branch targets Frappe, ERPNext and HRMS v15 (`pyproject.toml` ranges `>=15.0.0,<16.0.0`); CI and linters run on `version-15` against Frappe `version-15` and Node 18.
- Salary Slip override calls the regional deductions itself, because HRMS v15 has no `apply_regional_deductions` hook (v16 calls it from `calculate_net_pay`).
- Apps-screen route is `/app/payroll-africa`; v15 has no `/desk`.
- Install and migrate set up only the countries that have a Company (salary components, Settings, Income Tax Slab, template Salary Structure). A Kenya company gets only Kenya; another country is set up when a Company in it is created. Records already created for other countries are left in place.
- `setup_sao_tome_and_principe` renamed `setup_sao_tome` so every `enable_<name>` field maps to `setup_<name>`.

### Removed
- `fixtures/income_tax_slab.json` and the `fixtures` hook: `bench migrate` re-imported all 21 slabs regardless of company and overwrote the corrected Kenya slab. Setup already creates every slab.
- `payroll_africa/report/`: a duplicate, older copy of 19 reports outside the module path, never loaded by Frappe.

### Fixed
- Kenya PAYE Income Tax Slab used the monthly KRA bands, but HRMS applies slab bands to annual taxable income, so PAYE was overstated (e.g. 3,165 instead of 0 on a 12,000 taxable month). Bands are now annual and the personal relief is folded into a 0% first band; the dead `flat_amount` relief row (no such field on Income Tax Slab Other Charges) is removed. Existing sites are corrected by the `fix_kenya_paye_annual_slab` patch on migrate.
- Kenya PAYE on a Salary Slip ignored NSSF, SHIF and Housing Levy, and insurance relief was never applied (live dry run: 18,728.91 instead of 16,278.17 on gross 90,126.61). HRMS evaluates its variable-tax component before this app fills the statutory rows, and annualises over the remaining payroll period. `KenyaCalculator` now computes PAYE itself from Kenya Payroll Settings: taxable pay (tax-applicable earnings less NSSF, SHIF, Housing Levy and any other exempt deduction) taxed on the monthly bands, less personal relief and insurance relief (`insurance_relief_rate` % of SHIF, capped at `insurance_relief_cap`). The Income Tax Slab is still required by HRMS but no longer sets the PAYE amount. Salary Slips drafted before this fix keep their old PAYE until re-saved.
- Ethiopia Pension Remittance and Ghana SSNIT Remittance crashed (`Unknown column basic_pay`, Salary Slip has none). Basic Pay is now the slip's Basic Salary earning, falling back to gross pay like the calculators.
- Botswana BPF Remittance sat in the unloaded `payroll_africa/report/` folder, so the sidebar link had no Report behind it. It now lives with the other reports.

## [0.0.4] - 2026-07-24

Automatic country setup, complete documentation, and a demo video.

### Added
- Automatic country detection — enables the country of each Company automatically
  on install and on Company creation (additive; never disables manual choices),
  including Cape Verde/Swaziland country-name aliases.
- Comprehensive user documentation (`docs/user/`) with screenshots: introduction,
  installation, getting started, country settings, running payroll, reports, API
  reference, and adding a new country.
- Single-file comprehensive manual: `docs/payroll-africa-documentation.html` and
  `docs/payroll-africa-documentation.pdf` with embedded screenshots.
- UI demo video (`docs/media/payroll-africa-demo.mp4` and `.webm`) — a full
  workflow walkthrough.
- GitHub Actions CI (server tests on Frappe v16) and pre-commit linter workflows.
- README status badges (CI, tests, countries, license, Frappe version).

### Changed
- Aligned publisher, author, and source copyright to CoaleTech
  (`support@coale.tech`) across `pyproject.toml`, `hooks.py`, and source headers.
- README now uses the green Africa desk icon instead of the line-art sketch.

## [0.0.3] - 2026-07-22

Full 54-country coverage — every country now ships with configurable statutory
settings, verified rates, and an Espresso-aligned UI.

### Added
- Per-country setup for the remaining regions: Central Africa (Cameroon, Gabon,
  Congo, CAR, Chad, Equatorial Guinea, Sao Tome), North Africa (Algeria, Libya,
  Sudan, Mauritania), East Africa (Djibouti, Eritrea, Comoros, Seychelles),
  Franco-West (Senegal, Mali, Niger, Burkina Faso, Benin, Togo, Guinea,
  Guinea-Bissau), West-Anglo (Sierra Leone, Liberia, Gambia, Cabo Verde,
  Mauritius) and Zimbabwe.
- All 54 countries provisioned with configurable Settings DocTypes and tax bands;
  44 ship pre-built Income Tax Slabs and Salary Structure templates.
- Togo INAM health contribution (employee + employer) with new settings fields.
- Documented no-op handling for Somalia and South Sudan (no mandatory statutory
  deductions).

### Changed
- Statutory rate corrections across ~30 countries, verified against PwC Worldwide
  Tax Summaries and national revenue authorities (Kenya NSSF ceiling, Zambia
  NAPSA cap, Egypt exemption, Tunisia CNSS, Morocco IR bands, Algeria IRG,
  Namibia SSC, Botswana PAYE, Burkina/Benin/Togo ceilings and PIT bands).
- 16 additional currency records added for the newly seeded countries.
- "What's New" dialog restyled to the Frappe Espresso design system with
  automatic light/dark theme support.
- Salary Slip Africa Standard print format aligned to the Espresso palette and
  Inter typography (PDF-safe literal values).

### Fixed
- Burkina Faso, Benin and Togo contribution ceilings and progressive
  PIT/IUTS/IRPP bands corrected.
- Namibia SSC annual ceiling synced between setup defaults and live settings.
- Change Log dialog dark-mode colors no longer hardcoded.

## [0.0.2] - 2026-07-17

Major architecture refactor aligning Payroll Africa with native HRMS patterns.

### Added
- HRMS `apply_regional_deductions` regional override for all 54 supported
  countries.
- `Salary Structure Assignment.payroll_country` field for date-effective country
  resolution.
- `payroll_africa.engine.utils.get_effective_ssa_values()` helper for
  assignment-level lookups.
- Employer-only statutory components now use the HRMS `Employer Contribution`
  component type.

### Changed
- Country resolution now prefers `Salary Structure Assignment.payroll_country`,
  then `Employee.payroll_country`, then `Company.country`.
- Employer contributions routed to the Salary Slip `employer_contributions`
  child table instead of statistical deduction rows.
- Salary Structure templates place employer components in the
  `employer_contributions` table.
- Setup patches type/statistical flags on existing Salary Components during
  migrate.

### Removed
- `Salary Slip.validate` doc_event hook (replaced by the HRMS regional override).

## [0.0.1] - 2026-07-12

Initial launch — statutory payroll deduction automation for 11 African countries.

### Added
- Automatic PAYE computation for 11 countries (Kenya, Uganda, Tanzania, Rwanda,
  Burundi, Zambia, Malawi, DRC, Nigeria, Mozambique, Angola).
- Country-specific salary components and income tax slabs.
- 15+ statutory reports (P9A, P10, URA PAYE Return, PenCom Remittance, and more).
- Salary Slip Africa Standard print format.
- Country enable/disable toggles in Payroll Africa Settings.
- Workspace sidebar and salary-component dropdowns dynamically filtered to
  enabled countries.

[Unreleased]: https://github.com/CoaleTech/payroll_africa/compare/v0.0.4...HEAD
[0.0.4]: https://github.com/CoaleTech/payroll_africa/compare/v0.0.3...v0.0.4
[0.0.3]: https://github.com/CoaleTech/payroll_africa/compare/v0.0.2...v0.0.3
[0.0.2]: https://github.com/CoaleTech/payroll_africa/compare/v0.0.1...v0.0.2
[0.0.1]: https://github.com/CoaleTech/payroll_africa/releases/tag/v0.0.1
