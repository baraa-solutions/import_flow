import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../../../../core/theme/app_theme.dart';
import 'control_bar_models.dart';

/// Zone 2: Executive 7-KPI Metric Strip matching the operational dashboard blueprint.
///
/// Features:
/// - Single horizontal row of exactly 7 cards in RTL order:
///   1. "ملفات نشطة" -> Count 34 -> Subtitle: "مسودة 6 • نهائي 28" (Theme: cobalt / dark blue)
///   2. "شحنات مبحرة" -> Count 12 -> Subtitle: "تتبع AIS" (Theme: sorourDeepBlue / ocean blue)
///   3. "أرضيات حرجة" -> Count 3 -> Subtitle: "تجاوزت أو قاربت الحد" (Theme: crimson / red alert)
///   4. "ACID يقترب" -> Count 2 -> Subtitle: "خلال 14 يوماً" (Theme: wcagOrange / warning)
///   5. "بانتظار بيان 46 ك.م" -> Count 4 -> Subtitle: "المرحلة 8" (Theme: transitPurple / cobalt)
///   6. "مطالبات مفتوحة" -> Count 5 -> Subtitle: "عجز / تلف" (Theme: crimson / warning)
///   7. "جاهزة للإغلاق" -> Count 2 -> Subtitle: "اجتازت بوابة التدقيق" (Theme: emerald / success)
/// - Colored top accent indicator strip on each card matching the blueprint mockup.
/// - Fixed compact card height: 74–82px following strict visual hierarchy.
/// - Wrapped in [SingleChildScrollView] with [Axis.horizontal] to prevent wrapping or overflowing.
/// - RTL compliant using [EdgeInsetsDirectional] exclusively.
/// - Wrapped in [SelectionArea].
class ExecutiveKpiStrip7 extends StatelessWidget {
  final ExecutiveKpiData data;
  final ValueChanged<int>? onCardTap;

  const ExecutiveKpiStrip7({
    super.key,
    this.data = const ExecutiveKpiData(),
    this.onCardTap,
  });

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final items = _buildItems(context, isDark);

    return SelectionArea(
      child: LayoutBuilder(
        builder: (context, constraints) {
          const double gap = 10.0;
          const double horizontalPadding = 32.0;
          final double availableWidth = constraints.maxWidth - horizontalPadding;
          final double computedCardWidth = (availableWidth - (gap * (items.length - 1))) / items.length;
          final double cardWidth = math.max(155.0, computedCardWidth);

          return SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            physics: const BouncingScrollPhysics(),
            padding: const EdgeInsetsDirectional.symmetric(horizontal: 16, vertical: 8),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                for (int i = 0; i < items.length; i++) ...[
                  SizedBox(
                    width: cardWidth,
                    child: _ExecutiveKpiCard(
                      item: items[i],
                      index: i,
                      isDark: isDark,
                      onTap: () {
                        if (items[i].onTap != null) {
                          items[i].onTap!();
                        } else if (onCardTap != null) {
                          onCardTap!(i);
                        }
                      },
                    ),
                  ),
                  if (i < items.length - 1) const SizedBox(width: gap),
                ],
              ],
            ),
          );
        },
      ),
    );
  }

  List<ExecutiveKpiItem> _buildItems(BuildContext context, bool isDark) {
    final isArabic = Directionality.of(context) == TextDirection.rtl ||
        Localizations.maybeLocaleOf(context)?.languageCode == 'ar';

    return [
      // Card 1 (Far right in RTL): ملفات نشطة
      ExecutiveKpiItem(
        title: isArabic ? 'ملفات نشطة' : 'Active Files',
        count: data.activeFilesCount,
        subtitle: isArabic
            ? data.activeFilesSubtitle
            : (data.activeFilesSubtitleEn ?? '0 Draft • 0 Final'),
        accentColor: AppTheme.sorourDeepBlue,
        valueColor: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
        onTap: data.onActiveFilesTap,
      ),
      // Card 2: شحنات مبحرة
      ExecutiveKpiItem(
        title: isArabic ? 'شحنات مبحرة' : 'Sailing Shipments',
        count: data.sailingShipmentsCount,
        subtitle: isArabic
            ? data.sailingShipmentsSubtitle
            : (data.sailingShipmentsSubtitleEn ?? 'Live AIS Tracking'),
        accentColor: AppTheme.sorourDeepBlue,
        valueColor: AppTheme.sorourDeepBlue,
        onTap: data.onSailingShipmentsTap,
      ),
      // Card 3: أرضيات حرجة
      ExecutiveKpiItem(
        title: isArabic ? 'أرضيات حرجة' : 'Demurrage Alerts',
        count: data.criticalDemurrageCount,
        subtitle: isArabic
            ? data.criticalDemurrageSubtitle
            : (data.criticalDemurrageSubtitleEn ?? 'Critical or Near Limit'),
        accentColor: AppTheme.crimson,
        valueColor: AppTheme.crimson,
        onTap: data.onCriticalDemurrageTap,
      ),
      // Card 4: ACID يقترب
      ExecutiveKpiItem(
        title: isArabic ? 'صلاحية ACID' : 'ACID Expiry',
        count: data.acidExpiringCount,
        subtitle: isArabic
            ? data.acidExpiringSubtitle
            : (data.acidExpiringSubtitleEn ?? 'Within 14 Days'),
        accentColor: AppTheme.wcagOrange,
        valueColor: AppTheme.wcagOrange,
        onTap: data.onAcidExpiringTap,
      ),
      // Card 5: بانتظار بيان 46 ك.م
      ExecutiveKpiItem(
        title: isArabic ? 'بانتظار بيان 46 ك.م' : 'Form 46 KM Pending',
        count: data.waitingStatement46Count,
        subtitle: isArabic
            ? data.waitingStatement46Subtitle
            : (data.waitingStatement46SubtitleEn ?? 'Phase 8 Customs'),
        accentColor: AppTheme.transitPurple,
        valueColor: AppTheme.transitPurple,
        onTap: data.onWaitingStatement46Tap,
      ),
      // Card 6: مطالبات مفتوحة
      ExecutiveKpiItem(
        title: isArabic ? 'مطالبات مفتوحة' : 'Open Claims',
        count: data.openClaimsCount,
        subtitle: isArabic
            ? data.openClaimsSubtitle
            : (data.openClaimsSubtitleEn ?? 'Shortage / Damage'),
        accentColor: AppTheme.crimson,
        valueColor: AppTheme.crimson,
        onTap: data.onOpenClaimsTap,
      ),
      // Card 7 (Far left in RTL): جاهزة للإغلاق
      ExecutiveKpiItem(
        title: isArabic ? 'جاهزة للإغلاق' : 'Ready for Closure',
        count: data.readyToCloseCount,
        subtitle: isArabic
            ? data.readyToCloseSubtitle
            : (data.readyToCloseSubtitleEn ?? 'Audit Gate Passed'),
        accentColor: AppTheme.emerald,
        valueColor: AppTheme.emerald,
        onTap: data.onReadyToCloseTap,
      ),
    ];
  }
}

/// Single compact KPI card widget following the visual hierarchy:
/// - Fixed height: 76–82px
/// - Top accent indicator strip (3px)
/// - Top row: small typography label (AppTheme.bodySmall / textSecondary)
/// - Middle row: bold accent count (height 1.1, bold)
/// - Bottom row: subtitle (AppTheme.caption / textMuted)
/// - Padding: EdgeInsetsDirectional.all(8.0)
class _ExecutiveKpiCard extends StatelessWidget {
  final ExecutiveKpiItem item;
  final int index;
  final bool isDark;
  final VoidCallback onTap;

  const _ExecutiveKpiCard({
    required this.item,
    required this.index,
    required this.isDark,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    final cardBg = isDark ? AppTheme.darkCardBackground : AppTheme.surface;
    final borderColor = isDark ? AppTheme.darkBorder : AppTheme.border;
    final textTheme = Theme.of(context).textTheme;

    return Container(
      constraints: const BoxConstraints(minHeight: 74),
      decoration: BoxDecoration(
        color: cardBg,
        borderRadius: BorderRadius.circular(AppTheme.radiusMd),
        border: Border.all(color: borderColor, width: 1),
        boxShadow: [
          BoxShadow(
            color: AppTheme.black.withValues(alpha: isDark ? 0.25 : 0.04),
            blurRadius: 4,
            offset: const Offset(0, 2),
          ),
        ],
      ),
      clipBehavior: Clip.antiAlias,
      child: Material(
        type: MaterialType.transparency,
        child: InkWell(
          onTap: onTap,
          borderRadius: BorderRadius.circular(AppTheme.radiusMd),
          hoverColor: item.accentColor.withValues(alpha: 0.04),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            mainAxisSize: MainAxisSize.min,
            children: [
              // Top colored accent strip (3px height)
              Container(
                height: 3.0,
                decoration: BoxDecoration(
                  color: item.accentColor,
                  borderRadius: const BorderRadiusDirectional.only(
                    topStart: Radius.circular(AppTheme.radiusSm),
                    topEnd: Radius.circular(AppTheme.radiusSm),
                  ),
                ),
              ),

              // Card Content with compact directional padding so 1.0x fits ~79px and 1.25x scales without overflow
              Padding(
                padding: const EdgeInsetsDirectional.symmetric(horizontal: 8.0, vertical: 6.0),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    // Top row: small typography label
                    Text(
                      item.title,
                      style: (textTheme.bodySmall ?? const TextStyle(fontSize: 11.5)).copyWith(
                        fontWeight: FontWeight.w600,
                        color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary,
                        letterSpacing: 0,
                      ),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                    const SizedBox(height: 2),

                    // Middle row: bold accent count with BiDi isolation
                    Text(
                      '\u200E${item.count}\u200E',
                      style: TextStyle(
                        fontSize: 22,
                        fontWeight: FontWeight.w800,
                        color: item.valueColor,
                        height: 1.1,
                        letterSpacing: -0.5,
                      ),
                    ),
                    const SizedBox(height: 2),

                    // Bottom row: subtitle (caption style)
                    Text(
                      item.subtitle,
                      style: (textTheme.labelSmall ?? const TextStyle(fontSize: 10.0)).copyWith(
                        fontWeight: FontWeight.w500,
                        color: isDark ? AppTheme.darkTextMuted : AppTheme.textMuted,
                        letterSpacing: 0,
                      ),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
