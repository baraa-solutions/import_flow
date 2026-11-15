import 'package:flutter/material.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';
import 'split_pane_models.dart';

/// 🎛️ Focused Shipment Dossier Card (Left panel in Zone 4)
///
/// Implements the detailed 4-numbered-section cockpit view for the selected shipment:
/// 1. من أين؟ (Origin, PO, ports, documentation badges)
/// 2. متى؟ (Temporal radar, demurrage progress bar, ACID & SLA timers)
/// 3. إلى أين؟ (Next milestone, gate conditions checklist, Landed Cost financial impact)
/// 4. كيف تتحرك؟ (Primary action CTA, secondary actions, and stage navigation link)
class FocusedShipmentDossierCard extends StatelessWidget {
  final FocusedShipmentDossier dossier;
  final ValueChanged<FocusedShipmentDossier>? onPrimaryAction;
  final ValueChanged<FocusedShipmentDossier>? onStopShipment;
  final ValueChanged<FocusedShipmentDossier>? onSkipWithApproval;
  final ValueChanged<FocusedShipmentDossier>? onNavigateToPhase;

  const FocusedShipmentDossierCard({
    super.key,
    required this.dossier,
    this.onPrimaryAction,
    this.onStopShipment,
    this.onSkipWithApproval,
    this.onNavigateToPhase,
  });

  @override
  Widget build(BuildContext context) {
    final isArabic = Directionality.of(context) == TextDirection.rtl ||
        Localizations.maybeLocaleOf(context)?.languageCode == 'ar';

    return SelectionArea(
      child: Container(
        decoration: AppTheme.cardDecorationOf(context),
        clipBehavior: Clip.antiAlias,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            _buildHeader(context, isArabic),
            Padding(
              padding: const EdgeInsetsDirectional.fromSTEB(16, 12, 16, 14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  _buildSection1Origin(context, isArabic),
                  const Divider(height: 18, thickness: 1),
                  _buildSection2Timing(context, isArabic),
                  const Divider(height: 18, thickness: 1),
                  _buildSection3Destination(context, isArabic),
                  const Divider(height: 18, thickness: 1),
                  _buildSection4Actions(context, isArabic),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildHeader(BuildContext context, bool isArabic) {
    return Container(
      color: AppTheme.charcoal,
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 16, vertical: 10),
      child: Row(
        children: [
          Container(
            padding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 4),
            decoration: BoxDecoration(
              color: AppTheme.cobalt,
              borderRadius: BorderRadius.circular(AppTheme.radiusSm),
            ),
            child: LtrText(
              '\u200E${dossier.fileNumber}\u200E',
              style: const TextStyle(
                color: AppTheme.white,
                fontWeight: FontWeight.bold,
                fontSize: 13.5,
              ),
            ),
          ),
          const Spacer(),
          Column(
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              Text(
                isArabic ? 'كابينة الشحنة' : 'Shipment Cockpit',
                style: TextStyle(
                  color: AppTheme.white.withValues(alpha: 0.7),
                  fontSize: 11,
                  fontWeight: FontWeight.w500,
                ),
              ),
              const SizedBox(height: 2),
              Text(
                dossier.stageLabel,
                style: const TextStyle(
                  color: AppTheme.white,
                  fontWeight: FontWeight.bold,
                  fontSize: 13,
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildSection1Origin(BuildContext context, bool isArabic) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          isArabic ? '1 • من أين؟' : '1 • Origin & Order',
          style: const TextStyle(fontSize: 13, fontWeight: FontWeight.bold, color: AppTheme.cobalt),
        ),
        const SizedBox(height: 5),
        Text(
          isArabic
              ? 'المورد: ${dossier.vendor} • أمر الشراء: \u200E${dossier.poNumber}\u200E'
              : 'Vendor: ${dossier.vendor} • PO: \u200E${dossier.poNumber}\u200E',
          style: TextStyle(fontSize: 12.5, color: AppTheme.textPrimaryOf(context)),
        ),
        const SizedBox(height: 3),
        Text(
          isArabic
              ? 'ميناء الشحن: ${dossier.portOfLoading} • الوصول: ${dossier.portOfDischarge}'
              : 'POL: ${dossier.portOfLoading} • POD: ${dossier.portOfDischarge}',
          style: TextStyle(fontSize: 12.5, color: AppTheme.textPrimaryOf(context)),
        ),
        const SizedBox(height: 6),
        Wrap(
          spacing: 6,
          runSpacing: 4,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            Container(
              padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 3),
              decoration: BoxDecoration(
                color: AppTheme.cobaltLight,
                border: Border.all(color: AppTheme.cobaltBorder),
                borderRadius: BorderRadius.circular(AppTheme.radiusSm),
              ),
              child: Text(dossier.partialShipmentText,
                  style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600, color: AppTheme.cobalt)),
            ),
            ...dossier.documentBadges.map((badge) => Container(
                  padding: const EdgeInsetsDirectional.symmetric(horizontal: 6, vertical: 3),
                  decoration: BoxDecoration(
                    color: AppTheme.emeraldLight,
                    border: Border.all(color: AppTheme.emeraldBorder),
                    borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Icon(Icons.check, size: 12, color: AppTheme.wcagEmerald),
                      const SizedBox(width: 3),
                      Text(badge, style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: AppTheme.wcagEmerald)),
                    ],
                  ),
                )),
          ],
        ),
      ],
    );
  }

  Widget _buildSection2Timing(BuildContext context, bool isArabic) {
    final isDemurrageRisk = dossier.freeDaysConsumed > dossier.freeDaysTotal;
    final progress = dossier.freeDaysTotal > 0
        ? (dossier.freeDaysConsumed / dossier.freeDaysTotal).clamp(0.0, 1.0)
        : 0.0;
    final remainingDays = dossier.freeDaysTotal - dossier.freeDaysConsumed;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          isArabic ? '2 • متى؟' : '2 • Demurrage & SLA',
          style: const TextStyle(fontSize: 13, fontWeight: FontWeight.bold, color: AppTheme.cobalt),
        ),
        const SizedBox(height: 5),
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text(
              isArabic ? 'الأيام الحرة المستهلكة' : 'Consumed Free Days',
              style: TextStyle(fontSize: 12, color: AppTheme.textPrimaryOf(context)),
            ),
            RichText(
              text: TextSpan(
                text: '\u200E${dossier.freeDaysConsumed}\u200E',
                style: TextStyle(
                  fontSize: 13,
                  fontWeight: FontWeight.bold,
                  color: isDemurrageRisk ? AppTheme.crimson : AppTheme.wcagOrange,
                ),
                children: [
                  TextSpan(
                    text: isArabic
                        ? ' / \u200E${dossier.freeDaysTotal}\u200E يوماً'
                        : ' / \u200E${dossier.freeDaysTotal}\u200E Days',
                    style: TextStyle(fontSize: 12, fontWeight: FontWeight.normal, color: AppTheme.textSecondaryOf(context)),
                  ),
                ],
              ),
            ),
          ],
        ),
        const SizedBox(height: 5),
        ClipRRect(
          borderRadius: BorderRadius.circular(3),
          child: LinearProgressIndicator(
            value: progress,
            minHeight: 6,
            backgroundColor: AppTheme.borderOf(context),
            valueColor: AlwaysStoppedAnimation<Color>(isDemurrageRisk ? AppTheme.crimson : AppTheme.wcagOrange),
          ),
        ),
        const SizedBox(height: 4),
        Text(
          remainingDays > 0
              ? (isArabic
                  ? 'باقي \u200E$remainingDays\u200E يوماً قبل بدء الغرامة اليومية للحاوية (القيمة من عقد الخط الملاحي)'
                  : '\u200E$remainingDays\u200E days remaining before daily demurrage begins')
              : (isArabic
                  ? 'تجاوزت فترة السماح بمقدار \u200E${dossier.freeDaysConsumed - dossier.freeDaysTotal}\u200E يوماً — الغرامات سارية'
                  : 'Exceeded free time by \u200E${dossier.freeDaysConsumed - dossier.freeDaysTotal}\u200E days — Penalties active'),
          style: TextStyle(fontSize: 11, color: AppTheme.textSecondaryOf(context)),
        ),
        const SizedBox(height: 6),
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text(
              isArabic ? 'صلاحية \u200EACID\u200E' : 'ACID Validity',
              style: TextStyle(fontSize: 12, color: AppTheme.textPrimaryOf(context)),
            ),
            Text(
              '\u200E${dossier.acidValidity}\u200E',
              style: TextStyle(
                fontSize: 12.5,
                fontWeight: FontWeight.bold,
                color: dossier.acidValidity.contains('ينتهي') ? AppTheme.crimson : AppTheme.wcagEmerald,
              ),
            ),
          ],
        ),
        const SizedBox(height: 3),
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text(
              isArabic ? '\u200ESLA\u200E مسودة بيان 46 ك.م' : 'Form 46 KM Draft SLA',
              style: TextStyle(fontSize: 12, color: AppTheme.textPrimaryOf(context)),
            ),
            Text(
              '\u200E${dossier.sla46Text}\u200E',
              style: TextStyle(
                fontSize: 12.5,
                fontWeight: FontWeight.bold,
                color: dossier.sla46Text.contains('متجاوز') ? AppTheme.crimson : AppTheme.wcagOrange,
              ),
            ),
          ],
        ),
      ],
    );
  }

  Widget _buildSection3Destination(BuildContext context, bool isArabic) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          isArabic ? '3 • إلى أين؟' : '3 • Next Milestone & Gates',
          style: const TextStyle(fontSize: 13, fontWeight: FontWeight.bold, color: AppTheme.cobalt),
        ),
        const SizedBox(height: 5),
        Text(
          isArabic ? 'المحطة التالية: ${dossier.nextPhase}' : 'Next Milestone: ${dossier.nextPhase}',
          style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: AppTheme.textPrimaryOf(context)),
        ),
        const SizedBox(height: 4),
        Text(
          isArabic ? 'شروط فتح البوابة:' : 'Gate Prerequisites:',
          style: TextStyle(fontSize: 11.5, color: AppTheme.textSecondaryOf(context)),
        ),
        const SizedBox(height: 3),
        ...dossier.gateConditions.map((condition) {
          final isChecked = condition['checked'] == true;
          return Padding(
            padding: const EdgeInsetsDirectional.only(bottom: 2),
            child: Row(
              children: [
                Icon(
                  isChecked ? Icons.check_box_rounded : Icons.check_box_outline_blank_rounded,
                  size: 14,
                  color: isChecked ? AppTheme.wcagEmerald : AppTheme.textMutedOf(context),
                ),
                const SizedBox(width: 5),
                Expanded(
                  child: Text(condition['label'] as String? ?? '',
                      style: TextStyle(fontSize: 12, color: AppTheme.textPrimaryOf(context))),
                ),
              ],
            ),
          );
        }),
        const SizedBox(height: 5),
        Container(
          padding: const EdgeInsetsDirectional.all(7),
          decoration: BoxDecoration(
            color: AppTheme.surfaceAltOf(context),
            border: Border.all(color: AppTheme.borderOf(context)),
            borderRadius: BorderRadius.circular(AppTheme.radiusSm),
          ),
          child: Text(
            dossier.financialImpactNote,
            style: TextStyle(fontSize: 11.5, color: AppTheme.textSecondaryOf(context), height: 1.3),
          ),
        ),
      ],
    );
  }

  Widget _buildSection4Actions(BuildContext context, bool isArabic) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          isArabic ? '4 • كيف تتحرك؟' : '4 • Actions',
          style: const TextStyle(fontSize: 13, fontWeight: FontWeight.bold, color: AppTheme.cobalt),
        ),
        const SizedBox(height: 7),
        AppButton(
          label: dossier.primaryActionLabel,
          variant: AppButtonVariant.primary,
          size: AppButtonSize.medium,
          fit: false,
          onPressed: () => onPrimaryAction?.call(dossier),
        ),
        const SizedBox(height: 7),
        Row(
          children: [
            Expanded(
              child: AppButton(
                label: isArabic ? 'إيقاف الشحنة' : 'Stop Shipment',
                variant: AppButtonVariant.danger,
                size: AppButtonSize.small,
                fit: true,
                onPressed: () => onStopShipment?.call(dossier),
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: AppButton(
                label: isArabic ? 'تخطي بموافقة مدير' : 'Skip with Approval',
                variant: AppButtonVariant.outline,
                size: AppButtonSize.small,
                fit: true,
                onPressed: () => onSkipWithApproval?.call(dossier),
              ),
            ),
          ],
        ),
        const SizedBox(height: 8),
        InkWell(
          onTap: () => onNavigateToPhase?.call(dossier),
          borderRadius: BorderRadius.circular(AppTheme.radiusSm),
          child: Padding(
            padding: const EdgeInsetsDirectional.symmetric(vertical: 4),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Text(
                  dossier.phaseNavigationLabel,
                  style: const TextStyle(color: AppTheme.cobalt, fontSize: 12.5, fontWeight: FontWeight.bold),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }
}
