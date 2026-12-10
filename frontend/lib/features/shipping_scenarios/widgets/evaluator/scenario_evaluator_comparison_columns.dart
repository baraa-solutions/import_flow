import 'package:flutter/material.dart';

import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/theme/app_theme.dart';
import 'package:frontend/core/theme/density_provider.dart';
import 'package:frontend/core/widgets/widgets.dart';

import '../../models/shipping_scenario_model.dart';

/// Column definitions for [ScenarioEvaluatorCarrierTable]'s side-by-side comparison table.
List<EnterpriseColumn<Map<String, dynamic>>> buildScenarioComparisonColumns({
  required AppLocalizations l,
  required DisplayDensityMode density,
}) {
  final cellFontSize = DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize);

  return [
    EnterpriseColumn<Map<String, dynamic>>(
      id: 'index',
      title: '#',
      width: 50,
      cellBuilder: (ctx, c, i) => Text(
        '${(c['index'] as int) + 1}',
        style: TextStyle(fontWeight: FontWeight.bold, fontSize: cellFontSize),
      ),
      searchValue: (c) => '${(c['index'] as int) + 1}',
    ),
    EnterpriseColumn<Map<String, dynamic>>(
      id: 'provider_name',
      title: l.shippingLineCol,
      width: 140,
      cellBuilder: (ctx, c, i) {
        final item = c['item'] as ShippingScenarioItemModel;
        return Text(
          item.providerName,
          style: TextStyle(fontWeight: FontWeight.bold, color: AppTheme.cobalt, fontSize: cellFontSize),
        );
      },
      searchValue: (c) => (c['item'] as ShippingScenarioItemModel).providerName,
    ),
    EnterpriseColumn<Map<String, dynamic>>(
      id: 'total_quote',
      title: l.totalQuoteValue,
      width: 130,
      isNumeric: true,
      cellBuilder: (ctx, c, i) {
        final item = c['item'] as ShippingScenarioItemModel;
        final totalStr = item.totalQuotationAmount != null
            ? '${item.totalQuotationAmount!.toStringAsFixed(0)} ${item.quotationCurrency ?? ""}'
            : '—';
        return item.totalQuotationAmount != null
            ? Text(totalStr, style: TextStyle(fontWeight: FontWeight.bold, color: AppTheme.crimson, fontSize: cellFontSize))
            : Tooltip(
                message: l.rateMissingWarning(item.quotationCurrency ?? '—'),
                child: Text('—', style: TextStyle(color: AppTheme.wcagOrange, fontWeight: FontWeight.bold, fontSize: cellFontSize)),
              );
      },
      searchValue: (c) => (c['item'] as ShippingScenarioItemModel).totalQuotationAmount?.toString() ?? '',
    ),
    EnterpriseColumn<Map<String, dynamic>>(
      id: 'expected_wh_date',
      title: l.whDateCol,
      width: 110,
      cellBuilder: (ctx, c, i) => Text(
        '${c["expectedWhDate"]}',
        style: TextStyle(fontWeight: FontWeight.bold, color: AppTheme.emerald, fontSize: cellFontSize),
      ),
      searchValue: (c) => '${c["expectedWhDate"]}',
    ),
    EnterpriseColumn<Map<String, dynamic>>(
      id: 'total_days',
      title: l.avgTransitMetric,
      width: 90,
      isNumeric: true,
      cellBuilder: (ctx, c, i) => Text(
        '${c["totalDays"]} d',
        style: TextStyle(fontWeight: FontWeight.bold, color: AppTheme.cobalt, fontSize: cellFontSize),
      ),
      searchValue: (c) => '${c["totalDays"]}',
    ),
    EnterpriseColumn<Map<String, dynamic>>(
      id: 'customs_broker',
      title: l.customsBrokerLabel,
      width: 140,
      cellBuilder: (ctx, c, i) {
        final item = c['item'] as ShippingScenarioItemModel;
        return Text(
          item.customsBrokerName ?? '-',
          style: TextStyle(fontWeight: FontWeight.w600, fontSize: cellFontSize),
        );
      },
      searchValue: (c) => (c['item'] as ShippingScenarioItemModel).customsBrokerName ?? '',
    ),
    EnterpriseColumn<Map<String, dynamic>>(
      id: 'route',
      title: '${l.portOfLoadingCol} / ${l.portOfDischargeCol}',
      width: 150,
      cellBuilder: (ctx, c, i) {
        final item = c['item'] as ShippingScenarioItemModel;
        return Text(
          '${item.polName ?? "-"} ➔ ${item.podName ?? "-"}',
          style: TextStyle(fontSize: cellFontSize),
        );
      },
      searchValue: (c) {
        final item = c['item'] as ShippingScenarioItemModel;
        return '${item.polName} ${item.podName}';
      },
    ),
    EnterpriseColumn<Map<String, dynamic>>(
      id: 'vessel',
      title: l.vesselNameCol,
      width: 130,
      cellBuilder: (ctx, c, i) {
        final item = c['item'] as ShippingScenarioItemModel;
        return Text('${item.vesselName} (${item.voyageNumber ?? "-"})', style: TextStyle(fontSize: cellFontSize));
      },
      searchValue: (c) => (c['item'] as ShippingScenarioItemModel).vesselName,
    ),
    EnterpriseColumn<Map<String, dynamic>>(
      id: 'sailing_date',
      title: l.sailingDateCol,
      width: 105,
      cellBuilder: (ctx, c, i) => Text((c['item'] as ShippingScenarioItemModel).sailingDate, style: TextStyle(fontSize: cellFontSize)),
      searchValue: (c) => (c['item'] as ShippingScenarioItemModel).sailingDate,
    ),
    EnterpriseColumn<Map<String, dynamic>>(
      id: 'eta_date',
      title: l.estimatedArrivalDateCol,
      width: 105,
      cellBuilder: (ctx, c, i) => Text((c['item'] as ShippingScenarioItemModel).estimatedArrivalDate, style: TextStyle(fontSize: cellFontSize)),
      searchValue: (c) => (c['item'] as ShippingScenarioItemModel).estimatedArrivalDate,
    ),
    EnterpriseColumn<Map<String, dynamic>>(
      id: 'free_time',
      title: l.freeTimeDaysCol,
      width: 90,
      isNumeric: true,
      cellBuilder: (ctx, c, i) {
        final item = c['item'] as ShippingScenarioItemModel;
        return Text(
          '${item.freeTimeDays} d',
          style: TextStyle(fontWeight: FontWeight.bold, color: AppTheme.cobalt, fontSize: cellFontSize),
        );
      },
      searchValue: (c) => (c['item'] as ShippingScenarioItemModel).freeTimeDays.toString(),
    ),
    EnterpriseColumn<Map<String, dynamic>>(
      id: 'risk_level',
      title: l.riskLevelCol,
      width: 100,
      cellBuilder: (ctx, c, i) {
        final item = c['item'] as ShippingScenarioItemModel;
        return AppStatusBadge(
          label: item.riskLevel,
          severity: item.riskLevel == 'High'
              ? AppSeverity.danger
              : item.riskLevel == 'Medium'
                  ? AppSeverity.warning
                  : AppSeverity.success,
        );
      },
      searchValue: (c) => (c['item'] as ShippingScenarioItemModel).riskLevel,
    ),
    EnterpriseColumn<Map<String, dynamic>>(
      id: 'status',
      title: l.statusCol,
      width: 120,
      cellBuilder: (ctx, c, i) {
        final item = c['item'] as ShippingScenarioItemModel;
        return Text(
          item.isExcludedFromAverage ? l.excludedFromAvg : l.includedInAvg,
          style: TextStyle(
            color: item.isExcludedFromAverage ? AppTheme.crimson : AppTheme.cobalt,
            fontSize: cellFontSize,
          ),
        );
      },
      searchValue: (c) => (c['item'] as ShippingScenarioItemModel).isExcludedFromAverage ? 'Excluded' : 'Included',
    ),
  ];
}
