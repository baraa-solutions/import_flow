import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';
import '../../../../core/widgets/app_status_badge.dart';
import '../../../../core/widgets/copyable_data_helper.dart';
import '../customs_regimes_provider.dart';

class GuaranteeBondTrackingTable extends ConsumerWidget {
  final List<CustomsRegimeItem> items;
  final ValueChanged<CustomsRegimeItem> onSelect;
  final ValueChanged<CustomsRegimeItem> onSettle;

  const GuaranteeBondTrackingTable({
    super.key,
    required this.items,
    required this.onSelect,
    required this.onSettle,
  });

  String _formatRegimeType(AppLocalizations l10n, String type) {
    switch (type) {
      case 'TEMPORARY_ADMISSION':
        return l10n.customsRegimesTypeTempAdmission;
      case 'DRAWBACK':
        return l10n.customsRegimesTypeDrawback;
      case 'FREE_ZONE':
        return l10n.customsRegimesTypeFreeZone;
      case 'CUSTOMS_WAREHOUSE':
        return l10n.customsRegimesTypeWarehouse;
      case 'TRANSIT':
        return l10n.customsRegimesTypeTransit;
      default:
        return type;
    }
  }

  String _formatGuaranteeType(AppLocalizations l10n, String? type) {
    switch (type) {
      case 'LETTER_OF_GUARANTEE':
        return l10n.customsRegimesTypeBankLg;
      case 'CASH_DEPOSIT':
        return l10n.customsRegimesTypeCashDeposit;
      case 'INSURANCE_POLICY':
        return l10n.customsRegimesTypeInsurancePolicy;
      case 'PROMISSORY_NOTE':
        return l10n.customsRegimesTypePromissoryNote;
      default:
        return l10n.customsRegimesUnspecified;
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final density = ref.watch(displayDensityProvider);
    final l10n = context.l10n;
    final marginH = density.contentPadding.left;
    final headerFontSize = DisplayDensityMode.clampFontSize(density.tableHeaderFontSize);
    final cellFontSize = DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize);
    final secondaryFontSize = DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize);
    final headerStyle = TextStyle(fontWeight: FontWeight.bold, fontSize: headerFontSize);

    if (items.isEmpty) {
      return Card(
        elevation: 0,
        margin: EdgeInsets.symmetric(horizontal: marginH),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(10),
          side: const BorderSide(color: AppTheme.border),
        ),
        child: Padding(
          padding: density.contentPadding,
          child: Center(
            child: Text(
              l10n.customsRegimesEmptyRecords,
              style: TextStyle(color: AppTheme.textMuted, fontSize: cellFontSize),
            ),
          ),
        ),
      );
    }

    return Card(
      elevation: 0,
      margin: EdgeInsets.symmetric(horizontal: marginH),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(10),
        side: const BorderSide(color: AppTheme.border),
      ),
      child: ClipRRect(
        borderRadius: BorderRadius.circular(10),
        child: LayoutBuilder(
          builder: (context, constraints) => SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: ConstrainedBox(
              constraints: BoxConstraints(minWidth: constraints.maxWidth),
              child: DataTable(
                headingRowColor: WidgetStateProperty.all(AppTheme.sorourSurfaceTint),
                headingRowHeight: density.tableHeadingHeight,
                dataRowMinHeight: density.tableRowHeight,
                dataRowMaxHeight: density.tableRowHeight + 8,
                columnSpacing: density.byDensity(20.0, 14.0, 10.0),
                horizontalMargin: density.byDensity(20.0, 14.0, 10.0),
                columns: [
                  DataColumn(label: Text(l10n.customsRegimesColCode, style: headerStyle)),
                  DataColumn(label: Text(l10n.customsRegimesColRegime, style: headerStyle)),
                  DataColumn(label: Text(l10n.customsRegimesColGuaranteeType, style: headerStyle)),
                  DataColumn(label: Text(l10n.customsRegimesColBankRef, style: headerStyle)),
                  DataColumn(label: Text(l10n.customsRegimesColAmount, style: headerStyle)),
                  DataColumn(label: Text(l10n.customsRegimesColExpiry, style: headerStyle)),
                  DataColumn(label: Text(l10n.customsRegimesColStatus, style: headerStyle)),
                  DataColumn(label: Text(l10n.customsRegimesColActions, style: headerStyle)),
                ],
                rows: items.map((item) {
                  return DataRow(
                    cells: [
                      DataCell(
                        InkWell(
                          onTap: () => CopyHelper.copy(context, item.regimeCode),
                          child: Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Text(
                                item.regimeCode,
                                style: TextStyle(fontWeight: FontWeight.bold, color: AppTheme.cobalt, fontSize: cellFontSize),
                              ),
                              const SizedBox(width: 4),
                              const Icon(Icons.copy, size: 14, color: AppTheme.textMuted),
                            ],
                          ),
                        ),
                      ),
                      DataCell(Text(_formatRegimeType(l10n, item.regimeType), style: TextStyle(fontSize: cellFontSize))),
                      DataCell(Text(_formatGuaranteeType(l10n, item.guaranteeType), style: TextStyle(fontSize: cellFontSize))),
                      DataCell(
                        Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          mainAxisAlignment: MainAxisAlignment.center,
                          children: [
                            Text(
                              item.guaranteeBank ?? l10n.customsRegimesNoBank,
                              style: TextStyle(fontWeight: FontWeight.w600, fontSize: cellFontSize),
                            ),
                            if (item.guaranteeReference != null)
                              Text(
                                item.guaranteeReference!,
                                style: TextStyle(fontSize: secondaryFontSize, color: AppTheme.textMuted),
                              ),
                          ],
                        ),
                      ),
                      DataCell(
                        Text(
                          '${item.guaranteeAmount.toStringAsFixed(2)} ${item.guaranteeCurrency}',
                          style: TextStyle(fontWeight: FontWeight.bold, fontSize: cellFontSize),
                        ),
                      ),
                      DataCell(
                        Text(
                          item.guaranteeExpiryDate != null
                              ? item.guaranteeExpiryDate!.toIso8601String().substring(0, 10)
                              : l10n.customsRegimesUnspecified,
                          style: TextStyle(
                            color: item.guaranteeActive ? AppTheme.emerald : AppTheme.crimson,
                            fontWeight: FontWeight.bold,
                            fontSize: cellFontSize,
                          ),
                        ),
                      ),
                      DataCell(
                        AppStatusBadge.fromStatus(
                          status: item.status,
                          label: item.status == 'SETTLED'
                              ? l10n.customsRegimesStatusSettled
                              : item.status == 'ACTIVE'
                                  ? l10n.customsRegimesStatusActive
                                  : l10n.customsRegimesStatusClosed,
                        ),
                      ),
                      DataCell(
                        Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            IconButton(
                              icon: const Icon(Icons.visibility_outlined, size: 18, color: AppTheme.cobalt),
                              tooltip: l10n.customsRegimesActionViewDetails,
                              onPressed: () => onSelect(item),
                            ),
                            if (item.status == 'ACTIVE')
                              IconButton(
                                icon: const Icon(Icons.check_circle_outline, size: 18, color: AppTheme.emerald),
                                tooltip: l10n.customsRegimesActionSettle,
                                onPressed: () => onSettle(item),
                              ),
                          ],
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
  }
}
