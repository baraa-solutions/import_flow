import 'package:flutter/material.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/app_status_badge.dart';
import '../../../../core/widgets/copyable_data_helper.dart';
import '../customs_regimes_provider.dart';

class GuaranteeBondTrackingTable extends StatelessWidget {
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
  Widget build(BuildContext context) {
    final l10n = context.l10n;

    if (items.isEmpty) {
      return Card(
        elevation: 0,
        margin: const EdgeInsets.symmetric(horizontal: 12),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(10),
          side: const BorderSide(color: AppTheme.border),
        ),
        child: Padding(
          padding: const EdgeInsets.all(32),
          child: Center(
            child: Text(
              l10n.customsRegimesEmptyRecords,
              style: const TextStyle(color: AppTheme.textMuted, fontSize: 14),
            ),
          ),
        ),
      );
    }

    return Card(
      elevation: 0,
      margin: const EdgeInsets.symmetric(horizontal: 12),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(10),
        side: const BorderSide(color: AppTheme.border),
      ),
      child: ClipRRect(
        borderRadius: BorderRadius.circular(10),
        child: SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: DataTable(
            headingRowColor: WidgetStateProperty.all(AppTheme.sorourSurfaceTint),
            columns: [
              DataColumn(label: Text(l10n.customsRegimesColCode)),
              DataColumn(label: Text(l10n.customsRegimesColRegime)),
              DataColumn(label: Text(l10n.customsRegimesColGuaranteeType)),
              DataColumn(label: Text(l10n.customsRegimesColBankRef)),
              DataColumn(label: Text(l10n.customsRegimesColAmount)),
              DataColumn(label: Text(l10n.customsRegimesColExpiry)),
              DataColumn(label: Text(l10n.customsRegimesColStatus)),
              DataColumn(label: Text(l10n.customsRegimesColActions)),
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
                            style: const TextStyle(fontWeight: FontWeight.bold, color: AppTheme.cobalt),
                          ),
                          const SizedBox(width: 4),
                          const Icon(Icons.copy, size: 14, color: AppTheme.textMuted),
                        ],
                      ),
                    ),
                  ),
                  DataCell(Text(_formatRegimeType(l10n, item.regimeType))),
                  DataCell(Text(_formatGuaranteeType(l10n, item.guaranteeType))),
                  DataCell(
                    Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        Text(item.guaranteeBank ?? l10n.customsRegimesNoBank, style: const TextStyle(fontWeight: FontWeight.w600)),
                        if (item.guaranteeReference != null)
                          Text(item.guaranteeReference!, style: const TextStyle(fontSize: 11, color: AppTheme.textMuted)),
                      ],
                    ),
                  ),
                  DataCell(
                    Text(
                      '${item.guaranteeAmount.toStringAsFixed(2)} ${item.guaranteeCurrency}',
                      style: const TextStyle(fontWeight: FontWeight.bold),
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
    );
  }
}
