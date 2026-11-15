import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../models/item_price_history_model.dart';
import '../models/item_price_trends_model.dart';
import 'price_history_tsv_helper.dart';

/// Price History Timeline Table (MD-ITEM-001)
/// Timeline of historical procurement deals, landed cost in single currency,
/// and customs/logistics markup percentage with deep-dive inspection.
class PriceHistoryTimelineTable extends ConsumerStatefulWidget {
  final ItemPriceTrendsModel trends;
  final ValueChanged<ItemPriceHistoryModel>? onInspectBreakdown;

  const PriceHistoryTimelineTable({
    super.key,
    required this.trends,
    this.onInspectBreakdown,
  });

  @override
  ConsumerState<PriceHistoryTimelineTable> createState() =>
      _PriceHistoryTimelineTableState();
}

class _PriceHistoryTimelineTableState
    extends ConsumerState<PriceHistoryTimelineTable> {
  final ScrollController _horizontalScrollController = ScrollController();
  final ScrollController _verticalScrollController = ScrollController();

  @override
  void dispose() {
    _horizontalScrollController.dispose();
    _verticalScrollController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final density = ref.watch(displayDensityProvider);
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final l10n = context.l10n;
    final isArabic = l10n.isArabic;
    final history = widget.trends.history;
    final currencyLabel = isArabic ? 'جنيه' : 'EGP';

    // Identify lowest and highest price records for visual highlights
    double minPrice = double.infinity;
    double maxPrice = -double.infinity;
    for (final h in history) {
      if (h.unitPriceFx < minPrice) minPrice = h.unitPriceFx;
      if (h.unitPriceFx > maxPrice) maxPrice = h.unitPriceFx;
    }

    return Container(
      decoration: AppTheme.cardDecorationOf(context),
      clipBehavior: Clip.antiAlias,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
            decoration: BoxDecoration(
              color: isDark ? AppTheme.darkCardBackground : const Color(0xFFF8FAFC),
              border: Border(bottom: BorderSide(color: isDark ? AppTheme.darkBorder : AppTheme.border, width: 1)),
            ),
            child: Row(
              children: [
                Icon(Icons.history_edu_rounded, size: 20, color: isDark ? AppTheme.darkTextPrimary : AppTheme.cobalt),
                const SizedBox(width: 8),
                Expanded(
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Flexible(
                        child: Text(
                          isArabic ? 'سجل الصفقات التاريخية وتكلفة الوصول الفعلية' : 'Historical Deals & Landed Cost Ledger',
                          style: TextStyle(fontSize: density.tableHeaderFontSize + 1, fontWeight: FontWeight.bold, color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal),
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                      const SizedBox(width: 8),
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                        decoration: BoxDecoration(color: AppTheme.cobalt.withValues(alpha: 0.12), borderRadius: BorderRadius.circular(10)),
                        child: Text(
                          isArabic ? '${history.length} صفقات مسجلة' : '${history.length} deals recorded',
                          style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: AppTheme.cobalt),
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: 8),
                AppButton(
                  label: l10n.copyTable,
                  icon: Icons.copy_rounded,
                  variant: AppButtonVariant.secondary,
                  size: AppButtonSize.small,
                  onPressed: history.isEmpty
                      ? null
                      : () => PriceHistoryTsvHelper.copyTableAsTsv(context: context, history: history),
                ),
              ],
            ),
          ),
          if (history.isEmpty)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 40),
              child: Center(
                child: Column(
                  children: [
                    Icon(Icons.receipt_long_outlined, size: 48, color: AppTheme.textSecondaryOf(context)),
                    const SizedBox(height: 10),
                    Text(
                      isArabic ? 'لا توجد صفقات سابقة مسجلة لهذا الصنف حتى الآن' : 'No historical deals recorded for this item yet',
                      style: TextStyle(fontSize: density.tableCellPrimaryFontSize, color: AppTheme.textSecondaryOf(context)),
                    ),
                  ],
                ),
              ),
            )
          else
            Scrollbar(
              controller: _horizontalScrollController,
              thumbVisibility: true,
              child: SingleChildScrollView(
                controller: _horizontalScrollController,
                scrollDirection: Axis.horizontal,
                child: ConstrainedBox(
                  constraints: const BoxConstraints(minWidth: 1080),
                  child: DataTable(
                    headingRowHeight: 40,
                    dataRowMinHeight: 46,
                    dataRowMaxHeight: 52,
                    horizontalMargin: 16,
                    columnSpacing: 18,
                    headingRowColor: WidgetStateProperty.all(
                      isDark ? AppTheme.darkElevatedSurface : const Color(0xFFF1F5F9),
                    ),
                    columns: [
                      const DataColumn(label: Text('#', style: _headerStyle)),
                      DataColumn(label: Text(l10n.priceTrendsColDealDate, style: _headerStyle)),
                      DataColumn(label: Text(l10n.priceTrendsColPoNumber, style: _headerStyle)),
                      DataColumn(label: Text(l10n.priceTrendsColImportFile, style: _headerStyle)),
                      DataColumn(label: Text(l10n.priceTrendsColSupplier, style: _headerStyle)),
                      DataColumn(numeric: true, label: Text(l10n.priceTrendsColQuantity, style: _headerStyle)),
                      DataColumn(numeric: true, label: Text(l10n.priceTrendsColUnitPriceFx, style: _headerStyle)),
                      DataColumn(numeric: true, label: Text(l10n.priceTrendsColExchangeRate, style: _headerStyle)),
                      DataColumn(numeric: true, label: Text(l10n.priceTrendsColPurchasePriceEgp, style: _headerStyle)),
                      DataColumn(numeric: true, label: Text(l10n.priceTrendsColLandedCostEgp, style: _headerStyle)),
                      DataColumn(numeric: true, label: Text(l10n.priceTrendsColMarkupPct, style: _headerStyle)),
                      DataColumn(label: Text(l10n.actions, style: _headerStyle)),
                    ],
                    rows: history.asMap().entries.map((entry) {
                      final idx = entry.key + 1;
                      final deal = entry.value;
                      final isLowest = deal.unitPriceFx == minPrice && history.length > 1;
                      final isHighest = deal.unitPriceFx == maxPrice && history.length > 1;
                      final rowBg = isLowest
                          ? (isDark ? const Color(0x1A27AE60) : const Color(0x142ECC71))
                          : isHighest
                              ? (isDark ? const Color(0x1AC0392B) : const Color(0x12E74C3C))
                              : const Color(0x00000000);

                      return DataRow(
                        color: WidgetStateProperty.all(rowBg),
                        cells: [
                          _cellText(idx.toString(), density.tableCellSecondaryFontSize, color: AppTheme.textSecondaryOf(context)),
                          _cellText(deal.poDate ?? '-', density.tableCellPrimaryFontSize, weight: FontWeight.w500),
                          _copyableCell(deal.poNumber, context, density.tableCellPrimaryFontSize, color: AppTheme.cobalt),
                          _copyableCell(deal.importFileCode, context, density.tableCellPrimaryFontSize),
                          DataCell(
                            ConstrainedBox(
                              constraints: const BoxConstraints(maxWidth: 160),
                              child: Text(deal.supplierName ?? '-', style: TextStyle(fontSize: density.tableCellPrimaryFontSize), overflow: TextOverflow.ellipsis),
                            ),
                          ),
                          _cellText(deal.quantity?.toStringAsFixed(0) ?? '-', density.tableCellPrimaryFontSize, fontFamily: 'monospace'),
                          _priceFxCell(deal, isLowest, isHighest, isDark, density.tableCellPrimaryFontSize, l10n),
                          _cellText(deal.exchangeRate.toStringAsFixed(2), density.tableCellPrimaryFontSize, color: AppTheme.textSecondaryOf(context)),
                          _cellText(
                            deal.unitPriceEgp != null ? '${deal.unitPriceEgp!.toStringAsFixed(2)} $currencyLabel' : '-',
                            density.tableCellPrimaryFontSize,
                            weight: FontWeight.w600,
                          ),
                          _cellText(
                            deal.landedCostEgp != null ? '${deal.landedCostEgp!.toStringAsFixed(2)} $currencyLabel' : l10n.priceTrendsStatusSettling,
                            density.tableCellPrimaryFontSize,
                            weight: FontWeight.bold,
                            color: deal.landedCostEgp != null
                                ? (isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal)
                                : AppTheme.textSecondaryOf(context),
                          ),
                          _markupCell(deal.landedCostMarkup),
                          DataCell(
                            IconButton(
                              icon: const Icon(Icons.pie_chart_outline_rounded, size: 19, color: AppTheme.cobalt),
                              tooltip: isArabic ? 'تفكيك تكلفة الوصول' : 'Inspect Landed Cost Breakdown',
                              onPressed: () => widget.onInspectBreakdown?.call(deal),
                            ),
                          ),
                        ],
                      );
                    }).toList(),
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }

  DataCell _cellText(String text, double fontSize, {FontWeight? weight, Color? color, String? fontFamily}) {
    return DataCell(Text(text, style: TextStyle(fontSize: fontSize, fontWeight: weight, color: color, fontFamily: fontFamily)));
  }

  DataCell _copyableCell(String? text, BuildContext context, double fontSize, {Color? color}) {
    if (text == null) return _cellText('-', fontSize);
    return DataCell(
      InkWell(
        onTap: () => CopyHelper.copy(context, text),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(text, style: TextStyle(fontSize: fontSize, fontWeight: FontWeight.w600, color: color)),
            if (color != null) ...[
              const SizedBox(width: 4),
              Icon(Icons.copy_rounded, size: 13, color: color.withValues(alpha: 0.7)),
            ],
          ],
        ),
      ),
    );
  }

  DataCell _priceFxCell(ItemPriceHistoryModel deal, bool isLowest, bool isHighest, bool isDark, double fontSize, AppLocalizations l10n) {
    final color = isLowest ? AppTheme.flatEmerald : isHighest ? AppTheme.flatCrimson : (isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal);
    return DataCell(Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Text('${deal.unitPriceFx.toStringAsFixed(2)} ${deal.currency}', style: TextStyle(fontSize: fontSize, fontWeight: FontWeight.bold, color: color)),
        if (isLowest) ...[
          const SizedBox(width: 4),
          _priceBadge(l10n.priceTrendsBadgeLowest, AppTheme.flatEmerald),
        ] else if (isHighest) ...[
          const SizedBox(width: 4),
          _priceBadge(l10n.priceTrendsBadgeHighest, AppTheme.flatCrimson),
        ],
      ],
    ));
  }

  DataCell _markupCell(double? markup) {
    if (markup == null) return _cellText('-', 11.5);
    final color = markup <= 25.0 ? AppTheme.flatEmerald : markup <= 45.0 ? AppTheme.flatCobalt : AppTheme.flatOrange;
    return DataCell(Container(
      padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2.5),
      decoration: BoxDecoration(color: color.withValues(alpha: 0.1), borderRadius: BorderRadius.circular(6)),
      child: Text('+${markup.toStringAsFixed(1)}%', style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.bold, color: color)),
    ));
  }

  Widget _priceBadge(String label, Color color) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 1),
      decoration: BoxDecoration(color: color.withValues(alpha: 0.15), borderRadius: BorderRadius.circular(4)),
      child: Text(label, style: TextStyle(fontSize: 9.5, fontWeight: FontWeight.bold, color: color)),
    );
  }
}

const TextStyle _headerStyle = TextStyle(
  fontWeight: FontWeight.bold,
  fontSize: 12.5,
  fontFamily: 'Cairo',
);
