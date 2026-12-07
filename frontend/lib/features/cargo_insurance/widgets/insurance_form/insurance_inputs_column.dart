import 'package:flutter/material.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/searchable_dropdown_field.dart';
import '../../../import_files/models/import_file_model.dart';
import 'insurance_egyptian_fields.dart';
import 'insurance_form_controllers.dart';
import 'insurance_voyage_section.dart';

class InsuranceInputsColumn extends StatelessWidget {
  final InsuranceFormControllers controllers;
  final int? selectedImportFileId;
  final List<ImportFileModel> importFiles;
  final ValueChanged<ImportFileModel?> onImportFileSelected;
  final VoidCallback onLiveCalc;
  final VoidCallback onStateChanged;
  final double? deemedRatePct;

  const InsuranceInputsColumn({
    super.key,
    required this.controllers,
    required this.selectedImportFileId,
    required this.importFiles,
    required this.onImportFileSelected,
    required this.onLiveCalc,
    required this.onStateChanged,
    this.deemedRatePct,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        // 1. Linked Import File
        SearchableDropdownField<int>(
          value: selectedImportFileId,
          labelText: l.insuranceFieldLinkImportFile,
          hintText: l.insuranceFieldLinkImportFileHint,
          items: importFiles
              .map((f) => SearchableDropdownItem(
                    value: f.importFileId,
                    label: '${f.primaryNameWithCode} - ${f.companyName} (${f.incotermCode} - ${f.shipmentMode})',
                  ))
              .toList(),
          onChanged: (val) {
            final selected = importFiles.firstWhere((f) => f.importFileId == val);
            onImportFileSelected(selected);
          },
        ),
        const SizedBox(height: 12),

        // 2. Insured Entity & Policy Type
        Row(
          children: [
            Expanded(
              flex: 3,
              child: TextFormField(
                controller: controllers.insuredEntityCtrl,
                decoration: InputDecoration(
                  labelText: l.insuranceFieldInsuredEntity,
                  prefixIcon: const Icon(Icons.person_pin_rounded, size: 18),
                ),
                validator: (v) => v == null || v.trim().isEmpty ? l.insuranceFieldInsuredEntityRequired : null,
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              flex: 3,
              child: SearchableDropdownField<String>(
                value: controllers.policyType,
                labelText: l.insuranceFieldPolicyType,
                hintText: l.insuranceFieldPolicyTypeHint,
                items: [
                  SearchableDropdownItem(
                    value: 'SPECIFIC',
                    label: l.insurancePolicyTypeSpecific,
                  ),
                  SearchableDropdownItem(
                    value: 'OPEN_DECLARATION',
                    label: l.insurancePolicyTypeOpen,
                  ),
                ],
                onChanged: (v) {
                  controllers.policyType = v ?? 'SPECIFIC';
                  onStateChanged();
                },
              ),
            ),
          ],
        ),
        const SizedBox(height: 12),

        // 3. Insurance Provider & Policy Number
        Row(
          children: [
            Expanded(
              child: TextFormField(
                controller: controllers.insuranceCompanyCtrl,
                decoration: InputDecoration(
                  labelText: l.insuranceFieldInsuranceCompany,
                  prefixIcon: const Icon(Icons.assured_workload_rounded, size: 18),
                ),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: TextFormField(
                controller: controllers.policyNoCtrl,
                decoration: InputDecoration(
                  labelText: l.insuranceFieldPolicyNumber,
                  prefixIcon: const Icon(Icons.tag_rounded, size: 18),
                ),
              ),
            ),
          ],
        ),
        const SizedBox(height: 12),

        // 4. Voyage & Transit
        InsuranceVoyageSection(
          controllers: controllers,
          onStateChanged: onStateChanged,
        ),
        const SizedBox(height: 12),

        // 5. Egyptian Statutory & Mixed-Currency Fields
        InsuranceEgyptianFields(
          controllers: controllers,
          onLiveCalc: onLiveCalc,
          onStateChanged: onStateChanged,
          deemedRatePct: deemedRatePct,
        ),
        const SizedBox(height: 12),

        // 6. Valuation & Incoterms
        Row(
          children: [
            Expanded(
              child: TextFormField(
                controller: controllers.invoiceValueCtrl,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                decoration: InputDecoration(
                  labelText: l.insuranceFieldInvoiceValue,
                  isDense: true,
                ),
                validator: (v) => v == null || double.tryParse(v) == null
                    ? (l.isArabic ? 'قيمة الفاتورة مطلوبة' : 'Invoice value is required')
                    : null,
                onChanged: (_) => onLiveCalc(),
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: TextFormField(
                controller: controllers.freightCostCtrl,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                decoration: InputDecoration(
                  labelText: l.insuranceFieldFreightCost,
                  isDense: true,
                ),
                onChanged: (_) => onLiveCalc(),
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: TextFormField(
                controller: controllers.otherCostsCtrl,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                decoration: InputDecoration(
                  labelText: l.isArabic ? 'مصاريف إضافية' : 'Other Costs',
                  isDense: true,
                ),
                onChanged: (_) => onLiveCalc(),
              ),
            ),
          ],
        ),
        const SizedBox(height: 12),

        // 7. Coverage Clause & War Risk
        Row(
          children: [
            Expanded(
              child: SearchableDropdownField<String>(
                value: controllers.coverageClause,
                labelText: l.insuranceFieldCoverageClause,
                hintText: l.insuranceFieldCoverageClauseHint,
                items: [
                  SearchableDropdownItem(value: 'ICC_A', label: l.insuranceClauseIccA),
                  SearchableDropdownItem(value: 'AIR_ALL_RISKS', label: l.insuranceClauseAirAllRisks),
                  SearchableDropdownItem(value: 'ICC_B', label: l.insuranceClauseIccB),
                  SearchableDropdownItem(value: 'ICC_C', label: l.insuranceClauseIccC),
                ],
                onChanged: (v) {
                  controllers.coverageClause = v ?? 'ICC_A';
                  onStateChanged();
                  onLiveCalc();
                },
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: InkWell(
                onTap: () {
                  controllers.includeWarAndStrikes = !controllers.includeWarAndStrikes;
                  onStateChanged();
                  onLiveCalc();
                },
                child: Row(
                  children: [
                    Checkbox(
                      value: controllers.includeWarAndStrikes,
                      activeColor: AppTheme.emerald,
                      onChanged: (v) {
                        controllers.includeWarAndStrikes = v ?? true;
                        onStateChanged();
                        onLiveCalc();
                      },
                    ),
                    const SizedBox(width: 4),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            l.insuranceWarAndStrikesTitle,
                            style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold),
                          ),
                          Text(
                            l.insuranceWarAndStrikesSubtitle,
                            style: TextStyle(fontSize: 11, color: AppTheme.textSecondaryOf(context)),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ],
        ),
      ],
    );
  }
}
