import 'package:flutter/material.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';
import '../../models/carrier_booking_dossier_model.dart';

/// Table displaying Multi-Leg Sailing Schedule (Planned Baseline vs. Actual per leg).
class MultiLegScheduleTable extends StatelessWidget {
  final List<MultiLegScheduleItemModel> legs;
  final String? fallbackVessel;
  final String? fallbackVoyage;
  final String? fallbackPol;
  final String? fallbackPod;
  final String? fallbackEtd;
  final String? fallbackEta;

  const MultiLegScheduleTable({
    super.key,
    required this.legs,
    this.fallbackVessel,
    this.fallbackVoyage,
    this.fallbackPol,
    this.fallbackPod,
    this.fallbackEtd,
    this.fallbackEta,
  });

  List<MultiLegScheduleItemModel> get effectiveLegs {
    if (legs.isNotEmpty) return legs;
    return [
      MultiLegScheduleItemModel(
        legSequence: 1,
        legType: 'MAIN_CARRIAGE',
        transportMode: 'SEA',
        originPort: fallbackPol ?? '—',
        destinationPort: fallbackPod ?? '—',
        vesselName: fallbackVessel ?? '—',
        voyageNumber: fallbackVoyage ?? '—',
        plannedDepartureDate: fallbackEtd,
        plannedArrivalDate: fallbackEta,
        delayVarianceDays: 0,
        status: 'ON_SCHEDULE',
      ),
    ];
  }

  @override
  Widget build(BuildContext context) {
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    final cardBg = AppTheme.surfaceOf(context);
    final borderColor = AppTheme.borderOf(context);
    final textPrimary = AppTheme.textPrimaryOf(context);
    final items = effectiveLegs;

    return SelectionArea(
      child: Container(
        decoration: BoxDecoration(
          color: cardBg,
          borderRadius: BorderRadius.circular(AppTheme.radiusMd),
          border: Border.all(color: borderColor, width: 1.0),
        ),
        padding: const EdgeInsetsDirectional.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // Header Row
            Row(
              children: [
                const Icon(
                  Icons.sailing_outlined,
                  size: 18,
                  color: AppTheme.cobalt,
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    isAr
                        ? 'جدول الإبحار والمحطات الانتقالية (المخطط والفعلي)'
                        : 'Multi-Leg Sailing Schedule (Planned vs. Actual)',
                    style: TextStyle(
                      fontSize: DisplayDensityMode.clampFontSize(13),
                      fontWeight: FontWeight.bold,
                      color: textPrimary,
                    ),
                  ),
                ),
                Container(
                  padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 3),
                  decoration: BoxDecoration(
                    color: AppTheme.cobalt.withValues(alpha: 0.1),
                    borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                  ),
                  child: Text(
                    isAr ? 'عدد المراحل: ${items.length}' : '${items.length} Legs',
                    style: TextStyle(
                      fontSize: DisplayDensityMode.clampFontSize(11),
                      fontWeight: FontWeight.w600,
                      color: AppTheme.cobalt,
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),

            // Legs List
            ListView.separated(
              shrinkWrap: true,
              physics: const NeverScrollableScrollPhysics(),
              itemCount: items.length,
              separatorBuilder: (_, __) => const SizedBox(height: 10),
              itemBuilder: (context, index) {
                final leg = items[index];
                return _buildLegTile(context, leg, index + 1, isAr);
              },
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildLegTile(
    BuildContext context,
    MultiLegScheduleItemModel leg,
    int sequence,
    bool isAr,
  ) {
    final borderColor = AppTheme.borderOf(context);
    final textPrimary = AppTheme.textPrimaryOf(context);
    final textSecondary = AppTheme.textSecondaryOf(context);

    final vesselText = leg.vesselName.isNotEmpty ? leg.vesselName : '—';
    final voyageText = leg.voyageNumber.isNotEmpty ? leg.voyageNumber : '';
    final routeText = '${leg.originPort.isNotEmpty ? leg.originPort : "—"} → ${leg.destinationPort.isNotEmpty ? leg.destinationPort : "—"}';
    final plannedDates = '${leg.plannedDepartureDate ?? "—"} → ${leg.plannedArrivalDate ?? "—"}';
    final actualDates = '${leg.actualDepartureDate ?? "—"} → ${leg.actualArrivalDate ?? "—"}';

    return Container(
      padding: const EdgeInsetsDirectional.all(12),
      decoration: BoxDecoration(
        color: AppTheme.surfaceAltOf(context),
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: borderColor, width: 0.8),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // Top Row: Leg Sequence + Delay Badge
          Row(
            children: [
              Container(
                padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 2),
                decoration: BoxDecoration(
                  color: AppTheme.charcoal.withValues(alpha: 0.08),
                  borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                ),
                child: Text(
                  isAr ? 'المرحلة $sequence' : 'Leg $sequence',
                  style: TextStyle(
                    fontSize: DisplayDensityMode.clampFontSize(11.5),
                    fontWeight: FontWeight.bold,
                    color: textPrimary,
                  ),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Row(
                  children: [
                    const Icon(Icons.directions_boat_outlined, size: 14, color: AppTheme.cobalt),
                    const SizedBox(width: 4),
                    Expanded(
                      child: Text(
                        voyageText.isNotEmpty ? '$vesselText ($voyageText)' : vesselText,
                        style: TextStyle(
                          fontSize: DisplayDensityMode.clampFontSize(12),
                          fontWeight: FontWeight.w600,
                          color: textPrimary,
                        ),
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                  ],
                ),
              ),
              _buildVarianceBadge(context, leg.delayVarianceDays, isAr),
            ],
          ),
          const SizedBox(height: 8),

          // Route row
          Row(
            children: [
              Icon(Icons.route_outlined, size: 14, color: textSecondary),
              const SizedBox(width: 6),
              Expanded(
                child: Directionality(
                  textDirection: TextDirection.ltr,
                  child: Text(
                    routeText,
                    style: TextStyle(
                      fontSize: DisplayDensityMode.clampFontSize(12),
                      fontWeight: FontWeight.bold,
                      color: AppTheme.cobalt,
                    ),
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),

          // Dates Grid: Planned vs Actual
          LayoutBuilder(
            builder: (context, constraints) {
              final isCompact = constraints.maxWidth < 550;
              if (isCompact) {
                return Column(
                  children: [
                    _buildDateRow(
                      label: isAr ? 'المواعيد المخططة (المغادرة / الوصول)' : 'Planned (ETD / ETA)',
                      dateRange: plannedDates,
                      textSecondary: textSecondary,
                      textPrimary: textPrimary,
                    ),
                    const SizedBox(height: 4),
                    _buildDateRow(
                      label: isAr ? 'المواعيد الفعلية (الإبحار / الوصول)' : 'Actual (ATD / ATA)',
                      dateRange: actualDates,
                      textSecondary: textSecondary,
                      textPrimary: textPrimary,
                      isActual: true,
                    ),
                  ],
                );
              }
              return Row(
                children: [
                  Expanded(
                    child: _buildDateRow(
                      label: isAr ? 'المواعيد المخططة (المغادرة / الوصول)' : 'Planned (ETD / ETA)',
                      dateRange: plannedDates,
                      textSecondary: textSecondary,
                      textPrimary: textPrimary,
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: _buildDateRow(
                      label: isAr ? 'المواعيد الفعلية (الإبحار / الوصول)' : 'Actual (ATD / ATA)',
                      dateRange: actualDates,
                      textSecondary: textSecondary,
                      textPrimary: textPrimary,
                      isActual: true,
                    ),
                  ),
                ],
              );
            },
          ),
        ],
      ),
    );
  }

  Widget _buildDateRow({
    required String label,
    required String dateRange,
    required Color textSecondary,
    required Color textPrimary,
    bool isActual = false,
  }) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: TextStyle(
            fontSize: DisplayDensityMode.clampFontSize(11),
            color: textSecondary,
          ),
        ),
        const SizedBox(height: 2),
        Directionality(
          textDirection: TextDirection.ltr,
          child: Text(
            dateRange,
            style: TextStyle(
              fontSize: DisplayDensityMode.clampFontSize(11.5),
              fontWeight: isActual ? FontWeight.bold : FontWeight.w500,
              color: textPrimary,
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildVarianceBadge(BuildContext context, int varianceDays, bool isAr) {
    final isOnSchedule = varianceDays <= 0;
    final color = isOnSchedule ? AppTheme.emerald : AppTheme.crimson;
    final label = isOnSchedule
        ? (isAr ? 'في الموعد المحدد' : 'On Schedule')
        : (isAr ? 'تأخير (+$varianceDays يوم)' : 'Delayed (+$varianceDays Days)');

    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: color.withValues(alpha: 0.35), width: 0.8),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(
            isOnSchedule ? Icons.check_circle_outline : Icons.warning_amber_rounded,
            size: 12,
            color: color,
          ),
          const SizedBox(width: 4),
          Text(
            label,
            style: TextStyle(
              fontSize: DisplayDensityMode.clampFontSize(11),
              fontWeight: FontWeight.bold,
              color: color,
            ),
          ),
        ],
      ),
    );
  }
}
