import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/services/display_name_resolver.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/widgets.dart';
import '../../import_files/models/import_file_model.dart';
import '../models/lifecycle_board_model.dart';
import 'kanban_shipment_kpi_pills.dart';
import 'shipment_timeline_dossier_dialog.dart';
import 'step_action_dialog.dart';

/// Shipments data table component within the Kanban view.
class KanbanShipmentsTable extends ConsumerWidget {
  final List<ShipmentStageCardModel> shipments;
  final List<PhaseSummaryModel> phases;
  final List<ImportFileModel> allImportFiles;
  final Map<String, LiveLogisticsTrackingItemModel> trackingMap;

  const KanbanShipmentsTable({
    super.key,
    required this.shipments,
    required this.phases,
    required this.allImportFiles,
    required this.trackingMap,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = context.l10n;
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final isAr = Directionality.of(context) == TextDirection.rtl;
    final density = ref.watch(displayDensityProvider);

    return SelectionArea(
      child: LayoutBuilder(
        builder: (context, constraints) {
          final double effectiveHeight =
              constraints.maxHeight.isFinite ? constraints.maxHeight : 380.0;

          return SizedBox(
            height: effectiveHeight,
            child: EnterpriseDataTable<ShipmentStageCardModel>(
              storageKey: 'lifecycle_board_shipments_table',
              data: shipments,
              isScrollable: true,
              headerHeight: density.headerHeight,
              rowHeight: density.byDensity(64.0, 56.0, 48.0),
              columns: _buildColumns(context, l10n, isDark, isAr),
            ),
          );
        },
      ),
    );
  }

  List<EnterpriseColumn<ShipmentStageCardModel>> _buildColumns(
    BuildContext context,
    AppLocalizations l10n,
    bool isDark,
    bool isAr,
  ) {
    return [
      EnterpriseColumn<ShipmentStageCardModel>(
        id: 'shipmentName',
        title: l10n.operationalTsvHeaderShipmentName,
        width: 300,
        exportValue: (s) => DisplayNameResolver.resolveShipmentTitleByCode(
          s.importFileCode, shipments: allImportFiles, isArabic: isAr, includeCodeSecondary: true),
        searchValue: (s) => '${s.importFileCode} ${s.companyName} ${s.supplierName}',
        cellBuilder: (context, s, index) {
          final shipmentName = DisplayNameResolver.resolveShipmentNameByCode(
            s.importFileCode, shipments: allImportFiles, isArabic: isAr);
          final isOnHold = s.status == 'On-Hold';
          final tracking = trackingMap[s.importFileCode];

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
              const SizedBox(height: 3),
              Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  InkWell(
                    onTap: () => CopyHelper.copy(context, s.importFileCode),
                    borderRadius: BorderRadius.circular(4),
                    child: Container(
                      padding: const EdgeInsetsDirectional.symmetric(horizontal: 5, vertical: 1.5),
                      decoration: BoxDecoration(
                        color: isDark ? AppTheme.darkBorder : AppTheme.charcoal,
                        borderRadius: BorderRadius.circular(4),
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          LtrText(
                            s.importFileCode,
                            style: const TextStyle(
                              color: AppTheme.white,
                              fontWeight: FontWeight.bold,
                              fontSize: 11.0,
                            ),
                          ),
                          const SizedBox(width: 3),
                          Icon(
                            Icons.copy_rounded,
                            size: 9,
                            color: AppTheme.white.withValues(alpha: 0.7),
                          ),
                        ],
                      ),
                    ),
                  ),
                  const SizedBox(width: 5),
                  KanbanShipmentRowKpiPills(
                    healthPercent: tracking?.docReadinessPercent,
                    freeDaysRemaining: tracking?.freeDaysRemaining,
                    accumulatedOverdue: tracking?.accumulatedDemurrageFx ?? 0.0,
                    isOnHold: isOnHold,
                  ),
                ],
              ),
            ],
          );
        },
      ),
      EnterpriseColumn<ShipmentStageCardModel>(
        id: 'previousStep',
        title: l10n.colPreviousStep,
        width: 140,
        exportValue: (s) => s.previousStepCode != null
            ? DisplayNameResolver.resolveStepName(s.previousStepCode!, isArabic: isAr)
            : '-',
        cellBuilder: (context, s, index) => Text(
          s.previousStepCode != null
              ? DisplayNameResolver.resolveStepName(s.previousStepCode!, isArabic: isAr)
              : '-',
          style: TextStyle(
            fontSize: 11.0,
            color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary,
          ),
          maxLines: 2,
          overflow: TextOverflow.ellipsis,
        ),
      ),
      EnterpriseColumn<ShipmentStageCardModel>(
        id: 'currentStep',
        title: l10n.colCurrentStep,
        width: 180,
        exportValue: (s) => DisplayNameResolver.resolveStepName(s.stepCode, isArabic: isAr),
        cellBuilder: (context, s, index) {
          final isOnHold = s.status == 'On-Hold';
          final pendingSteps = shipments
              .where((item) => item.importFileCode == s.importFileCode)
              .map((item) => item.stepCode)
              .toSet()
              .toList();
          if (!pendingSteps.contains(s.stepCode)) {
            pendingSteps.insert(0, s.stepCode);
          }

          return Wrap(
            spacing: 4,
            runSpacing: 2,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: pendingSteps.map((stepCode) {
              final cleanStepName = DisplayNameResolver.resolveStepName(stepCode, isArabic: isAr);
              final isCurrent = stepCode == s.stepCode;
              final severity = isOnHold
                  ? AppSeverity.danger
                  : (isCurrent ? AppSeverity.warning : AppSeverity.info);

              return AppStatusBadge(
                label: cleanStepName,
                severity: severity,
                size: AppStatusBadgeSize.small,
                icon: isOnHold
                    ? Icons.pause_circle_outline
                    : (isCurrent ? Icons.pending_actions_rounded : Icons.radio_button_checked),
              );
            }).toList(),
          );
        },
      ),
      EnterpriseColumn<ShipmentStageCardModel>(
        id: 'nextStep',
        title: l10n.colNextStep,
        width: 140,
        exportValue: (s) => s.nextStepCode != null
            ? DisplayNameResolver.resolveStepName(s.nextStepCode!, isArabic: isAr)
            : '-',
        cellBuilder: (context, s, index) => Text(
          s.nextStepCode != null
              ? DisplayNameResolver.resolveStepName(s.nextStepCode!, isArabic: isAr)
              : '-',
          style: const TextStyle(fontSize: 11.0, color: AppTheme.cobalt, fontWeight: FontWeight.w500),
          maxLines: 2,
          overflow: TextOverflow.ellipsis,
        ),
      ),
      EnterpriseColumn<ShipmentStageCardModel>(
        id: 'importCompany',
        title: l10n.colImportCompany,
        width: 150,
        exportValue: (s) => s.companyName,
        cellBuilder: (context, s, index) => Text(
          s.companyName,
          style: TextStyle(
            fontWeight: FontWeight.bold,
            fontSize: 11.0,
            color: isDark ? AppTheme.darkTextPrimary : AppTheme.textPrimary,
          ),
          maxLines: 2,
          overflow: TextOverflow.ellipsis,
        ),
      ),
      EnterpriseColumn<ShipmentStageCardModel>(
        id: 'foreignSupplier',
        title: l10n.colForeignSupplier,
        width: 150,
        exportValue: (s) => s.supplierName,
        cellBuilder: (context, s, index) => Text(
          s.supplierName,
          style: TextStyle(fontSize: 11.0, color: isDark ? AppTheme.darkTextSecondary : AppTheme.textPrimary),
          maxLines: 2,
          overflow: TextOverflow.ellipsis,
        ),
      ),
      EnterpriseColumn<ShipmentStageCardModel>(
        id: 'purchaseOrder',
        title: l10n.colPurchaseOrder,
        width: 130,
        exportValue: (s) => s.poNumber != null ? '\u200E${s.poNumber!}\u200E' : l10n.notSpecifiedOption,
        cellBuilder: (context, s, index) => Text(
          s.poNumber != null ? '\u200E${s.poNumber!}\u200E' : l10n.notSpecifiedOption,
          style: TextStyle(fontSize: 11.0, color: isDark ? AppTheme.darkTextPrimary : AppTheme.textPrimary),
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
        ),
      ),
      EnterpriseColumn<ShipmentStageCardModel>(
        id: 'modeAndIncoterm',
        title: l10n.colModeAndIncoterm,
        width: 130,
        exportValue: (s) => '\u200E${s.shipmentMode ?? "-"}\u200E | \u200E${s.incotermCode ?? "-"}\u200E',
        cellBuilder: (context, s, index) => Container(
          padding: const EdgeInsetsDirectional.symmetric(horizontal: 5, vertical: 2),
          decoration: BoxDecoration(
            color: isDark ? AppTheme.darkSurface : AppTheme.surfaceAlt,
            borderRadius: BorderRadius.circular(4),
          ),
          child: Text(
            '\u200E${s.shipmentMode ?? "-"}\u200E | \u200E${s.incotermCode ?? "-"}\u200E',
            style: TextStyle(fontSize: 11.0, fontWeight: FontWeight.w600, color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary),
          ),
        ),
      ),
      EnterpriseColumn<ShipmentStageCardModel>(
        id: 'estimatedValue',
        title: l10n.colEstimatedValue,
        width: 130,
        isNumeric: true,
        exportValue: (s) => s.estimatedCost != null
            ? '\u200E${s.estimatedCost!.toStringAsFixed(0)} ${s.estimatedCostCurrency ?? ""}\u200E'.trim()
            : '—',
        cellBuilder: (context, s, index) => Text(
          s.estimatedCost != null
              ? '\u200E${s.estimatedCost!.toStringAsFixed(0)} ${s.estimatedCostCurrency ?? ""}\u200E'.trim()
              : '—',
          style: TextStyle(
            fontWeight: FontWeight.bold,
            color: s.estimatedCost != null ? AppTheme.emerald : (isDark ? AppTheme.darkTextSecondary : AppTheme.textCaption),
            fontSize: 11,
          ),
        ),
      ),
      EnterpriseColumn<ShipmentStageCardModel>(
        id: 'notesAndActivities',
        title: l10n.colNotesAndActivities,
        width: 180,
        exportValue: (s) => s.localizedNotes(l10n) ?? l10n.notesUnderFollowupFallback,
        cellBuilder: (context, s, index) => Text(
          s.localizedNotes(l10n) ?? l10n.notesUnderFollowupFallback,
          style: TextStyle(fontSize: 11.0, color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary),
          maxLines: 2,
          overflow: TextOverflow.ellipsis,
        ),
      ),
      EnterpriseColumn<ShipmentStageCardModel>(
        id: 'actionsAndAdvance',
        title: l10n.colActionsAndAdvance,
        width: 300,
        isSortable: false,
        isSearchable: false,
        cellBuilder: (context, s, index) {
          return FittedBox(
            fit: BoxFit.scaleDown,
            alignment: AlignmentDirectional.centerStart,
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
              IconButton(
                icon: const Icon(Icons.timeline_rounded, size: 16, color: AppTheme.cobalt),
                tooltip: isAr ? 'سجل المسار الزمني الشامل' : 'Master Timeline Dossier',
                onPressed: () {
                  final matchedFile = allImportFiles
                      .where((f) => f.importFileCode == s.importFileCode)
                      .firstOrNull;
                  if (matchedFile != null) {
                    ShipmentTimelineDossierDialog.show(
                      context,
                      importFileId: matchedFile.importFileId,
                      importFileCode: s.importFileCode,
                    );
                  }
                },
              ),
              const SizedBox(width: 4),
              AppButton(
                label: l10n.executeAndAdvanceStepBtn,
                variant: AppButtonVariant.primary,
                size: AppButtonSize.small,
                icon: Icons.play_circle_outline,
                onPressed: () {
                  showDialog(
                    context: context,
                    builder: (_) => StepActionDialog(
                      shipment: s,
                      allPhases: phases,
                    ),
                  );
                },
              ),
            ],
          ),
          );
        },
      ),
    ];
  }
}
