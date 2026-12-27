import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/searchable_dropdown_field.dart';
import '../../../import_companies/models/import_company_model.dart';
import '../../../incoterms/models/incoterm_model.dart';
import '../../../suppliers/models/supplier_model.dart';
import '../projects_screen/projects_helpers.dart';

/// Form section for selecting parties, suppliers, incoterms, import type, and priority.
class ProjectFormPartiesSection extends StatelessWidget {
  final List<ImportCompanyModel> companies;
  final List<SupplierModel> suppliers;
  final List<IncotermModel> incoterms;
  final Set<int> selectedCompanyIds;
  final ValueChanged<int> onToggleCompanyId;
  final int? selectedSupplierId;
  final ValueChanged<int?> onSupplierChanged;
  final int? selectedIncotermId;
  final ValueChanged<int?> onIncotermChanged;
  final String selectedImportType;
  final ValueChanged<String?> onImportTypeChanged;
  final String selectedPriority;
  final ValueChanged<String?> onPriorityChanged;

  const ProjectFormPartiesSection({
    super.key,
    required this.companies,
    required this.suppliers,
    required this.incoterms,
    required this.selectedCompanyIds,
    required this.onToggleCompanyId,
    required this.selectedSupplierId,
    required this.onSupplierChanged,
    required this.selectedIncotermId,
    required this.onIncotermChanged,
    required this.selectedImportType,
    required this.onImportTypeChanged,
    required this.selectedPriority,
    required this.onPriorityChanged,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        // Multi-Select Importing Companies
        Text(
          l10n.importingCompaniesFieldLabel,
          style: const TextStyle(
            fontSize: 12,
            fontWeight: FontWeight.bold,
            color: AppTheme.charcoal,
          ),
        ),
        const SizedBox(height: 6),
        Container(
          padding: const EdgeInsets.all(10),
          decoration: BoxDecoration(
            color: AppTheme.surfaceAltOf(context),
            borderRadius: BorderRadius.circular(8),
            border: Border.all(color: AppTheme.borderOf(context)),
          ),
          child: companies.isEmpty
              ? Text(l10n.noDataFound, style: const TextStyle(color: AppTheme.textMuted))
              : Wrap(
                  spacing: 8,
                  runSpacing: 6,
                  children: companies.map((c) {
                    final isSelected = c.companyId != null && selectedCompanyIds.contains(c.companyId);
                    return FilterChip(
                      label: Text(c.importerName),
                      selected: isSelected,
                      selectedColor: AppTheme.cobalt.withValues(alpha: 0.2),
                      checkmarkColor: AppTheme.cobalt,
                      labelStyle: TextStyle(
                        color: isSelected ? AppTheme.cobalt : AppTheme.charcoal,
                        fontWeight: isSelected ? FontWeight.bold : FontWeight.normal,
                        fontSize: 12,
                      ),
                      onSelected: (_) {
                        if (c.companyId != null) onToggleCompanyId(c.companyId!);
                      },
                    );
                  }).toList(),
                ),
        ),
        const SizedBox(height: 12),

        // Supplier & Incoterm
        Row(
          children: [
            Expanded(
              child: SearchableDropdownField<int?>(
                value: selectedSupplierId,
                labelText: l10n.primarySupplierLabel,
                isRequired: true,
                validator: (v) => v == null ? l10n.fieldRequired : null,
                items: suppliers
                    .map((s) => SearchableDropdownItem<int?>(
                          value: s.supplierId,
                          label: s.companyName,
                        ))
                    .toList(),
                onChanged: onSupplierChanged,
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: SearchableDropdownField<int?>(
                value: selectedIncotermId,
                labelText: l10n.defaultIncotermLabel,
                isRequired: true,
                validator: (v) => v == null ? l10n.fieldRequired : null,
                items: incoterms
                    .map((i) => SearchableDropdownItem<int?>(
                          value: i.incotermId,
                          label: '${i.incotermCode} (${i.incotermName})',
                        ))
                    .toList(),
                onChanged: onIncotermChanged,
              ),
            ),
          ],
        ),
        const SizedBox(height: 12),

        // Import Type & Priority
        Row(
          children: [
            Expanded(
              child: SearchableDropdownField<String>(
                value: selectedImportType,
                labelText: l10n.importTypeLabel,
                items: [
                  'Direct Commercial',
                  'Free Zone',
                  'Temporary Release',
                  'Drawback',
                  'Project Equipment',
                ]
                    .map((t) => SearchableDropdownItem<String>(
                          value: t,
                          label: ProjectsHelpers.getImportTypeLabel(context, t),
                        ))
                    .toList(),
                onChanged: onImportTypeChanged,
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: SearchableDropdownField<String>(
                value: selectedPriority,
                labelText: l10n.priorityLabel,
                items: ['Low', 'Medium', 'High', 'Urgent']
                    .map((p) => SearchableDropdownItem<String>(
                          value: p,
                          label: ProjectsHelpers.getPriorityLabel(context, p),
                        ))
                    .toList(),
                onChanged: onPriorityChanged,
              ),
            ),
          ],
        ),
      ],
    );
  }
}
