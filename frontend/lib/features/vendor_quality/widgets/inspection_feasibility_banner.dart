import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../models/inspection_gate_model.dart';
import '../vendor_quality_provider.dart';

/// Smart Inspection Feasibility Banner (بوابة القرار الذكية لإلزامية التفتيش)
/// Evaluates Decree 43, White List, ISO, GOEIC regulation, and precedents.
/// Strict < 250 lines, Canonical AppTheme tokens, SelectionArea.
class InspectionFeasibilityBanner extends ConsumerStatefulWidget {
  final VoidCallback? onViewPrecedents;

  const InspectionFeasibilityBanner({
    super.key,
    this.onViewPrecedents,
  });

  @override
  ConsumerState<InspectionFeasibilityBanner> createState() =>
      _InspectionFeasibilityBannerState();
}

class _InspectionFeasibilityBannerState
    extends ConsumerState<InspectionFeasibilityBanner> {
  bool _isApplying = false;

  @override
  Widget build(BuildContext context) {
    final density = ref.watch(displayDensityProvider);
    final gateAsync = ref.watch(activeInspectionGateProvider);
    final l10n = context.l10n;

    return gateAsync.when(
      loading: () => Container(
        padding: density.cardPadding,
        decoration: BoxDecoration(
          color: AppTheme.surface,
          borderRadius: BorderRadius.circular(8),
          border: Border.all(color: AppTheme.border),
        ),
        child: Row(
          children: [
            const SizedBox(
              width: 18,
              height: 18,
              child: CircularProgressIndicator(strokeWidth: 2),
            ),
            const SizedBox(width: 12),
            Text(
              l10n.vendorQualityGateEvaluating,
              style: TextStyle(
                fontSize: DisplayDensityMode.clampFontSize(13),
                color: AppTheme.textSecondaryOf(context),
              ),
            ),
          ],
        ),
      ),
      error: (e, _) => const SizedBox.shrink(),
      data: (gate) {
        if (gate == null) return const SizedBox.shrink();
        return _buildBannerCard(context, gate, l10n);
      },
    );
  }

  Widget _buildBannerCard(
    BuildContext context,
    InspectionGateResultModel gate,
    AppLocalizations l10n,
  ) {
    final isArabic = l10n.isArabic;
    final reasonText = isArabic ? gate.reasonAr : gate.reasonEn;

    Color badgeColor;
    Color badgeBg;
    if (gate.decisionBadge == 'EXEMPT' || gate.decisionBadge == 'WHITE_LIST') {
      badgeColor = AppTheme.emerald;
      badgeBg = AppTheme.emeraldLight.withValues(alpha: 0.2);
    } else if (gate.decisionBadge == 'PRECEDENT') {
      badgeColor = AppTheme.cobalt;
      badgeBg = AppTheme.cobaltLight.withValues(alpha: 0.2);
    } else {
      badgeColor = AppTheme.crimson;
      badgeBg = AppTheme.crimsonLight.withValues(alpha: 0.2);
    }

    return Container(
      margin: const EdgeInsetsDirectional.only(bottom: 12.0),
      decoration: BoxDecoration(
        color: AppTheme.surface,
        borderRadius: BorderRadius.circular(8.0),
        border: Border.all(color: badgeColor.withValues(alpha: 0.4), width: 1.5),
        boxShadow: [
          BoxShadow(
            color: AppTheme.charcoal.withValues(alpha: 0.04),
            blurRadius: 6,
            offset: const Offset(0, 2),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          // Header Bar
          Container(
            padding: const EdgeInsetsDirectional.symmetric(horizontal: 16.0, vertical: 10.0),
            decoration: BoxDecoration(
              color: badgeBg,
              borderRadius: const BorderRadiusDirectional.only(
                topStart: Radius.circular(7.0),
                topEnd: Radius.circular(7.0),
              ),
            ),
            child: Row(
              children: [
                Icon(Icons.verified_outlined, color: badgeColor, size: 20),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    l10n.vendorQualityGateTitle,
                    style: TextStyle(
                      fontSize: DisplayDensityMode.clampFontSize(13),
                      fontWeight: FontWeight.bold,
                      color: AppTheme.textPrimaryOf(context),
                    ),
                  ),
                ),
                Container(
                  padding: const EdgeInsetsDirectional.symmetric(horizontal: 10.0, vertical: 4.0),
                  decoration: BoxDecoration(
                    color: badgeColor,
                    borderRadius: BorderRadius.circular(12.0),
                  ),
                  child: Text(
                    gate.decisionBadge,
                    style: TextStyle(
                      fontSize: DisplayDensityMode.clampFontSize(11),
                      fontWeight: FontWeight.bold,
                      color: AppTheme.white,
                    ),
                  ),
                ),
              ],
            ),
          ),

          // Body Content
          Padding(
            padding: const EdgeInsetsDirectional.all(16.0),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                // Info Subtitle
                Text(
                  '${gate.importFileCode ?? ""} | ${gate.supplierName ?? ""} | HS: ${gate.hsCodes.join(", ")}',
                  style: TextStyle(
                    fontSize: DisplayDensityMode.clampFontSize(12),
                    color: AppTheme.textSecondaryOf(context),
                    fontWeight: FontWeight.w600,
                  ),
                ),
                const SizedBox(height: 10),

                // Compliance Indicators
                Wrap(
                  spacing: 8,
                  runSpacing: 6,
                  children: [
                    _buildIndicatorPill(
                      context,
                      isOk: gate.isDecree43 || gate.isWhiteList,
                      text: gate.isDecree43
                          ? l10n.vendorQualityDecree43Registered
                          : (gate.isWhiteList
                              ? l10n.vendorQualityWhiteListRegistered
                              : l10n.vendorQualityDecree43NotRegistered),
                    ),
                    _buildIndicatorPill(
                      context,
                      isOk: gate.isIsoValid,
                      text: gate.isoStatus == 'EXPIRED'
                          ? (isArabic ? 'شهادة الآيزو منتهية' : 'ISO Expired')
                          : (gate.hasIso && gate.isIsoValid
                              ? 'ISO 9001 ${gate.isoNumber ?? "Certified"}'
                              : (isArabic ? 'بدون شهادة آيزو' : 'No ISO')),
                    ),
                    _buildIndicatorPill(
                      context,
                      isOk: gate.precedentFound,
                      text: gate.precedentFound
                          ? '${l10n.vendorQualityPrecedentsFound} (${gate.precedentsCount})'
                          : l10n.vendorQualityNoPrecedentsFound,
                    ),
                  ],
                ),
                const SizedBox(height: 12),

                // Recommendation Box
                Container(
                  width: double.infinity,
                  padding: const EdgeInsetsDirectional.all(12.0),
                  decoration: BoxDecoration(
                    color: AppTheme.surfaceAlt,
                    borderRadius: BorderRadius.circular(6.0),
                    border: Border.all(color: AppTheme.border),
                  ),
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Icon(Icons.info_outline, color: badgeColor, size: 18),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Text(
                          reasonText,
                          style: TextStyle(
                            fontSize: DisplayDensityMode.clampFontSize(12),
                            fontWeight: FontWeight.w500,
                            color: AppTheme.textPrimaryOf(context),
                            height: 1.4,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
                if (gate.itemDecisions.isNotEmpty) ...[
                  const SizedBox(height: 10),
                  _buildItemDecisionsSection(context, gate.itemDecisions, isArabic),
                ],
                const SizedBox(height: 14),

                // Action Buttons
                Wrap(
                  spacing: 10,
                  runSpacing: 8,
                  children: [
                    if (gate.isExemptOrWaived)
                      AppButton(
                        label: l10n.vendorQualityApproveExemptionBtn,
                        icon: Icons.check_circle_outline,
                        variant: AppButtonVariant.primary,
                        isLoading: _isApplying,
                        onPressed: _isApplying ? null : () => _handleApplyDecision(context, gate),
                      ),
                    if (widget.onViewPrecedents != null)
                      AppButton(
                        label: l10n.vendorQualityViewPrecedentsBtn,
                        icon: Icons.history_edu_rounded,
                        variant: AppButtonVariant.secondary,
                        onPressed: widget.onViewPrecedents,
                      ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildItemDecisionsSection(
    BuildContext context,
    List<InspectionItemDecisionModel> decisions,
    bool isArabic,
  ) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsetsDirectional.all(10),
      decoration: BoxDecoration(
        color: AppTheme.cloudWhite,
        borderRadius: BorderRadius.circular(6),
        border: Border.all(color: AppTheme.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            isArabic ? 'حكم البنود (دستور الشحنة):' : 'Per-Item Shipment Ruling:',
            style: TextStyle(
              fontSize: DisplayDensityMode.clampFontSize(11.5),
              fontWeight: FontWeight.bold,
              color: AppTheme.textPrimaryOf(context),
            ),
          ),
          const SizedBox(height: 6),
          for (final item in decisions)
            Padding(
              padding: const EdgeInsetsDirectional.only(bottom: 4),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(
                    item.requiresIlac
                        ? Icons.warning_amber_rounded
                        : Icons.check_circle_outline,
                    size: 15,
                    color: item.requiresIlac ? AppTheme.crimson : AppTheme.emerald,
                  ),
                  const SizedBox(width: 6),
                  Expanded(
                    child: Text(
                      '${item.hsCode}${item.factoryName != null ? " (${item.factoryName})" : ""}: ${isArabic ? item.reasonAr : item.reasonEn}',
                      style: TextStyle(
                        fontSize: DisplayDensityMode.clampFontSize(11.5),
                        color: AppTheme.textPrimaryOf(context),
                      ),
                    ),
                  ),
                ],
              ),
            ),
        ],
      ),
    );
  }

  Widget _buildIndicatorPill(
    BuildContext context, {
    required bool isOk,
    required String text,
  }) {
    final color = isOk ? AppTheme.emerald : AppTheme.textSecondaryOf(context);
    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 8.0, vertical: 4.0),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.1),
        borderRadius: BorderRadius.circular(4.0),
        border: Border.all(color: color.withValues(alpha: 0.3)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(isOk ? Icons.check_circle_rounded : Icons.radio_button_unchecked, color: color, size: 14),
          const SizedBox(width: 4),
          Text(
            text,
            style: TextStyle(
              fontSize: DisplayDensityMode.clampFontSize(11),
              fontWeight: FontWeight.w600,
              color: color,
            ),
          ),
        ],
      ),
    );
  }

  Future<void> _handleApplyDecision(
    BuildContext context,
    InspectionGateResultModel gate,
  ) async {
    if (gate.importFileId == null) return;
    setState(() => _isApplying = true);
    try {
      final actions = ref.read(vendorQualityActionsProvider);
      final resp = await actions.applyInspectionDecision(
        importFileId: gate.importFileId!,
        purchaseOrderId: gate.purchaseOrderId,
        decision: gate.decision,
        action: gate.action,
        notes: gate.reasonAr,
      );
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              context.l10n.isArabic
                  ? resp.messageAr
                  : resp.messageEn,
            ),
            backgroundColor: AppTheme.emerald,
          ),
        );
      }
    } catch (e) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(e.toString()),
            backgroundColor: AppTheme.crimson,
          ),
        );
      }
    } finally {
      if (mounted) setState(() => _isApplying = false);
    }
  }
}
