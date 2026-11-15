import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/providers/navigation_provider.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/buttons/app_button.dart';
import '../../../import_files/models/import_file_model.dart';
import '../operational_format_helper.dart';

/// ⚡ Pillar 4: "كيف يتحرك؟" (Action Cockpit & Execution)
///
/// Contains primary golden action, dossier comprehensive report opener,
/// and emergency actions (skip step, stop/pause shipment).
class CockpitActionPillar extends ConsumerWidget {
  final ImportFileModel shipment;
  final bool isArabic;
  final VoidCallback? onPrimaryAction;
  final VoidCallback? onSkipStep;
  final VoidCallback? onStopShipment;

  const CockpitActionPillar({
    super.key,
    required this.shipment,
    this.isArabic = true,
    this.onPrimaryAction,
    this.onSkipStep,
    this.onStopShipment,
  });

  String _resolvePrimaryActionLabel() {
    if (shipment.nextAction.trim().isNotEmpty) {
      return OperationalFormatHelper.formatActionName(
        shipment.nextAction,
        shipment.currentModule,
        isArabic: isArabic,
      );
    }
    final stage = shipment.currentStage.toLowerCase();
    if (stage.contains('clearance') || stage.contains('تخليص')) {
      return isArabic ? 'سداد الرسوم والضرائب الجمركية' : 'Pay Customs Duties';
    } else if (stage.contains('draft') || stage.contains('مسودات')) {
      return isArabic ? 'مراجعة واعتماد مسودات الشحن' : 'Review Drafts';
    } else if (stage.contains('grn') || stage.contains('مخزن')) {
      return isArabic ? 'تأكيد فحص واستلام المخازن' : 'Confirm Warehouse GRN';
    }
    return isArabic ? 'تنفيذ الإجراء التشغيلي التالي' : 'Execute Next Action';
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final primaryActionLabel = _resolvePrimaryActionLabel();

    return Container(
      padding: const EdgeInsetsDirectional.all(12),
      decoration: BoxDecoration(
        color: AppTheme.surfaceAltOf(context),
        borderRadius: BorderRadius.circular(AppTheme.radiusMd),
        border: Border.all(color: AppTheme.borderOf(context)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          // ── Header: Pillar Title ───────────────────────────────────────────
          Row(
            children: [
              Container(
                padding: const EdgeInsetsDirectional.all(6),
                decoration: BoxDecoration(
                  color: AppTheme.cobaltLight,
                  borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                ),
                child: const Icon(
                  Icons.bolt_outlined,
                  size: 16,
                  color: AppTheme.cobalt,
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      isArabic ? 'كيف يتحرك؟' : 'How does it move?',
                      style: const TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.bold,
                        color: AppTheme.cobalt,
                      ),
                    ),
                    Text(
                      isArabic ? 'مركز الإجراءات والتنفيذ' : 'Action Cockpit',
                      style: TextStyle(
                        fontSize: 11,
                        color: AppTheme.textSecondaryOf(context),
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),

          // ── 1. Primary Golden Action Button ────────────────────────────────
          SizedBox(
            width: double.infinity,
            child: AppButton(
              label: primaryActionLabel,
              variant: AppButtonVariant.primary,
              size: AppButtonSize.small,
              icon: Icons.play_arrow_rounded,
              fit: true,
              onPressed: onPrimaryAction ??
                  () {
                    openOperationalDetailsForFile(
                      ref,
                      shipment.importFileId,
                      tabTitle: primaryActionLabel,
                    );
                  },
            ),
          ),
          const SizedBox(height: 8),

          // ── 2. CRITICAL REQUIREMENT: Comprehensive Dossier Report Button ───
          SizedBox(
            width: double.infinity,
            child: AppButton(
              label: isArabic
                  ? 'تقرير ملف الشحنة الشامل'
                  : 'Comprehensive Dossier Report',
              variant: AppButtonVariant.outline,
              size: AppButtonSize.small,
              icon: Icons.description_outlined,
              fit: true,
              onPressed: () => openComprehensiveReportForFile(
                ref,
                shipment.importFileId,
              ),
            ),
          ),
          const SizedBox(height: 8),

          // ── 3. Secondary Emergency Action Buttons ──────────────────────────
          Row(
            children: [
              // Skip Step Button
              Expanded(
                child: AppButton(
                  label: isArabic ? 'تخطي الخطوة' : 'Skip Step',
                  variant: AppButtonVariant.warning,
                  size: AppButtonSize.small,
                  icon: Icons.fast_forward_rounded,
                  fit: true,
                  onPressed: onSkipStep,
                ),
              ),
              const SizedBox(width: 8),
              // Stop Shipment Button
              Expanded(
                child: AppButton(
                  label: isArabic ? 'إيقاف مؤقت' : 'Stop Shipment',
                  variant: AppButtonVariant.danger,
                  size: AppButtonSize.small,
                  icon: Icons.pause_circle_outline,
                  fit: true,
                  onPressed: onStopShipment,
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
