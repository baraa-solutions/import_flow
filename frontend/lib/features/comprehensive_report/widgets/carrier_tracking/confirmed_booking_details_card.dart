import 'package:flutter/material.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';
import '../../models/carrier_booking_dossier_model.dart';
import '../report_copy_badge.dart';
import 'origin_agent_details_block.dart';
import 'cut_off_deadlines_block.dart';

/// Sub-card displaying Confirmed Booking Details, Origin Agent & Precision Cut-off Deadlines.
class ConfirmedBookingDetailsCard extends StatelessWidget {
  final CarrierBookingDossierModel booking;

  const ConfirmedBookingDetailsCard({
    super.key,
    required this.booking,
  });

  @override
  Widget build(BuildContext context) {
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    final cardBg = AppTheme.surfaceOf(context);
    final borderColor = AppTheme.borderOf(context);
    final textPrimary = AppTheme.textPrimaryOf(context);

    final bookingNo = booking.bookingConfirmationNo ?? '—';
    final carrierName = booking.carrierLine ?? '—';
    final forwarderName = booking.forwarderAgentEgypt ?? '—';
    final isDirect = booking.isDirectRoute;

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
            // Top Bar: Section Title + Route Badge
            Row(
              children: [
                const Icon(
                  Icons.assignment_turned_in_outlined,
                  size: 18,
                  color: AppTheme.cobalt,
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    isAr ? 'بيانات تأكيد الحجز والوكيل' : 'Booking Confirmation & Agent Details',
                    style: TextStyle(
                      fontSize: DisplayDensityMode.clampFontSize(13),
                      fontWeight: FontWeight.bold,
                      color: textPrimary,
                    ),
                  ),
                ),
                _buildRouteBadge(context, isDirect: isDirect, isAr: isAr),
              ],
            ),
            const SizedBox(height: 12),

            // Booking Numbers & Egyptian Forwarder Grid
            LayoutBuilder(
              builder: (context, constraints) {
                final isCompact = constraints.maxWidth < 650;
                if (isCompact) {
                  return Column(
                    children: [
                      _buildInfoTile(
                        context,
                        label: isAr ? 'رقم تأكيد الحجز الملاحي' : 'Booking Confirmation No',
                        value: bookingNo,
                        isCode: true,
                        showCopy: bookingNo != '—',
                      ),
                      const SizedBox(height: 8),
                      _buildInfoTile(
                        context,
                        label: isAr ? 'الخط الملاحي الناقل' : 'Ocean Carrier Line',
                        value: carrierName,
                      ),
                      const SizedBox(height: 8),
                      _buildInfoTile(
                        context,
                        label: isAr ? 'الوكيل الشاحن في مصر' : 'Forwarder / Agent in Egypt',
                        value: forwarderName,
                      ),
                    ],
                  );
                }
                return Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(
                      child: _buildInfoTile(
                        context,
                        label: isAr ? 'رقم تأكيد الحجز الملاحي' : 'Booking Confirmation No',
                        value: bookingNo,
                        isCode: true,
                        showCopy: bookingNo != '—',
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: _buildInfoTile(
                        context,
                        label: isAr ? 'الخط الملاحي الناقل' : 'Ocean Carrier Line',
                        value: carrierName,
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: _buildInfoTile(
                        context,
                        label: isAr ? 'الوكيل الشاحن في مصر' : 'Forwarder / Agent in Egypt',
                        value: forwarderName,
                      ),
                    ),
                  ],
                );
              },
            ),
            const SizedBox(height: 14),

            // Origin Agent Block
            OriginAgentDetailsBlock(agent: booking.originAgent),
            const SizedBox(height: 14),

            // Precision Cut-off Suite & Terminals
            CutOffDeadlinesBlock(cutoffs: booking.cutOffDates),
          ],
        ),
      ),
    );
  }

  Widget _buildRouteBadge(BuildContext context, {required bool isDirect, required bool isAr}) {
    final color = isDirect ? AppTheme.emerald : AppTheme.cobalt;
    final text = isDirect
        ? (isAr ? 'مسار مباشر' : 'Direct Route')
        : (isAr ? 'ترانزيت متعدد الموانئ' : 'Transshipment Route');

    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: color.withValues(alpha: 0.35), width: 1),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(
            isDirect ? Icons.check_circle_outline : Icons.alt_route_rounded,
            size: 13,
            color: color,
          ),
          const SizedBox(width: 5),
          Text(
            text,
            style: TextStyle(
              fontSize: DisplayDensityMode.clampFontSize(11.5),
              fontWeight: FontWeight.w600,
              color: color,
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildInfoTile(
    BuildContext context, {
    required String label,
    required String value,
    bool isCode = false,
    bool showCopy = false,
  }) {
    final textPrimary = AppTheme.textPrimaryOf(context);
    final textSecondary = AppTheme.textSecondaryOf(context);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: TextStyle(
            fontSize: DisplayDensityMode.clampFontSize(11.5),
            color: textSecondary,
            fontWeight: FontWeight.w500,
          ),
        ),
        const SizedBox(height: 3),
        if (showCopy)
          Align(
            alignment: AlignmentDirectional.centerStart,
            child: ReportCopyBadge(textToCopy: value),
          )
        else
          Directionality(
            textDirection: isCode ? TextDirection.ltr : Directionality.of(context),
            child: Text(
              value,
              style: TextStyle(
                fontSize: DisplayDensityMode.clampFontSize(13),
                fontWeight: FontWeight.bold,
                color: textPrimary,
              ),
              overflow: TextOverflow.ellipsis,
            ),
          ),
      ],
    );
  }
}
