import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../models/freight_booking_model.dart';
import 'freight_booking_ui.dart';
import 'vessel_ata_confirmation_tab.dart';
import 'vessel_eta_tracking_history_tab.dart';

/// Modal dialog for periodic 3-day ETA vessel transit tracking and ATA arrival confirmation (TASK-BE-11).
class VesselEtaTrackingDialog extends ConsumerStatefulWidget {
  final ShipmentBookingModel booking;

  const VesselEtaTrackingDialog({
    super.key,
    required this.booking,
  });

  static Future<bool?> show(
    BuildContext context,
    ShipmentBookingModel booking,
  ) {
    return showDialog<bool>(
      context: context,
      barrierDismissible: false,
      builder: (context) => VesselEtaTrackingDialog(booking: booking),
    );
  }

  @override
  ConsumerState<VesselEtaTrackingDialog> createState() => _VesselEtaTrackingDialogState();
}

class _VesselEtaTrackingDialogState extends ConsumerState<VesselEtaTrackingDialog> with SingleTickerProviderStateMixin {
  late TabController _tabController;

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 2, vsync: this);
  }

  @override
  void dispose() {
    _tabController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final b = widget.booking;
    final isArrived = b.isAtaConfirmed || b.status == 'Arrived';

    return Dialog(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppTheme.radiusLg)),
      insetPadding: const EdgeInsets.symmetric(horizontal: 24, vertical: 24),
      backgroundColor: AppTheme.surfaceOf(context),
      child: SelectionArea(
        child: ConstrainedBox(
          constraints: BoxConstraints(maxWidth: 800, maxHeight: MediaQuery.sizeOf(context).height * 0.85),
          child: Column(
            children: [
              // Header
              Container(
                padding: const EdgeInsetsDirectional.symmetric(horizontal: 20, vertical: 14),
                decoration: const BoxDecoration(
                  color: AppTheme.charcoal,
                  borderRadius: BorderRadius.vertical(top: Radius.circular(AppTheme.radiusLg)),
                ),
                child: Row(
                  children: [
                    const Icon(Icons.directions_boat_rounded, color: AppTheme.cobalt, size: 24),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            l.isArabic
                                ? 'متابعة مسار الرحلة البحرية وتأكيد الوصول (ATA)'
                                : 'Vessel Transit Tracking & Arrival (ATA)',
                            style: const TextStyle(
                              fontSize: 15,
                              fontWeight: FontWeight.bold,
                              color: AppTheme.cloudWhite,
                            ),
                          ),
                          Text(
                            '${b.bookingCode} | ${b.vesselName ?? "-"} (${b.voyageNumber ?? "-"})',
                            style: TextStyle(
                              fontSize: 12,
                              color: AppTheme.cloudWhite.withValues(alpha: 0.7),
                            ),
                          ),
                        ],
                      ),
                    ),
                    IconButton(
                      icon: const Icon(Icons.close, color: AppTheme.cloudWhite),
                      onPressed: () => Navigator.of(context).pop(),
                    ),
                  ],
                ),
              ),

              Expanded(
                child: LayoutBuilder(
                  builder: (context, constraints) {
                    final statusCard = Padding(
                      padding: const EdgeInsetsDirectional.all(16),
                      child: Container(
                        padding: const EdgeInsetsDirectional.all(12),
                        decoration: BoxDecoration(
                          color: isArrived
                              ? AppTheme.severityBackgroundOf(context, AppSeverity.success)
                              : AppTheme.severityBackgroundOf(context, AppSeverity.info),
                          borderRadius: BorderRadius.circular(AppTheme.radiusMd),
                          border: Border.all(
                            color: isArrived
                                ? AppTheme.severityForegroundOf(context, AppSeverity.success).withValues(alpha: 0.3)
                                : AppTheme.cobalt.withValues(alpha: 0.3),
                          ),
                        ),
                        child: Row(
                          children: [
                            Icon(
                              isArrived ? Icons.anchor_rounded : Icons.sailing_rounded,
                              color: isArrived
                                  ? AppTheme.severityForegroundOf(context, AppSeverity.success)
                                  : AppTheme.cobalt,
                              size: 28,
                            ),
                            const SizedBox(width: 14),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Row(
                                    children: [
                                      Text(
                                        isArrived
                                            ? (l.isArabic ? 'وصلت الميناء (ATA مؤكد)' : 'Arrived at Port (ATA Confirmed)')
                                            : (l.isArabic ? 'الشحنة مبحرة في الترانزيت' : 'Shipment in Sea Transit'),
                                        style: TextStyle(
                                          fontWeight: FontWeight.bold,
                                          fontSize: 13,
                                          color: isArrived
                                              ? AppTheme.severityForegroundOf(context, AppSeverity.success)
                                              : AppTheme.cobalt,
                                        ),
                                      ),
                                      const Spacer(),
                                      if (b.ata != null)
                                        Text(
                                          'ATA: ${b.ata!.substring(0, 10)}',
                                          style: TextStyle(
                                            fontWeight: FontWeight.bold,
                                            fontSize: 12,
                                            color: AppTheme.severityForegroundOf(context, AppSeverity.success),
                                          ),
                                        ),
                                    ],
                                  ),
                                  const SizedBox(height: 4),
                                  Wrap(
                                    spacing: 8,
                                    runSpacing: 4,
                                    crossAxisAlignment: WrapCrossAlignment.center,
                                    children: [
                                      Text(
                                        'POL: ${b.polName ?? "-"} ➔ POD: ${b.podName ?? "-"} | ETD: ${b.etd != null ? b.etd!.substring(0, 10) : "-"} | Current ETA: ${b.eta != null ? b.eta!.substring(0, 10) : "-"}',
                                        style: TextStyle(
                                          fontSize: 11.5,
                                          color: AppTheme.textSecondaryOf(context),
                                        ),
                                      ),
                                      FbkEtaSourceBadge(eta: b.eta, etaSource: b.etaSource),
                                    ],
                                  ),
                                ],
                              ),
                            ),
                          ],
                        ),
                      ),
                    );

                    final tabBar = TabBar(
                      controller: _tabController,
                      labelColor: AppTheme.cobalt,
                      unselectedLabelColor: AppTheme.textSecondaryOf(context),
                      indicatorColor: AppTheme.cobalt,
                      tabs: [
                        Tab(
                          icon: const Icon(Icons.history_rounded, size: 18),
                          text: l.isArabic ? 'سجل تحديثات المسار (كل 3 أيام)' : 'Tracking History (Every 3 Days)',
                        ),
                        Tab(
                          icon: Icon(isArrived ? Icons.verified_rounded : Icons.anchor_rounded, size: 18),
                          text: l.isArabic ? 'تأكيد وصول الميناء (Confirm ATA)' : 'Confirm Arrival (ATA)',
                        ),
                      ],
                    );

                    final tabBarView = TabBarView(
                      controller: _tabController,
                      children: [
                        VesselEtaTrackingHistoryTab(
                          booking: widget.booking,
                          ref: ref,
                        ),
                        VesselAtaConfirmationTab(
                          booking: widget.booking,
                          ref: ref,
                          isArrived: isArrived,
                        ),
                      ],
                    );

                    if (constraints.maxHeight < 560) {
                      return SingleChildScrollView(
                        child: Column(
                          children: [
                            statusCard,
                            tabBar,
                            SizedBox(height: 560, child: tabBarView),
                          ],
                        ),
                      );
                    }

                    return Column(
                      children: [
                        statusCard,
                        tabBar,
                        Expanded(child: tabBarView),
                      ],
                    );
                  },
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
