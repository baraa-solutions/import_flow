import 'package:flutter/material.dart';

import '../../../core/widgets/widgets.dart';
import 'document_party_selectors.dart';

/// Input fields for creating or editing a marine insurance policy.
class InsurancePolicyFormFields extends StatelessWidget {
  final bool isArabic;
  final bool isEdit;
  final int? shipmentId;
  final ValueChanged<int?> onShipmentChanged;
  final TextEditingController blNumberCtrl;
  final TextEditingController policyNumberCtrl;
  final int? companyId;
  final void Function(int? id, String name) onCompanyChanged;
  final String coverageType;
  final ValueChanged<String> onCoverageTypeChanged;
  final TextEditingController insuredValueCtrl;
  final String? currency;
  final TextEditingController premiumRateCtrl;
  final TextEditingController exchangeRateCtrl;
  final ValueChanged<double?> onExchangeRateChanged;
  final VoidCallback onAmountsChanged;
  final TextEditingController beneficiaryCtrl;

  const InsurancePolicyFormFields({
    super.key,
    required this.isArabic,
    required this.isEdit,
    required this.shipmentId,
    required this.onShipmentChanged,
    required this.blNumberCtrl,
    required this.policyNumberCtrl,
    required this.companyId,
    required this.onCompanyChanged,
    required this.coverageType,
    required this.onCoverageTypeChanged,
    required this.insuredValueCtrl,
    required this.currency,
    required this.premiumRateCtrl,
    required this.exchangeRateCtrl,
    required this.onExchangeRateChanged,
    required this.onAmountsChanged,
    required this.beneficiaryCtrl,
  });

  @override
  Widget build(BuildContext context) {
    final requiredMsg = isArabic ? 'مطلوب' : 'Required';

    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Expanded(
              child: ImportFileSelectField(
                key: const ValueKey('policyImportFileField'),
                value: shipmentId,
                isArabic: isArabic,
                onChanged: isEdit ? null : onShipmentChanged,
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: TextFormField(
                controller: blNumberCtrl,
                decoration: const InputDecoration(
                  labelText: 'B/L Number',
                  isDense: true,
                  border: OutlineInputBorder(),
                ),
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: TextFormField(
                controller: policyNumberCtrl,
                decoration: const InputDecoration(
                  labelText: 'Policy Number *',
                  isDense: true,
                  border: OutlineInputBorder(),
                ),
                validator: (v) => v == null || v.trim().isEmpty ? requiredMsg : null,
              ),
            ),
          ],
        ),
        const SizedBox(height: 12),
        Row(
          children: [
            Expanded(
              flex: 2,
              child: PartnerSelectField(
                key: const ValueKey('policyInsurerField'),
                value: companyId,
                label: 'Insurance Company',
                isArabic: isArabic,
                typeKeywords: const ['insurance', 'تأمين'],
                onChanged: (p) => onCompanyChanged(p?.providerId, p?.partnerName ?? ''),
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              flex: 2,
              child: SearchableDropdownField<String>(
                value: coverageType,
                labelText: 'Coverage Clause',
                decoration: const InputDecoration(
                  labelText: 'Coverage Clause',
                  isDense: true,
                  border: OutlineInputBorder(),
                ),
                items: const [
                  SearchableDropdownItem<String>(value: 'all_risks', label: 'All Risks'),
                  SearchableDropdownItem<String>(value: 'icc_a', label: 'ICC (A) — Standard Marine'),
                  SearchableDropdownItem<String>(value: 'icc_b', label: 'ICC (B) — Major Casualties'),
                  SearchableDropdownItem<String>(value: 'icc_c', label: 'ICC (C) — Total Loss Only'),
                  SearchableDropdownItem<String>(value: 'war_srcc', label: 'War & Strikes'),
                ],
                onChanged: (v) => onCoverageTypeChanged(v ?? 'all_risks'),
              ),
            ),
          ],
        ),
        const SizedBox(height: 12),
        Row(
          children: [
            Expanded(
              flex: 2,
              child: TextFormField(
                controller: insuredValueCtrl,
                decoration: InputDecoration(
                  labelText: 'Insured Value (CIF + 10%) *',
                  isDense: true,
                  border: const OutlineInputBorder(),
                  suffixText: currency,
                ),
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                validator: (v) => (double.tryParse(v?.trim() ?? '') ?? 0) <= 0 ? requiredMsg : null,
                onChanged: (_) => onAmountsChanged(),
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              flex: 1,
              child: TextFormField(
                controller: premiumRateCtrl,
                decoration: const InputDecoration(
                  labelText: 'Premium Rate % *',
                  isDense: true,
                  border: OutlineInputBorder(),
                  suffixText: '%',
                ),
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                validator: (v) => (double.tryParse(v?.trim() ?? '') ?? 0) <= 0 ? requiredMsg : null,
                onChanged: (_) => onAmountsChanged(),
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              flex: 1,
              child: TextFormField(
                controller: exchangeRateCtrl,
                decoration: InputDecoration(
                  labelText: 'Exchange Rate *',
                  hintText: isArabic ? 'غير متاح' : 'N/A',
                  isDense: true,
                  border: const OutlineInputBorder(),
                ),
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                validator: (v) {
                  final r = double.tryParse((v ?? '').trim());
                  return (r == null || r <= 0) ? requiredMsg : null;
                },
                onChanged: (v) {
                  final r = double.tryParse(v.trim());
                  onExchangeRateChanged((r != null && r > 0) ? r : null);
                },
              ),
            ),
          ],
        ),
        const SizedBox(height: 12),
        TextFormField(
          controller: beneficiaryCtrl,
          decoration: InputDecoration(
            labelText: isArabic ? 'اسم المستفيد' : 'Beneficiary',
            isDense: true,
            border: const OutlineInputBorder(),
          ),
        ),
      ],
    );
  }
}
