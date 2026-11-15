import 'package:flutter/material.dart';

import '../../../core/helpers/table_copy_helper.dart';
import '../../../core/localization/app_localizations.dart';
import '../models/item_price_history_model.dart';

/// TSV export helper for Price History Timeline deals table.
class PriceHistoryTsvHelper {
  const PriceHistoryTsvHelper._();

  /// Formats historical deals as TSV rows with localized headers and copies to clipboard.
  static void copyTableAsTsv({
    required BuildContext context,
    required List<ItemPriceHistoryModel> history,
  }) {
    final l10n = context.l10n;
    final headers = [
      '#',
      l10n.priceTrendsColDealDate,
      l10n.priceTrendsColPoNumber,
      l10n.priceTrendsColImportFile,
      l10n.priceTrendsColSupplier,
      l10n.priceTrendsColQuantity,
      l10n.priceTrendsColUnitPriceFx,
      l10n.priceTrendsColCurrency,
      l10n.priceTrendsColExchangeRate,
      l10n.priceTrendsColPurchasePriceEgp,
      l10n.priceTrendsColLandedCostEgp,
      l10n.priceTrendsColMarkupPct,
    ];

    final rows = history.asMap().entries.map((entry) {
      final idx = entry.key + 1;
      final h = entry.value;
      return [
        idx.toString(),
        h.poDate ?? '',
        h.poNumber ?? '',
        h.importFileCode ?? '',
        h.supplierName ?? '',
        h.quantity?.toStringAsFixed(0) ?? '',
        h.unitPriceFx.toStringAsFixed(2),
        h.currency,
        h.exchangeRate.toStringAsFixed(2),
        h.unitPriceEgp?.toStringAsFixed(2) ?? '',
        h.landedCostEgp?.toStringAsFixed(2) ?? '',
        h.landedCostMarkup != null ? '${h.landedCostMarkup!.toStringAsFixed(1)}%' : '',
      ];
    }).toList();

    TableCopyHelper.copyTable(context, headers, rows);
  }
}
