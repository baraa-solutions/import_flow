import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/providers/navigation_provider.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/widgets.dart';
import '../models/vessel_tracking_model.dart';
import '../providers/vessel_tracking_provider.dart';
import '../widgets/periodic_shipment_tracking_table.dart';
import '../widgets/sliding_telemetry_drawer.dart';
import '../widgets/tracking_source_status_banner.dart';
import '../widgets/vessel_tracking_sla_hub.dart';

/// 🚢 Periodic Shipment Tracking & Carrier SLA Hub Screen
///
/// Implements 72-Hour periodic verification SLA, 1-click carrier track & trace,
/// automated port berthing workflow, side-by-side 460px SlidingTelemetryDrawer,
/// multi-leg transshipment sync, and site delivery schedules (+13d).
/// Strictly adheres to Clean Architecture and the 400-line ceiling.
class VesselTrackingRadarScreen extends ConsumerStatefulWidget {
  const VesselTrackingRadarScreen({super.key});

  @override
  ConsumerState<VesselTrackingRadarScreen> createState() =>
      _VesselTrackingRadarScreenState();
}

class _VesselTrackingRadarScreenState
    extends ConsumerState<VesselTrackingRadarScreen> {
  final TextEditingController _searchCtrl = TextEditingController();
  String _filterQuery = '';
  ShipmentTrackingModel? _selectedShipment;

  @override
  void initState() {
    super.initState();
    _searchCtrl.addListener(() {
      setState(() {
        _filterQuery = _searchCtrl.text.trim().toLowerCase();
      });
    });
  }

  @override
  void dispose() {
    _searchCtrl.dispose();
    super.dispose();
  }

  Future<void> _handleConfirmOnSchedule(int importFileId) async {
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';
    try {
      await ref
          .read(vesselTrackingRadarProvider.notifier)
          .confirmOnSchedule(importFileId: importFileId);

      if (mounted) {
        AppTheme.snackBar(
          context,
          isArabic
              ? 'تم تأكيد الالتزام بالموعد وإعادة ضبط دورة المتابعة 72 ساعة بنجاح'
              : 'On-schedule confirmed and 72-hour review cycle reset successfully',
          severity: AppSeverity.success,
        );
      }
    } catch (e) {
      if (mounted) {
        AppTheme.snackBar(
          context,
          isArabic ? 'فشل تأكيد الالتزام بالموعد: $e' : 'Failed to confirm on-schedule: $e',
          severity: AppSeverity.danger,
        );
      }
    }
  }

  Future<void> _handleSaveFollowUp({
    required int importFileId,
    required String currentLocationStatus,
    String? handlingFacility,
    String? latestMove,
    DateTime? updatedPodEta,
    String? notes,
    List<TransshipmentLegModel>? updatedLegs,
  }) async {
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';
    try {
      await ref.read(vesselTrackingRadarProvider.notifier).recordFollowUp(
            importFileId: importFileId,
            currentLocationStatus: currentLocationStatus,
            handlingFacility: handlingFacility,
            latestMove: latestMove,
            updatedPodEta: updatedPodEta,
            notes: notes,
            updatedLegs: updatedLegs,
          );

      if (mounted) {
        AppTheme.snackBar(
          context,
          isArabic
              ? 'تم حفظ التحديث التفصيلي وتعديل مواعيد الترانزيت بنجاح'
              : 'Detailed follow-up and transshipment legs updated successfully',
          severity: AppSeverity.success,
        );
      }
    } catch (e) {
      if (mounted) {
        AppTheme.snackBar(
          context,
          isArabic ? 'حدث خطأ أثناء حفظ التحديث: $e' : 'Error saving follow-up: $e',
          severity: AppSeverity.danger,
        );
      }
    }
  }

  Future<void> _handleConfirmArrival(ShipmentTrackingModel shipment) async {
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';

    final confirmed = await AppConfirmDialog.show(
      context,
      title: isArabic ? 'تأكيد رسو السفينة بالميناء' : 'Confirm Vessel Port Berthing',
      message: isArabic
          ? 'هل تؤكد رسو السفينة ${shipment.vesselName ?? ""} للشحنة ${shipment.effectiveShipmentCode} بالميناء المصري؟ سيؤدي ذلك لتفعيل بدء احتساب فترة السماح وإنشاء مهمة سداد إذن التسليم.'
          : 'Confirm vessel berthing for shipment ${shipment.effectiveShipmentCode}? This will initiate the free days demurrage countdown and trigger the delivery order payment task.',
      confirmLabel: isArabic ? 'تأكيد الرسو' : 'Confirm Berthing',
      confirmVariant: AppButtonVariant.success,
      icon: Icons.anchor,
    );

    if (!confirmed) return;

    try {
      await ref
          .read(vesselTrackingRadarProvider.notifier)
          .confirmArrival(importFileId: shipment.importFileId);

      if (mounted) {
        AppTheme.snackBar(
          context,
          isArabic
              ? 'تم تأكيد رسو السفينة بنجاح، وتفعيل بدء احتساب السماح، وإنشاء مهمة سداد إذن التسليم.'
              : 'Vessel berthing confirmed successfully, free days countdown initiated, and delivery order payment task created.',
          severity: AppSeverity.success,
          duration: const Duration(seconds: 6),
          action: SnackBarAction(
            label: isArabic ? 'الانتقال للتخليص' : 'Go to Clearance',
            textColor: AppTheme.cloudWhite,
            onPressed: () {
              ref.read(navigationIndexProvider.notifier).state = 27;
            },
          ),
        );
      }
    } catch (e) {
      if (mounted) {
        AppTheme.snackBar(
          context,
          isArabic
              ? 'فشل تأكيد رسو السفينة: $e'
              : 'Failed to confirm vessel arrival: $e',
          severity: AppSeverity.danger,
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final radarState = ref.watch(vesselTrackingRadarProvider);
    final density = ref.watch(displayDensityProvider);
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';

    return Scaffold(
      backgroundColor: Theme.of(context).scaffoldBackgroundColor,
      appBar: PageHeader(
        icon: Icons.track_changes_outlined,
        title: isArabic
            ? 'مركز متابعة الشحنات الدورية ورادار التتبع'
            : 'Periodic Shipment Tracking & Track SLA Hub',
        subtitle: isArabic
            ? 'متابعة دورية كل 72 ساعة، تتبع الخطوط الملاحية، واحتساب مواعيد التوريد'
            : '72-Hour Periodic Review SLA, Carrier Track & Trace, and Site Delivery Schedules',
        actions: [
          IconButton(
            tooltip: isArabic ? 'تحديث البيانات الفورية' : 'Refresh Telemetry',
            icon: Icon(Icons.refresh, color: AppTheme.cloudWhite.withValues(alpha: 0.85)),
            onPressed: () =>
                ref.read(vesselTrackingRadarProvider.notifier).fetchRadarOverview(),
          ),
          const SizedBox(width: 4),
          const BackToDashboardButton(),
          const SizedBox(width: 8),
        ],
      ),
      body: SelectionArea(
        child: radarState.when(
          loading: () => AppLoadingState(
            message: isArabic
                ? 'جاري تحميل جدول المتابعة الدورية وحالات الشحنات...'
                : 'Loading periodic tracking schedule and shipment SLA metrics...',
          ),
          error: (err, _) => Center(
            child: Container(
              decoration: AppTheme.cardDecorationOf(context),
              padding: const EdgeInsetsDirectional.all(24),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Icon(Icons.error_outline, color: AppTheme.crimson, size: 48),
                  const SizedBox(height: 12),
                  Text(
                    isArabic
                        ? 'تعذر تحميل بيانات المتابعة الدورية: $err'
                        : 'Unable to load periodic tracking data: $err',
                    textAlign: TextAlign.center,
                    style: TextStyle(fontSize: 14, color: AppTheme.textPrimaryOf(context)),
                  ),
                  const SizedBox(height: 16),
                  AppButton(
                    label: isArabic ? 'إعادة المحاولة' : 'Retry',
                    icon: Icons.refresh,
                    variant: AppButtonVariant.primary,
                    size: AppButtonSize.small,
                    onPressed: () => ref
                        .read(vesselTrackingRadarProvider.notifier)
                        .fetchRadarOverview(),
                  ),
                ],
              ),
            ),
          ),
          data: (overview) => _buildContent(overview, isArabic, density),
        ),
      ),
    );
  }

  Widget _buildContent(
    LiveRadarOverviewModel overview,
    bool isArabic,
    DisplayDensityMode density,
  ) {
    final filtered = overview.shipments.where((s) {
      if (_filterQuery.isEmpty) return true;
      final q = _filterQuery;
      return s.effectiveShipmentCode.toLowerCase().contains(q) ||
          s.effectiveBlNumber.toLowerCase().contains(q) ||
          (s.vesselName ?? '').toLowerCase().contains(q) ||
          (s.shippingLineName ?? '').toLowerCase().contains(q) ||
          s.effectiveProjectName.toLowerCase().contains(q) ||
          s.effectiveLocationStatus.toLowerCase().contains(q) ||
          s.polPortName.toLowerCase().contains(q) ||
          s.podPortName.toLowerCase().contains(q);
    }).toList();

    final currentSelected = _selectedShipment == null
        ? null
        : overview.shipments.firstWhere(
            (s) => s.importFileId == _selectedShipment!.importFileId,
            orElse: () => _selectedShipment!,
          );

    final mainColumn = Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        TrackingSourceStatusBanner(
          overview: overview,
          onRetrySync: () => ref.read(vesselTrackingRadarProvider.notifier).fetchRadarOverview(),
        ),
        SizedBox(height: density.byDensity(12.0, 10.0, 6.0)),
        VesselTrackingSlaHub(shipments: overview.shipments),
        SizedBox(height: density.byDensity(16.0, 12.0, 8.0)),
        _buildSearchBar(isArabic),
        SizedBox(height: density.byDensity(16.0, 12.0, 8.0)),
        PeriodicShipmentTrackingTable(
          shipments: filtered,
          selectedShipment: currentSelected,
          onSelectShipment: (s) => setState(() => _selectedShipment = s),
          onConfirmOnSchedule: (s) => _handleConfirmOnSchedule(s.importFileId),
          onRecordFollowUp: (s) async {
            setState(() => _selectedShipment = s);
          },
          onConfirmArrival: _handleConfirmArrival,
        ),
      ],
    );

    return LayoutBuilder(
      builder: (context, constraints) {
        final isStackedDrawer = constraints.maxWidth < 1100;
        final drawerWidth = constraints.maxWidth < 500 ? constraints.maxWidth : 460.0;

        return SingleChildScrollView(
          padding: density.contentPadding,
          child: isStackedDrawer
              ? Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    mainColumn,
                    if (currentSelected != null) ...[
                      SizedBox(height: density.byDensity(16.0, 12.0, 8.0)),
                      SlidingTelemetryDrawer(
                        shipment: currentSelected,
                        onClose: () => setState(() => _selectedShipment = null),
                        onConfirmOnSchedule: _handleConfirmOnSchedule,
                        onSaveFollowUp: _handleSaveFollowUp,
                      ),
                    ],
                  ],
                )
              : Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(child: mainColumn),
                    if (currentSelected != null) ...[
                      const SizedBox(width: 16),
                      SizedBox(
                        width: drawerWidth,
                        child: SlidingTelemetryDrawer(
                          shipment: currentSelected,
                          onClose: () => setState(() => _selectedShipment = null),
                          onConfirmOnSchedule: _handleConfirmOnSchedule,
                          onSaveFollowUp: _handleSaveFollowUp,
                        ),
                      ),
                    ],
                  ],
                ),
        );
      },
    );
  }

  Widget _buildSearchBar(bool isArabic) {
    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 16, vertical: 8),
      decoration: AppTheme.cardDecorationOf(context),
      child: CustomTextField(
        controller: _searchCtrl,
        label: isArabic
            ? 'البحث بكود الشحنة، رقم البوليسة، الخط الملاحي، السفينة، أو المشروع...'
            : 'Search by shipment code, B/L, shipping line, vessel, or project...',
        icon: Icons.search,
        suffixIcon: _searchCtrl.text.isNotEmpty
            ? IconButton(
                icon: const Icon(Icons.clear, size: 18),
                onPressed: () {
                  _searchCtrl.clear();
                  setState(() {});
                },
              )
            : null,
      ),
    );
  }
}
