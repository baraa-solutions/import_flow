import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/widgets/searchable_dropdown_field.dart';
import 'warehouse_inspection_dialog.dart';

/// Verdict and Root Cause row fields for Warehouse Inspection
class WarehouseInspectionVerdictSection extends StatelessWidget {
  final TextEditingController committeeCtrl;
  final TextEditingController notesCtrl;
  final String selectedVerdict;
  final String? selectedRootCause;
  final bool fullAllowed;
  final ValueChanged<String> onVerdictChanged;
  final ValueChanged<String> onRootCauseChanged;

  const WarehouseInspectionVerdictSection({
    super.key,
    required this.committeeCtrl,
    required this.notesCtrl,
    required this.selectedVerdict,
    required this.selectedRootCause,
    required this.fullAllowed,
    required this.onVerdictChanged,
    required this.onRootCauseChanged,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;

    return Column(
      children: [
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Expanded(
              flex: 3,
              child: TextFormField(
                controller: committeeCtrl,
                decoration: InputDecoration(
                  labelText: l10n.wrInspCommitteeLabel,
                  helperText: l10n.wrInspCommitteeHint,
                  prefixIcon: const Icon(Icons.people_alt_outlined, size: 18),
                  border: const OutlineInputBorder(),
                ),
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              flex: 2,
              child: SearchableDropdownField<String>(
                key: const Key('inspectionVerdictField'),
                value: selectedVerdict,
                labelText: l10n.wrInspVerdictLabel,
                decoration: InputDecoration(
                  labelText: l10n.wrInspVerdictLabel,
                  helperText: fullAllowed ? null : l10n.wrInspFullBlockedHint,
                  isDense: true,
                ),
                items: [
                  if (fullAllowed)
                    SearchableDropdownItem(value: InspectionVerdict.acceptedFull, label: l10n.wrInspVerdictFull),
                  SearchableDropdownItem(value: InspectionVerdict.acceptedWithDiscrepancy, label: l10n.wrInspVerdictDiscrepancy),
                  SearchableDropdownItem(value: InspectionVerdict.rejectedQuarantined, label: l10n.wrInspVerdictRejected),
                ],
                validator: (v) => (v == null || v.isEmpty) ? l10n.wrInspVerdictRequired : null,
                onChanged: (v) {
                  if (v != null) onVerdictChanged(v);
                },
              ),
            ),
          ],
        ),
        const SizedBox(height: 12),
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Expanded(
              flex: 2,
              child: SearchableDropdownField<String>(
                value: selectedRootCause,
                labelText: l10n.wrInspRootCauseLabel,
                items: [
                  SearchableDropdownItem(value: 'None - Clean Delivery', label: l10n.wrRootCauseNone),
                  SearchableDropdownItem(value: 'Port Handling & Rough Unloading', label: l10n.wrRootCausePort),
                  SearchableDropdownItem(value: 'Inland Transit Vibration & Shock', label: l10n.wrRootCauseInland),
                  SearchableDropdownItem(value: 'Supplier Packaging Defect', label: l10n.wrRootCausePackaging),
                  SearchableDropdownItem(value: 'Container Water Ingress & Humidity', label: l10n.wrRootCauseWater),
                  SearchableDropdownItem(value: 'Supplier Factory Shortage', label: l10n.wrRootCauseFactory),
                  SearchableDropdownItem(value: 'Other / Under Investigation', label: l10n.wrRootCauseOther),
                ],
                onChanged: (v) {
                  if (v != null) onRootCauseChanged(v);
                },
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              flex: 3,
              child: TextFormField(
                controller: notesCtrl,
                maxLines: 2,
                decoration: InputDecoration(
                  labelText: l10n.wrInspNotesLabel,
                  border: const OutlineInputBorder(),
                ),
                validator: (v) => (v == null || v.trim().isEmpty) ? l10n.wrInspNotesRequired : null,
              ),
            ),
          ],
        ),
      ],
    );
  }
}
