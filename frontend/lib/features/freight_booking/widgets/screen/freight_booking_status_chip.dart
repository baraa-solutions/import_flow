import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';
import '../../models/freight_booking_model.dart';
import '../freight_booking_ui.dart';

/// Standard interactive status chip / badge for Freight Bookings.
/// Encapsulates severity styling, localization, status tooltips, and action tap triggers.
class FreightBookingStatusChip extends StatelessWidget {
  final String status;
  final bool isActive;
  final String? billOfLadingNo;
  final VoidCallback? onTap;
  final AppStatusBadgeSize size;

  const FreightBookingStatusChip({
    super.key,
    required this.status,
    this.isActive = true,
    this.billOfLadingNo,
    this.onTap,
    this.size = AppStatusBadgeSize.small,
  });

  /// Factory constructor to build directly from a [ShipmentBookingModel].
  factory FreightBookingStatusChip.fromBooking({
    Key? key,
    required ShipmentBookingModel booking,
    VoidCallback? onTap,
    AppStatusBadgeSize size = AppStatusBadgeSize.small,
  }) {
    return FreightBookingStatusChip(
      key: key,
      status: booking.status,
      isActive: booking.isActive,
      billOfLadingNo: booking.billOfLadingNo,
      onTap: onTap,
      size: size,
    );
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final st = FbkUi.status(l, status);

    final tip = (status == 'Confirmed' || status == 'Amended')
        ? l.fbkStatusTipConfirmed
        : (status == 'Sailed'
            ? l.fbkStatusTipSailed(billOfLadingNo ?? '-')
            : l.fbkStatusTipPending);

    final badge = AppStatusBadge(
      label: st.label,
      severity: !isActive ? AppSeverity.danger : st.severity,
      size: size,
      icon: (status == 'Sailed' || FbkUi.canDepart(status) || onTap == null)
          ? st.icon
          : Icons.touch_app,
    );

    if (onTap == null) {
      return Tooltip(message: tip, child: badge);
    }

    return Tooltip(
      message: tip,
      child: InkWell(
        borderRadius: BorderRadius.circular(20),
        onTap: onTap,
        child: badge,
      ),
    );
  }
}
