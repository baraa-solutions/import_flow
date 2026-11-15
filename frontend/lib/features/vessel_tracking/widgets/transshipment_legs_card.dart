import 'package:flutter/material.dart';

import '../../../core/theme/app_theme.dart';
import '../models/transshipment_leg_model.dart';
import 'leg_delay_badge.dart';
import 'route_type_badge.dart';

/// 🚢 بطاقة خط سير المراحل الملاحية والترانزيت والجدول الأساسي (Baseline Schedule)
class TransshipmentLegsCard extends StatelessWidget {
  final List<TransshipmentLegModel> legs;
  final DateTime? baselinePodEta;
  final DateTime? recalculatedPodEta;
  final int totalDelayDays;
  final VoidCallback? onReviewLegs;

  const TransshipmentLegsCard({
    super.key,
    required this.legs,
    this.baselinePodEta,
    this.recalculatedPodEta,
    this.totalDelayDays = 0,
    this.onReviewLegs,
  });

  static String _formatDate(DateTime dt) =>
      '${dt.year}-${dt.month.toString().padLeft(2, '0')}-${dt.day.toString().padLeft(2, '0')}';

  @override
  Widget build(BuildContext context) {
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';
    final isDark = AppTheme.isDark(context);

    if (legs.isEmpty) return const SizedBox.shrink();

    final isDirect = legs.length <= 1;
    final hubNames = isDirect
        ? <String>[]
        : [for (int i = 0; i < legs.length - 1; i++) legs[i].toPortName];

    final effectiveBaseline = baselinePodEta ?? legs.last.plannedEta;
    final effectiveRecalculated = recalculatedPodEta ??
        (totalDelayDays > 0 ? effectiveBaseline.add(Duration(days: totalDelayDays)) : effectiveBaseline);

    return Container(
      decoration: AppTheme.cardDecorationOf(context),
      padding: const EdgeInsetsDirectional.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _buildHeader(isArabic, isDirect, hubNames),
          const SizedBox(height: 12),
          _buildBaselineSummary(isArabic, isDark, effectiveBaseline, effectiveRecalculated),
          const SizedBox(height: 14),
          _buildLegsList(isArabic, isDark),
        ],
      ),
    );
  }

  Widget _buildHeader(bool isArabic, bool isDirect, List<String> hubNames) {
    return Wrap(
      spacing: 12,
      runSpacing: 8,
      alignment: WrapAlignment.spaceBetween,
      crossAxisAlignment: WrapCrossAlignment.center,
      children: [
        Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.alt_route, color: AppTheme.cobalt, size: 20),
            const SizedBox(width: 8),
            Text(
              isArabic
                  ? 'مراحل الترانزيت والجدول الأساسي (Multi-Leg Baseline)'
                  : 'Multi-Leg Schedule & Transshipment Baseline',
              style: const TextStyle(fontSize: 14, fontWeight: FontWeight.bold, color: AppTheme.wcagCobalt),
            ),
          ],
        ),
        RouteTypeBadge(
          isDirectRoute: isDirect,
          transshipmentCount: hubNames.length,
          hubNames: hubNames,
        ),
      ],
    );
  }

  Widget _buildBaselineSummary(
    bool isArabic,
    bool isDark,
    DateTime baselineEta,
    DateTime recalculatedEta,
  ) {
    final hasDelay = totalDelayDays > 0;

    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 12, vertical: 8),
      decoration: BoxDecoration(
        color: isDark ? AppTheme.darkSurface : AppTheme.surfaceAlt,
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: isDark ? AppTheme.darkBorder : AppTheme.border),
      ),
      child: Wrap(
        spacing: 14,
        runSpacing: 6,
        alignment: WrapAlignment.spaceBetween,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.event_note_outlined, size: 16, color: AppTheme.cobalt),
              const SizedBox(width: 6),
              Text(
                isArabic
                    ? 'موعد الوصول المخطط (Baseline): ${_formatDate(baselineEta)} (24 يوم ترانزيت)'
                    : 'Planned Baseline POD ETA: ${_formatDate(baselineEta)} (24d Transit)',
                style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold),
              ),
            ],
          ),
          if (hasDelay)
            Container(
              padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 3),
              decoration: BoxDecoration(
                color: AppTheme.crimsonLight,
                borderRadius: BorderRadius.circular(4),
                border: Border.all(color: AppTheme.crimson.withValues(alpha: 0.4)),
              ),
              child: Text(
                isArabic
                    ? 'الموعد المحدث مع الترحيل: ${_formatDate(recalculatedEta)} (+$totalDelayDays يوم)'
                    : 'Cascaded POD ETA: ${_formatDate(recalculatedEta)} (+$totalDelayDays Days)',
                style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.bold, color: AppTheme.crimson),
              ),
            ),
        ],
      ),
    );
  }

  Widget _buildLegsList(bool isArabic, bool isDark) {
    return Column(
      children: [
        for (int i = 0; i < legs.length; i++) ...[
          _buildLegTile(legs[i], isArabic, isDark),
          if (i < legs.length - 1 && legs[i].dwellWindowDays > 0)
            _buildDwellWindowSeparator(i + 1, legs[i], isArabic, isDark),
        ],
      ],
    );
  }

  Widget _buildLegTile(TransshipmentLegModel leg, bool isArabic, bool isDark) {
    return Container(
      margin: const EdgeInsetsDirectional.only(bottom: 8),
      padding: const EdgeInsetsDirectional.all(12),
      decoration: BoxDecoration(
        color: isDark ? AppTheme.charcoalSurface : AppTheme.surface,
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: isDark ? AppTheme.darkBorder : AppTheme.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Container(
                padding: const EdgeInsetsDirectional.symmetric(horizontal: 6, vertical: 2),
                decoration: BoxDecoration(
                  color: AppTheme.cobalt.withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(4),
                ),
                child: Text(
                  leg.legName,
                  style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.bold, color: AppTheme.cobalt),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  '${leg.fromPortName} (${leg.fromPortCode}) ➔ ${leg.toPortName} (${leg.toPortCode})',
                  style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.bold),
                ),
              ),
              LegDelayBadge(delayDays: leg.delayDays, delayReason: leg.delayReason),
            ],
          ),
          const SizedBox(height: 8),
          Wrap(
            spacing: 14,
            runSpacing: 4,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              _infoItem(Icons.directions_boat, 'السفينة: ${leg.vesselName} (${leg.serviceName})'),
              _infoItem(
                Icons.schedule,
                'المخطط: ${_formatDate(leg.plannedEtd)} ➔ ${_formatDate(leg.plannedEta)} (${leg.plannedTransitDays} أيام)',
              ),
              if (leg.actualAtd != null || leg.actualAta != null)
                _infoItem(
                  Icons.check_circle_outline,
                  'الفعلي: ${leg.actualAtd != null ? _formatDate(leg.actualAtd!) : "—"} ➔ ${leg.actualAta != null ? _formatDate(leg.actualAta!) : "—"}',
                  color: AppTheme.wcagEmerald,
                ),
              Container(
                padding: const EdgeInsetsDirectional.symmetric(horizontal: 6, vertical: 2),
                decoration: BoxDecoration(
                  color: isDark ? AppTheme.darkSurface : AppTheme.surfaceAlt,
                  borderRadius: BorderRadius.circular(4),
                  border: Border.all(color: isDark ? AppTheme.darkBorder : AppTheme.border),
                ),
                child: Text(
                  'حالة الحاوية: ${leg.containerState.label(isArabic)}',
                  style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildDwellWindowSeparator(int hubNumber, TransshipmentLegModel previousLeg, bool isArabic, bool isDark) {
    final hubName = previousLeg.toPortName;
    final dwellDays = previousLeg.dwellWindowDays;
    final dwellStart = previousLeg.plannedEta;
    final dwellEnd = dwellStart.add(Duration(days: dwellDays));

    return Container(
      margin: const EdgeInsetsDirectional.only(bottom: 8),
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 12, vertical: 6),
      decoration: BoxDecoration(
        color: isDark ? const Color(0xFF312E81).withValues(alpha: 0.25) : const Color(0xFFEEF2FF),
        borderRadius: BorderRadius.circular(6),
        border: Border.all(color: isDark ? const Color(0xFF4F46E5).withValues(alpha: 0.5) : const Color(0xFFC7D2FE)),
      ),
      child: Row(
        children: [
          const Icon(Icons.warehouse_outlined, size: 15, color: Color(0xFF6366F1)),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              isArabic
                  ? 'محطة الترانزيت $hubNumber ($hubName): فترة المكوث بالرصيف (Dwell Window) من ${_formatDate(dwellStart)} إلى ${_formatDate(dwellEnd)} ($dwellDays أيام)'
                  : 'Hub $hubNumber ($hubName): Dwell Window from ${_formatDate(dwellStart)} to ${_formatDate(dwellEnd)} ($dwellDays Days)',
              style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600, color: Color(0xFF4F46E5)),
            ),
          ),
        ],
      ),
    );
  }

  Widget _infoItem(IconData icon, String text, {Color? color}) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(icon, size: 13, color: color ?? AppTheme.cobalt),
        const SizedBox(width: 4),
        Text(text, style: TextStyle(fontSize: 11.5, color: color)),
      ],
    );
  }
}
