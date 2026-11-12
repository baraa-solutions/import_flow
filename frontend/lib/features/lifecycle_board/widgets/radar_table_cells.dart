import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/services/display_name_resolver.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../../import_files/models/import_file_model.dart';
import '../models/lifecycle_board_model.dart';

/// Reusable modular cell widgets for [RadarDataTable].
class RadarShipmentNameCell extends StatelessWidget {
  final LiveLogisticsTrackingItemModel item;
  final List<ImportFileModel> allImportFiles;
  final bool isDark;
  final bool isAr;

  const RadarShipmentNameCell({
    super.key,
    required this.item,
    required this.allImportFiles,
    required this.isDark,
    required this.isAr,
  });

  @override
  Widget build(BuildContext context) {
    final shipmentName = DisplayNameResolver.resolveShipmentNameByCode(
      item.importFileCode,
      shipments: allImportFiles,
      isArabic: isAr,
    );

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        Text(
          shipmentName,
          style: TextStyle(
            fontWeight: FontWeight.bold,
            fontSize: 11,
            color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
          ),
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
        ),
        const SizedBox(height: 2),
        Row(
          children: [
            InkWell(
              onTap: () => CopyHelper.copy(context, item.importFileCode),
              borderRadius: BorderRadius.circular(4),
              child: Container(
                padding: const EdgeInsetsDirectional.symmetric(horizontal: 5, vertical: 1),
                decoration: BoxDecoration(
                  color: isDark ? AppTheme.darkBorder : AppTheme.charcoal,
                  borderRadius: BorderRadius.circular(4),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    LtrText(
                      item.importFileCode,
                      style: const TextStyle(
                        color: AppTheme.white,
                        fontWeight: FontWeight.bold,
                        fontSize: 11.0,
                      ),
                    ),
                    const SizedBox(width: 3),
                    Icon(Icons.copy_rounded, size: 9, color: AppTheme.white.withValues(alpha: 0.7)),
                  ],
                ),
              ),
            ),
            const SizedBox(width: 4),
            const Icon(Icons.open_in_new, size: 11, color: AppTheme.cobalt),
            const SizedBox(width: 4),
            Flexible(
              child: Text(
                '${item.shipmentMode} | ${item.incotermCode}',
                style: TextStyle(
                  fontSize: 11.0,
                  color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary,
                ),
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
            ),
          ],
        ),
        const SizedBox(height: 2),
        Text(
          '${item.companyName} → ${item.supplierName}',
          style: TextStyle(
            fontSize: 11.0,
            color: isDark ? AppTheme.darkTextSecondary : AppTheme.charcoal,
            fontWeight: FontWeight.w500,
          ),
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
        ),
      ],
    );
  }
}

class RadarVesselBlCell extends StatelessWidget {
  final LiveLogisticsTrackingItemModel item;
  final bool isDark;
  final AppLocalizations l10n;

  const RadarVesselBlCell({
    super.key,
    required this.item,
    required this.isDark,
    required this.l10n,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        Row(
          children: [
            const Icon(Icons.directions_boat_outlined, size: 12, color: AppTheme.cobalt),
            const SizedBox(width: 4),
            Flexible(
              child: Text(
                '${item.carrierName ?? l10n.colCarrierUnderPrep} (${item.vesselName ?? "-"})',
                style: TextStyle(
                  fontSize: 11.0,
                  fontWeight: FontWeight.bold,
                  color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                ),
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
            ),
          ],
        ),
        const SizedBox(height: 2),
        Text(
          '${l10n.colBillOfLadingPrefix}: ${item.blNumber ?? l10n.colCarrierUnderPrep} | ${item.polName ?? "-"} → ${item.podName ?? "-"}',
          style: TextStyle(
            fontSize: 11.0,
            color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary,
          ),
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
        ),
      ],
    );
  }
}

class RadarEtaCountdownCell extends StatelessWidget {
  final LiveLogisticsTrackingItemModel item;
  final bool isDark;
  final AppLocalizations l10n;

  const RadarEtaCountdownCell({
    super.key,
    required this.item,
    required this.isDark,
    required this.l10n,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        if (item.etaCountdownDays != null && item.etaCountdownDays! > 0)
          Container(
            padding: const EdgeInsetsDirectional.symmetric(horizontal: 6, vertical: 2),
            decoration: BoxDecoration(
              color: AppTheme.cobalt.withValues(alpha: 0.12),
              borderRadius: BorderRadius.circular(4),
              border: Border.all(color: AppTheme.cobalt.withValues(alpha: 0.3)),
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(Icons.sailing, size: 11, color: AppTheme.cobalt),
                const SizedBox(width: 4),
                Flexible(
                  child: Text(
                    l10n.daysRemainingToEta(item.etaCountdownDays),
                    style: const TextStyle(
                      fontSize: 11.0,
                      fontWeight: FontWeight.bold,
                      color: AppTheme.cobalt,
                    ),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
              ],
            ),
          )
        else if (item.etaCountdownDays != null && item.etaCountdownDays! <= 0)
          Container(
            padding: const EdgeInsetsDirectional.symmetric(horizontal: 6, vertical: 2),
            decoration: BoxDecoration(
              color: AppTheme.cobalt.withValues(alpha: 0.12),
              borderRadius: BorderRadius.circular(4),
              border: Border.all(color: AppTheme.cobalt.withValues(alpha: 0.3)),
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(Icons.anchor, size: 11, color: AppTheme.cobalt),
                const SizedBox(width: 4),
                Flexible(
                  child: Text(
                    l10n.daysInPort(item.etaCountdownDays!.abs()),
                    style: const TextStyle(
                      fontSize: 11.0,
                      fontWeight: FontWeight.bold,
                      color: AppTheme.cobalt,
                    ),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
              ],
            ),
          )
        else
          Text(
            item.arrivalStatus,
            style: TextStyle(
              fontSize: 11.0,
              color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary,
            ),
          ),
        const SizedBox(height: 2),
        Text(
          '${l10n.colEtaPrefix}: ${item.eta ?? "-"}',
          style: TextStyle(
            fontSize: 11.0,
            color: isDark ? AppTheme.darkTextMuted : AppTheme.textMuted,
          ),
        ),
      ],
    );
  }
}

class RadarDemurrageCell extends StatelessWidget {
  final LiveLogisticsTrackingItemModel item;
  final bool isDark;
  final AppLocalizations l10n;

  const RadarDemurrageCell({
    super.key,
    required this.item,
    required this.isDark,
    required this.l10n,
  });

  @override
  Widget build(BuildContext context) {
    Color riskColor = AppTheme.emerald;
    if (item.demurrageRiskLevel == 'Critical') {
      riskColor = AppTheme.crimson;
    } else if (item.demurrageRiskLevel == 'High' || item.demurrageRiskLevel == 'Medium') {
      riskColor = AppTheme.orange;
    } else if (item.demurrageRiskLevel == 'Unknown') {
      riskColor = isDark ? AppTheme.darkTextSecondary : AppTheme.textCaption;
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        Row(
          children: [
            Flexible(
              child: Container(
                padding: const EdgeInsetsDirectional.symmetric(horizontal: 6, vertical: 2),
                decoration: BoxDecoration(
                  color: riskColor.withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(4),
                  border: Border.all(color: riskColor.withValues(alpha: 0.4)),
                ),
                child: Text(
                  item.accumulatedDemurrageFx > 0
                      ? l10n.demurrageIncurredBadge
                      : (item.freeDaysRemaining != null
                          ? l10n.freeDaysRemainingBadge(item.freeDaysRemaining)
                          : '-'),
                  style: TextStyle(
                    fontSize: 11.0,
                    fontWeight: FontWeight.bold,
                    color: riskColor,
                  ),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
            ),
            const SizedBox(width: 4),
            Icon(
              item.demurrageRiskLevel == 'Critical'
                  ? Icons.error
                  : (item.demurrageRiskLevel == 'Low'
                      ? Icons.check_circle
                      : (item.demurrageRiskLevel == 'Unknown' ? Icons.help_outline : Icons.warning_amber)),
              size: 13,
              color: riskColor,
            ),
          ],
        ),
        const SizedBox(height: 2),
        Text(
          item.accumulatedDemurrageFx > 0
              ? l10n.demurrageFeesFormatted(
                  item.accumulatedDemurrageFx.toStringAsFixed(0),
                  item.accumulatedDemurrageEgp.toStringAsFixed(0),
                )
              : (item.freeDaysTotal != null
                  ? l10n.freeDaysConsumed(item.usedFreeDays, item.freeDaysTotal)
                  : '-'),
          style: TextStyle(
            fontSize: 11.0,
            fontWeight: item.accumulatedDemurrageFx > 0 ? FontWeight.bold : FontWeight.normal,
            color: item.accumulatedDemurrageFx > 0
                ? AppTheme.crimson
                : (isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary),
          ),
        ),
      ],
    );
  }
}
