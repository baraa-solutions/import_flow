import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/localization/domain_enum_labels.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';
import '../../../../core/widgets/copyable_data_helper.dart';
import '../../providers/customs_consultation_provider.dart';
import '../../services/clearance_expense_types_export_service.dart';
import 'clearance_expense_catalog_toolbar.dart';
import 'clearance_expense_type_dialogs.dart';

class ClearanceExpenseCatalogView extends ConsumerStatefulWidget {
  const ClearanceExpenseCatalogView({super.key});

  @override
  ConsumerState<ClearanceExpenseCatalogView> createState() =>
      _ClearanceExpenseCatalogViewState();
}

class _ClearanceExpenseCatalogViewState
    extends ConsumerState<ClearanceExpenseCatalogView> {
  String _mgmtExpenseSearch = '';
  String _mgmtExpenseCategory = 'All';
  final ScrollController _catalogVerticalScrollController = ScrollController();
  final ScrollController _catalogHorizontalScrollController = ScrollController();

  @override
  void dispose() {
    _catalogVerticalScrollController.dispose();
    _catalogHorizontalScrollController.dispose();
    super.dispose();
  }

  String _formatCategory(String cat, bool isArabic) {
    if (DomainEnums.legacyToCode(DomainEnumType.brokerExpenseCategory, cat) != null) {
      return DomainEnums.label(context.l10n, DomainEnumType.brokerExpenseCategory, cat);
    }
    if (isArabic) {
      if (cat.contains('(') && cat.contains(')')) {
        final start = cat.indexOf('(') + 1;
        final end = cat.indexOf(')');
        return cat.substring(start, end).trim();
      }
      return cat;
    }
    return cat.split('(').first.trim();
  }

  String _formatUnit(String unit, bool isArabic) {
    if (DomainEnums.legacyToCode(DomainEnumType.brokerUnit, unit) != null) {
      return DomainEnums.label(context.l10n, DomainEnumType.brokerUnit, unit);
    }
    if (isArabic) {
      if (unit.contains('(') && unit.contains(')')) {
        final start = unit.indexOf('(') + 1;
        final end = unit.indexOf(')');
        return unit.substring(start, end).trim();
      }
      return unit;
    }
    return unit.split('(').first.trim();
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final density = ref.watch(displayDensityProvider);
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';
    final expenseTypesAsync = ref.watch(clearanceExpenseTypesProvider);
    final headerFontSize = DisplayDensityMode.clampFontSize(density.tableHeaderFontSize);
    final cellFontSize = DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize);
    final secondaryFontSize = DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize);

    return expenseTypesAsync.when(
      loading: () => const Center(child: CircularProgressIndicator()),
      error: (e, s) => Center(child: Text('❌ Error: $e')),
      data: (expenses) {
        final filtered = expenses.where((exp) {
          if (_mgmtExpenseCategory != 'All' &&
              DomainEnums.legacyToCode(DomainEnumType.brokerExpenseCategory, exp.category) !=
                  _mgmtExpenseCategory) {
            return false;
          }
          if (_mgmtExpenseSearch.isNotEmpty) {
            final q = _mgmtExpenseSearch.toLowerCase();
            return exp.expenseCode.toLowerCase().contains(q) ||
                exp.nameAr.toLowerCase().contains(q) ||
                (exp.nameEn?.toLowerCase().contains(q) ?? false);
          }
          return true;
        }).toList();

        return SelectionArea(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              ClearanceExpenseCatalogToolbar(
                searchQuery: _mgmtExpenseSearch,
                selectedCategory: _mgmtExpenseCategory,
                filtered: filtered,
                onSearchChanged: (v) => setState(() => _mgmtExpenseSearch = v),
                onCategoryChanged: (v) => setState(() => _mgmtExpenseCategory = v),
              ),
              const SizedBox(height: 12),
              Expanded(
                child: Card(
                  elevation: 2,
                  child: LayoutBuilder(
                    builder: (context, constraints) {
                      return Scrollbar(
                        controller: _catalogVerticalScrollController,
                        thumbVisibility: true,
                        child: SingleChildScrollView(
                          controller: _catalogVerticalScrollController,
                          scrollDirection: Axis.vertical,
                          child: Scrollbar(
                            controller: _catalogHorizontalScrollController,
                            thumbVisibility: true,
                            trackVisibility: true,
                            notificationPredicate: (notif) =>
                                notif.depth == 1 || notif.metrics.axis == Axis.horizontal,
                            child: SingleChildScrollView(
                              controller: _catalogHorizontalScrollController,
                              scrollDirection: Axis.horizontal,
                              child: ConstrainedBox(
                                constraints: BoxConstraints(minWidth: constraints.maxWidth),
                                child: DataTable(
                                  columnSpacing: density.byDensity(18.0, 14.0, 10.0),
                                  horizontalMargin: density.byDensity(16.0, 12.0, 8.0),
                                  headingRowHeight: density.tableHeadingHeight,
                                  dataRowMinHeight: density.tableRowHeight,
                                  dataRowMaxHeight: density.tableRowHeight + 16,
                                  headingRowColor: WidgetStateProperty.all(AppTheme.charcoal),
                                  headingTextStyle: TextStyle(
                                    color: AppTheme.white,
                                    fontWeight: FontWeight.bold,
                                    fontSize: headerFontSize,
                                  ),
                                  columns: [
                                    DataColumn(label: Text(l.actionsCol)),
                                    DataColumn(label: Text(l.expenseCodeCol)),
                                    DataColumn(label: Text(l.expenseNameArCol)),
                                    DataColumn(label: Text(l.expenseNameEnCol)),
                                    DataColumn(label: Text(l.expenseCategoryCol)),
                                    DataColumn(label: Text(l.calculationUnitCol)),
                                    DataColumn(label: Text(l.defaultCurrencyCol)),
                                  ],
                                  rows: filtered.map((exp) {
                                    final rowSummary =
                                        ClearanceExpenseTypesExportService.toRowSummary(
                                      exp,
                                      l,
                                      isArabic: isArabic,
                                    );
                                    final catText = _formatCategory(exp.category, isArabic);
                                    final unitText = _formatUnit(exp.defaultUnit, isArabic);
                                    return DataRow(
                                      cells: [
                                        DataCell(
                                          Container(
                                            decoration: BoxDecoration(
                                              color: AppTheme.charcoalSurface,
                                              borderRadius: BorderRadius.circular(6),
                                              border: Border.all(color: AppTheme.cloudWhite),
                                            ),
                                            child: Row(
                                              mainAxisSize: MainAxisSize.min,
                                              children: [
                                                IconButton(
                                                  icon: const Icon(Icons.edit_rounded,
                                                      size: 17, color: AppTheme.cobalt),
                                                  tooltip: l.editExpenseTooltip,
                                                  splashRadius: 16,
                                                  constraints: const BoxConstraints(
                                                      minWidth: 32, minHeight: 32),
                                                  padding: EdgeInsets.zero,
                                                  onPressed: () => ClearanceExpenseTypeDialogs.showEdit(
                                                      context, ref, exp),
                                                ),
                                                Container(
                                                    width: 1, height: 16, color: AppTheme.cloudWhite),
                                                IconButton(
                                                  icon: const Icon(Icons.delete_outline_rounded,
                                                      size: 17, color: AppTheme.crimson),
                                                  tooltip: l.deleteExpenseTooltip,
                                                  splashRadius: 16,
                                                  constraints: const BoxConstraints(
                                                      minWidth: 32, minHeight: 32),
                                                  padding: EdgeInsets.zero,
                                                  onPressed: () =>
                                                      ClearanceExpenseTypeDialogs.showDeleteConfirm(
                                                          context, ref, exp),
                                                ),
                                                Container(
                                                    width: 1, height: 16, color: AppTheme.cloudWhite),
                                                IconButton(
                                                  icon: const Icon(
                                                      Icons.control_point_duplicate_rounded,
                                                      size: 16,
                                                      color: AppTheme.cobalt),
                                                  tooltip: l.cloneRowTooltip,
                                                  splashRadius: 16,
                                                  constraints: const BoxConstraints(
                                                      minWidth: 32, minHeight: 32),
                                                  padding: EdgeInsets.zero,
                                                  onPressed: () => ClearanceExpenseTypeDialogs.showAdd(
                                                      context, ref,
                                                      template: exp),
                                                ),
                                                Container(
                                                    width: 1, height: 16, color: AppTheme.cloudWhite),
                                                IconButton(
                                                  icon: const Icon(Icons.copy_rounded,
                                                      size: 16, color: AppTheme.textMuted),
                                                  tooltip: l.copyExpenseRowSummaryTooltip,
                                                  splashRadius: 16,
                                                  constraints: const BoxConstraints(
                                                      minWidth: 32, minHeight: 32),
                                                  padding: EdgeInsets.zero,
                                                  onPressed: () =>
                                                      CopyHelper.copy(context, rowSummary),
                                                ),
                                              ],
                                            ),
                                          ),
                                        ),
                                        DataCell(
                                          CopyableTableCell(
                                            value: exp.expenseCode,
                                            rowSummary: rowSummary,
                                            child: InkWell(
                                              onTap: () => CopyHelper.copy(context, exp.expenseCode),
                                              borderRadius: BorderRadius.circular(4),
                                              child: Container(
                                                padding: const EdgeInsets.symmetric(
                                                    horizontal: 6, vertical: 2),
                                                decoration: BoxDecoration(
                                                  color: AppTheme.cobalt.withValues(alpha: 0.08),
                                                  borderRadius: BorderRadius.circular(4),
                                                  border: Border.all(
                                                      color: AppTheme.cobalt.withValues(alpha: 0.3)),
                                                ),
                                                child: Row(
                                                  mainAxisSize: MainAxisSize.min,
                                                  children: [
                                                    Text(exp.expenseCode,
                                                        style: TextStyle(
                                                            fontWeight: FontWeight.bold,
                                                            color: AppTheme.cobalt,
                                                            fontSize: secondaryFontSize)),
                                                    const SizedBox(width: 4),
                                                    const Icon(Icons.copy_rounded,
                                                        size: 12, color: AppTheme.cobalt),
                                                  ],
                                                ),
                                              ),
                                            ),
                                          ),
                                        ),
                                        DataCell(
                                          ConstrainedBox(
                                            constraints: const BoxConstraints(maxWidth: 220),
                                            child: CopyableTableCell(
                                              value: exp.nameAr,
                                              rowSummary: rowSummary,
                                              child: Text(
                                                exp.nameAr,
                                                style: TextStyle(
                                                    fontWeight: FontWeight.bold,
                                                    fontSize: cellFontSize),
                                                maxLines: 2,
                                                overflow: TextOverflow.ellipsis,
                                              ),
                                            ),
                                          ),
                                        ),
                                        DataCell(
                                          ConstrainedBox(
                                            constraints: const BoxConstraints(maxWidth: 220),
                                            child: CopyableTableCell(
                                              value: exp.nameEn ?? '-',
                                              rowSummary: rowSummary,
                                              child: Text(
                                                exp.nameEn ?? '-',
                                                style: TextStyle(fontSize: cellFontSize),
                                                maxLines: 2,
                                                overflow: TextOverflow.ellipsis,
                                              ),
                                            ),
                                          ),
                                        ),
                                        DataCell(
                                          ConstrainedBox(
                                            constraints: const BoxConstraints(maxWidth: 160),
                                            child: CopyableTableCell(
                                              value: catText,
                                              rowSummary: rowSummary,
                                              child: Text(
                                                catText,
                                                style: TextStyle(fontSize: secondaryFontSize),
                                                maxLines: 2,
                                                overflow: TextOverflow.ellipsis,
                                              ),
                                            ),
                                          ),
                                        ),
                                        DataCell(
                                          ConstrainedBox(
                                            constraints: const BoxConstraints(maxWidth: 130),
                                            child: CopyableTableCell(
                                              value: unitText,
                                              rowSummary: rowSummary,
                                              child: Text(
                                                unitText,
                                                style: TextStyle(fontSize: secondaryFontSize),
                                                maxLines: 2,
                                                overflow: TextOverflow.ellipsis,
                                              ),
                                            ),
                                          ),
                                        ),
                                        DataCell(
                                          CopyableTableCell(
                                            value: exp.defaultCurrency ?? '-',
                                            rowSummary: rowSummary,
                                            child: Text(
                                              exp.defaultCurrency ?? '-',
                                              style: TextStyle(
                                                  fontWeight: FontWeight.w600,
                                                  fontSize: secondaryFontSize),
                                            ),
                                          ),
                                        ),
                                      ],
                                    );
                                  }).toList(),
                                ),
                              ),
                            ),
                          ),
                        ),
                      );
                    },
                  ),
                ),
              ),
            ],
          ),
        );
      },
    );
  }
}
