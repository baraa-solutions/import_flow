import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';
import '../../../../core/widgets/buttons/app_button.dart';
import '../../../../core/widgets/copyable_data_helper.dart';
import '../../../../core/widgets/searchable_dropdown_field.dart';
import '../../models/customs_consultation_model.dart';
import '../../services/clearance_expense_types_export_service.dart';
import 'clearance_expense_type_dialogs.dart';

class ClearanceExpenseCatalogToolbar extends ConsumerWidget {
  final String searchQuery;
  final String selectedCategory;
  final List<ClearanceExpenseTypeModel> filtered;
  final ValueChanged<String> onSearchChanged;
  final ValueChanged<String> onCategoryChanged;

  const ClearanceExpenseCatalogToolbar({
    super.key,
    required this.searchQuery,
    required this.selectedCategory,
    required this.filtered,
    required this.onSearchChanged,
    required this.onCategoryChanged,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final density = ref.watch(displayDensityProvider);

    return Card(
      elevation: 1,
      child: Padding(
        padding: density.cardPadding,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Wrap(
              spacing: 12,
              runSpacing: 10,
              alignment: WrapAlignment.spaceBetween,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                Wrap(
                  spacing: 12,
                  runSpacing: 10,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    SizedBox(
                      width: 240,
                      child: TextField(
                        style: TextStyle(
                          fontSize: DisplayDensityMode.clampFontSize(density.inputFontSize),
                        ),
                        decoration: InputDecoration(
                          hintText: l.searchExpenseCatalogHint,
                          prefixIcon: const Icon(Icons.search, size: 18),
                          suffixIcon: searchQuery.isNotEmpty
                              ? Row(
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    IconButton(
                                      icon: const Icon(Icons.copy_rounded, size: 16),
                                      tooltip: l.copyExpenseRowSummaryTooltip,
                                      onPressed: () => CopyHelper.copy(context, searchQuery),
                                    ),
                                    IconButton(
                                      icon: const Icon(Icons.clear, size: 16),
                                      onPressed: () => onSearchChanged(''),
                                    ),
                                  ],
                                )
                              : null,
                          border: OutlineInputBorder(borderRadius: BorderRadius.circular(8)),
                          contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                          isDense: true,
                        ),
                        onChanged: onSearchChanged,
                      ),
                    ),
                    SizedBox(
                      width: 250,
                      child: SearchableDropdownField<String>(
                        value: selectedCategory,
                        labelText: l.filterCategoryLabel,
                        items: [
                          SearchableDropdownItem(value: 'All', label: l.allCategoriesItem),
                          ...ClearanceExpenseTypeDialogs.brokerCategoryItems(l),
                        ],
                        onChanged: (v) => onCategoryChanged(v ?? 'All'),
                      ),
                    ),
                  ],
                ),
                AppButton(
                  label: l.addNewExpenseTypeBtn,
                  icon: Icons.add,
                  variant: AppButtonVariant.primary,
                  size: AppButtonSize.small,
                  onPressed: () => ClearanceExpenseTypeDialogs.showAdd(context, ref),
                ),
              ],
            ),
            const SizedBox(height: 10),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              alignment: WrapAlignment.spaceBetween,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    AppButton(
                      label: l.expenseCatalogExportExcelBtn,
                      icon: Icons.table_view_rounded,
                      variant: AppButtonVariant.success,
                      size: AppButtonSize.small,
                      onPressed: () => ClearanceExpenseTypesExportService.exportExcel(context, filtered),
                    ),
                    AppButton(
                      label: l.expenseCatalogExportPdfBtn,
                      icon: Icons.picture_as_pdf_rounded,
                      variant: AppButtonVariant.danger,
                      size: AppButtonSize.small,
                      onPressed: () =>
                          ClearanceExpenseTypesExportService.printOrSavePdf(context, filtered),
                    ),
                    AppButton(
                      label: l.expenseCatalogExportTsvBtn,
                      icon: Icons.grid_on_rounded,
                      variant: AppButtonVariant.secondary,
                      size: AppButtonSize.small,
                      onPressed: () => ClearanceExpenseTypesExportService.exportTsv(context, filtered),
                    ),
                    AppButton(
                      label: l.expenseCatalogCopyDossierBtn,
                      icon: Icons.copy_all_rounded,
                      variant: AppButtonVariant.secondary,
                      size: AppButtonSize.small,
                      onPressed: () => ClearanceExpenseTypesExportService.copyDossier(context, filtered),
                    ),
                  ],
                ),
                Text(
                  l.expenseCatalogTotalCountLabel(filtered.length),
                  style: TextStyle(
                    fontSize: DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize),
                    fontWeight: FontWeight.bold,
                    color: AppTheme.textStrong,
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
