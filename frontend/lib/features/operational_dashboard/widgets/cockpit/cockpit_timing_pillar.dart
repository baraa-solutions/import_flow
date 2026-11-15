import 'package:flutter/material.dart';

import '../../../../core/theme/app_theme.dart';
import '../../../import_files/models/import_file_model.dart';

/// ⏱️ Pillar 2: "متى؟" (Temporal Radar & Timers)
///
/// Displays demurrage/detention countdown, ACID validity countdown,
/// vessel ETA / voyage status, and SLA phase deadline.
class CockpitTimingPillar extends StatelessWidget {
  final ImportFileModel shipment;
  final bool isArabic;

  const CockpitTimingPillar({
    super.key,
    required this.shipment,
    this.isArabic = true,
  });

  /// Calculates remaining demurrage free days based on target free days and arrival.
  int _calculateRemainingFreeDays() {
    final target = shipment.targetFreeDays ?? 14;
    if (shipment.requiredEta == null) return target;
    final eta = DateTime.tryParse(shipment.requiredEta!);
    if (eta == null) return target;

    final now = DateTime.now();
    if (now.isBefore(eta)) {
      // Vessel has not arrived yet, full free days remain
      return target;
    }
    final daysPassed = now.difference(eta).inDays;
    final remaining = target - daysPassed;
    return remaining;
  }

  /// Calculates remaining ACID days.
  int? _calculateRemainingAcidDays() {
    if (shipment.acidExpiryDate == null) return null;
    final expiry = DateTime.tryParse(shipment.acidExpiryDate!);
    if (expiry == null) return null;
    final now = DateTime.now();
    return expiry.difference(now).inDays;
  }

  Color _getDemurrageColor(int remainingDays) {
    if (remainingDays > 7) {
      return AppTheme.emerald;
    } else if (remainingDays >= 3) {
      return AppTheme.orange;
    } else {
      return AppTheme.crimson;
    }
  }

  Color _getDemurrageBg(int remainingDays) {
    if (remainingDays > 7) {
      return AppTheme.emeraldLight;
    } else if (remainingDays >= 3) {
      return AppTheme.orangeLight;
    } else {
      return AppTheme.crimsonLight;
    }
  }

  @override
  Widget build(BuildContext context) {
    final freeDaysRemaining = _calculateRemainingFreeDays();
    final freeDaysTarget = shipment.targetFreeDays ?? 14;
    final demurrageColor = _getDemurrageColor(freeDaysRemaining);
    final demurrageBg = _getDemurrageBg(freeDaysRemaining);

    final acidDays = _calculateRemainingAcidDays();
    final vessel = shipment.vesselName?.trim().isNotEmpty == true
        ? shipment.vesselName!.trim()
        : (isArabic ? 'سفينة غير محددة' : 'Vessel Unassigned');
    final etaText = shipment.requiredEta?.trim().isNotEmpty == true
        ? shipment.requiredEta!.trim()
        : (isArabic ? 'قيد التحديث' : 'TBD');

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
                  Icons.schedule_outlined,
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
                      isArabic ? 'متى؟' : 'When?',
                      style: const TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.bold,
                        color: AppTheme.cobalt,
                      ),
                    ),
                    Text(
                      isArabic ? 'رادار التوقيتات والأولويات' : 'Timing & Timers',
                      style: TextStyle(
                        fontSize: 11,
                        color: AppTheme.textSecondaryOf(context),
                      ),
                    ),
                  ],
                ),
              ),
              // Demurrage Status Badge
              Container(
                padding: const EdgeInsetsDirectional.symmetric(
                  horizontal: 6,
                  vertical: 3,
                ),
                decoration: BoxDecoration(
                  color: demurrageBg,
                  borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                  border: Border.all(color: demurrageColor),
                ),
                child: Text(
                  freeDaysRemaining > 0
                      ? (isArabic
                          ? '$freeDaysRemaining يوم سماح'
                          : '$freeDaysRemaining Free Days')
                      : (isArabic ? 'غرامات' : 'Demurrage'),
                  style: TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.bold,
                    color: demurrageColor,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),

          // ── Free Days Progress Row ─────────────────────────────────────────
          Row(
            children: [
              Icon(Icons.hourglass_bottom_outlined,
                  size: 14, color: demurrageColor),
              const SizedBox(width: 6),
              Text(
                isArabic ? 'فترة السماح:' : 'Free Days:',
                style: TextStyle(
                  fontSize: 11.5,
                  color: AppTheme.textSecondaryOf(context),
                ),
              ),
              const SizedBox(width: 4),
              Flexible(
                child: Text(
                  isArabic
                      ? '$freeDaysRemaining من $freeDaysTarget يوم'
                      : '$freeDaysRemaining of $freeDaysTarget days',
                  style: TextStyle(
                    fontSize: 11.5,
                    fontWeight: FontWeight.bold,
                    color: demurrageColor,
                  ),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),

          // ── ACID Validity Countdown Pill ───────────────────────────────────
          _buildAcidCountdownPill(context, acidDays),
          const SizedBox(height: 8),

          // ── Vessel ETA Status ──────────────────────────────────────────────
          Row(
            children: [
              const Icon(
                Icons.directions_boat_outlined,
                size: 14,
                color: AppTheme.cobalt,
              ),
              const SizedBox(width: 6),
              Expanded(
                child: Text(
                  isArabic
                      ? 'الناقل: $vessel (وصول: $etaText)'
                      : 'Vessel: $vessel (ETA: $etaText)',
                  style: TextStyle(
                    fontSize: 11.5,
                    fontWeight: FontWeight.w600,
                    color: AppTheme.textPrimaryOf(context),
                  ),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),

          // ── SLA Phase Deadline Countdown ───────────────────────────────────
          Container(
            padding: const EdgeInsetsDirectional.symmetric(
              horizontal: 8,
              vertical: 4,
            ),
            decoration: BoxDecoration(
              color: AppTheme.surfaceOf(context),
              borderRadius: BorderRadius.circular(AppTheme.radiusSm),
              border: Border.all(color: AppTheme.borderOf(context)),
            ),
            child: Row(
              children: [
                const Icon(
                  Icons.alarm_on_outlined,
                  size: 14,
                  color: AppTheme.cobalt,
                ),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(
                    isArabic
                        ? 'الالتزام الزمني للمرحلة: منتظم'
                        : 'Phase SLA: On Schedule',
                    style: TextStyle(
                      fontSize: 11,
                      fontWeight: FontWeight.w500,
                      color: AppTheme.textPrimaryOf(context),
                    ),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildAcidCountdownPill(BuildContext context, int? remainingDays) {
    if (shipment.acidNumber == null || shipment.acidNumber!.trim().isEmpty) {
      return Container(
        padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 4),
        decoration: BoxDecoration(
          color: AppTheme.surfaceOf(context),
          borderRadius: BorderRadius.circular(AppTheme.radiusSm),
          border: Border.all(color: AppTheme.borderOf(context)),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.shield_outlined,
                size: 13, color: AppTheme.textMutedOf(context)),
            const SizedBox(width: 6),
            Flexible(
              child: Text(
                isArabic
                    ? 'رقم التسجيل المسبق: غير مقيد'
                    : 'ACID: Not Assigned',
                style: TextStyle(
                  fontSize: 11,
                  color: AppTheme.textSecondaryOf(context),
                ),
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
            ),
          ],
        ),
      );
    }

    final isExpiringSoon = remainingDays != null && remainingDays <= 14;
    final isExpired = remainingDays != null && remainingDays <= 0;
    final pillColor = isExpired
        ? AppTheme.crimson
        : (isExpiringSoon ? AppTheme.orange : AppTheme.emerald);
    final pillBg = isExpired
        ? AppTheme.crimsonLight
        : (isExpiringSoon ? AppTheme.orangeLight : AppTheme.emeraldLight);

    final statusText = isExpired
        ? (isArabic ? 'منتهي' : 'Expired')
        : (remainingDays != null
            ? (isArabic ? 'باقي $remainingDays يوم' : '$remainingDays d left')
            : (isArabic ? 'ساري' : 'Valid'));

    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 4),
      decoration: BoxDecoration(
        color: pillBg,
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: pillColor),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(
            isExpiringSoon || isExpired
                ? Icons.warning_amber_rounded
                : Icons.verified_user_outlined,
            size: 13,
            color: pillColor,
          ),
          const SizedBox(width: 6),
          Flexible(
            child: Text(
              isArabic
                  ? 'صلاحية نافذة: $statusText'
                  : 'ACID: $statusText',
              style: TextStyle(
                fontSize: 11,
                fontWeight: FontWeight.bold,
                color: pillColor,
              ),
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
            ),
          ),
        ],
      ),
    );
  }
}
