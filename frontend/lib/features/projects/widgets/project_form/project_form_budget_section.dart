import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';
import '../projects_screen/projects_helpers.dart';

/// Form section for project status, categories (including Courier), budget currency, dates, capabilities, and notes.
class ProjectFormBudgetSection extends StatelessWidget {
  final String selectedStatus;
  final ValueChanged<String?> onStatusChanged;
  final List<String> availableCategories;
  final Set<String> selectedCategories;
  final ValueChanged<String> onToggleCategory;
  final TextEditingController budgetCtrl;
  final String selectedCurrency;
  final List<String> availableCurrencies;
  final ValueChanged<String?> onCurrencyChanged;
  final TextEditingController targetEndDateCtrl;
  final ValueChanged<DateTime?> onTargetEndDateChanged;
  final bool allowMultiShipment;
  final ValueChanged<bool?> onAllowMultiShipmentChanged;
  final bool allowMultiCompany;
  final ValueChanged<bool?> onAllowMultiCompanyChanged;
  final TextEditingController notesCtrl;

  const ProjectFormBudgetSection({
    super.key,
    required this.selectedStatus,
    required this.onStatusChanged,
    required this.availableCategories,
    required this.selectedCategories,
    required this.onToggleCategory,
    required this.budgetCtrl,
    required this.selectedCurrency,
    required this.availableCurrencies,
    required this.onCurrencyChanged,
    required this.targetEndDateCtrl,
    required this.onTargetEndDateChanged,
    required this.allowMultiShipment,
    required this.onAllowMultiShipmentChanged,
    required this.allowMultiCompany,
    required this.onAllowMultiCompanyChanged,
    required this.notesCtrl,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SearchableDropdownField<String>(
          value: selectedStatus,
          labelText: l10n.projectStatusLabel,
          items: ['Open', 'Closed', 'On Hold']
              .map((s) => SearchableDropdownItem<String>(
                    value: s,
                    label: ProjectsHelpers.getStatusLabel(context, s),
                  ))
              .toList(),
          onChanged: onStatusChanged,
        ),
        const SizedBox(height: 14),

        // Multi-Select Shipment Categories
        Text(
          l10n.allowedShipmentCategoriesLabel,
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
            color: Colors.grey.shade50,
            borderRadius: BorderRadius.circular(8),
            border: Border.all(color: Colors.grey.shade300),
          ),
          child: Wrap(
            spacing: 8,
            runSpacing: 6,
            children: availableCategories.map((cat) {
              final isSelected = selectedCategories.contains(cat);
              return FilterChip(
                label: Text(ProjectsHelpers.getCategoryLabel(context, cat)),
                selected: isSelected,
                selectedColor: AppTheme.cobalt.withValues(alpha: 0.2),
                checkmarkColor: AppTheme.cobalt,
                labelStyle: TextStyle(
                  color: isSelected ? AppTheme.cobalt : AppTheme.charcoal,
                  fontWeight: isSelected ? FontWeight.bold : FontWeight.normal,
                  fontSize: 12,
                ),
                onSelected: (_) => onToggleCategory(cat),
              );
            }).toList(),
          ),
        ),
        const SizedBox(height: 12),

        // Budget Amount, Currency, and Target Date
        Row(
          children: [
            Expanded(
              flex: 3,
              child: TextFormField(
                controller: budgetCtrl,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                decoration: InputDecoration(
                  labelText: l10n.estTotalBudgetUsdLabel,
                  hintText: l10n.estTotalBudgetUsdHint,
                  suffixIcon: IconButton(
                    icon: const Icon(Icons.copy_rounded, size: 16),
                    tooltip: l10n.projectsCopyFieldTooltip,
                    onPressed: () => CopyHelper.copy(context, budgetCtrl.text),
                  ),
                ),
              ),
            ),
            const SizedBox(width: 8),
            SizedBox(
              width: 120,
              child: SearchableDropdownField<String>(
                value: selectedCurrency,
                labelText: l10n.budgetCurrencyLabel,
                items: availableCurrencies
                    .map((c) => SearchableDropdownItem<String>(
                          value: c,
                          label: c,
                        ))
                    .toList(),
                onChanged: onCurrencyChanged,
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: AppDatePickerField(
                label: l10n.targetEndDateLabel,
                hint: l10n.targetEndDateHint,
                value: DateTime.tryParse(targetEndDateCtrl.text),
                onChanged: onTargetEndDateChanged,
              ),
            ),
          ],
        ),
        const SizedBox(height: 12),

        // Capabilities Checkboxes (Multi-Shipment & Multi-Company)
        CheckboxListTile(
          title: Text(l10n.allowMultiShipmentTitle),
          subtitle: Text(l10n.allowMultiShipmentSubtitle),
          value: allowMultiShipment,
          activeColor: AppTheme.cobalt,
          onChanged: onAllowMultiShipmentChanged,
        ),
        CheckboxListTile(
          title: Text(l10n.allowMultiCompanyTitle),
          subtitle: Text(l10n.allowMultiCompanySubtitle),
          value: allowMultiCompany,
          activeColor: AppTheme.cobalt,
          onChanged: onAllowMultiCompanyChanged,
        ),
        const SizedBox(height: 8),

        TextFormField(
          controller: notesCtrl,
          maxLines: 2,
          decoration: InputDecoration(
            labelText: l10n.projectNotesLabel,
            suffixIcon: IconButton(
              icon: const Icon(Icons.copy_rounded, size: 16),
              tooltip: l10n.projectsCopyFieldTooltip,
              onPressed: () => CopyHelper.copy(context, notesCtrl.text),
            ),
          ),
        ),
      ],
    );
  }
}
