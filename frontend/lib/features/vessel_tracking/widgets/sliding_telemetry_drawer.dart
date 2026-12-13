import 'package:flutter/material.dart';

import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/app_date_picker_field.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../../../core/widgets/custom_text_field.dart';
import '../../../core/widgets/searchable_dropdown_field.dart';
import '../models/vessel_tracking_model.dart';
import '../services/carrier_deep_link_resolver.dart';
import 'leg_follow_up_editor.dart';
import 'route_type_badge.dart';
import 'site_delivery_formula_box.dart';

const List<(String, String, String, IconData)> _statusOptions = [
  ('غادرت ميناء المنشأ', 'غادرت ميناء المنشأ', 'Departed Origin Port', Icons.directions_boat),
  ('ترانزيت في ميناء وسيط', 'ترانزيت في ميناء وسيط', 'In Transit at Intermediate Port', Icons.swap_horiz),
  ('في المياه الإقليمية', 'في المياه الإقليمية', 'In Territorial Waters', Icons.waves),
  ('في منطقة الغاطس', 'في منطقة الغاطس', 'In Anchorage Area', Icons.anchor),
  ('رست على الرصيف بالميناء المصري', 'رست على الرصيف بالميناء المصري', 'Berthed at Egyptian Terminal', Icons.location_on),
];

/// 🚢 Unified Tracking SLA Cockpit — Sliding Telemetry Drawer (460px desktop)
class SlidingTelemetryDrawer extends StatefulWidget {
  final ShipmentTrackingModel shipment;
  final VoidCallback onClose;
  final Future<void> Function(int importFileId) onConfirmOnSchedule;
  final Future<void> Function({
    required int importFileId,
    required String currentLocationStatus,
    String? handlingFacility,
    String? latestMove,
    DateTime? updatedPodEta,
    String? notes,
    List<TransshipmentLegModel>? updatedLegs,
  }) onSaveFollowUp;

  const SlidingTelemetryDrawer({
    super.key,
    required this.shipment,
    required this.onClose,
    required this.onConfirmOnSchedule,
    required this.onSaveFollowUp,
  });

  @override
  State<SlidingTelemetryDrawer> createState() => _SlidingTelemetryDrawerState();
}

class _SlidingTelemetryDrawerState extends State<SlidingTelemetryDrawer> {
  final _formKey = GlobalKey<FormState>();
  late String _selectedStatus;
  late TextEditingController _facilityCtrl;
  late TextEditingController _latestMoveCtrl;
  late TextEditingController _notesCtrl;
  DateTime? _updatedPodEta;
  late List<TransshipmentLegModel> _legs;
  bool _isConfirming = false;
  bool _isSaving = false;

  @override
  void initState() {
    super.initState();
    _initFromShipment(widget.shipment);
  }

  @override
  void didUpdateWidget(SlidingTelemetryDrawer oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.shipment.importFileId != widget.shipment.importFileId) {
      _disposeControllers();
      _initFromShipment(widget.shipment);
    }
  }

  void _initFromShipment(ShipmentTrackingModel s) {
    final cur = s.effectiveLocationStatus;
    _selectedStatus = _statusOptions.any((opt) => opt.$1 == cur) ? cur : _statusOptions.first.$1;
    _facilityCtrl = TextEditingController(text: s.handlingFacility ?? '');
    _latestMoveCtrl = TextEditingController(text: s.latestMove ?? '');
    _notesCtrl = TextEditingController(text: s.notes ?? '');
    _updatedPodEta = s.effectivePodEta;
    _legs = s.legs.isNotEmpty ? List.of(s.legs) : TransshipmentLegModel.sampleMultiLegRoute();
  }

  void _disposeControllers() {
    _facilityCtrl.dispose();
    _latestMoveCtrl.dispose();
    _notesCtrl.dispose();
  }

  @override
  void dispose() {
    _disposeControllers();
    super.dispose();
  }

  int get _calculatedDelayDays {
    int maxDelay = 0;
    for (final l in _legs) {
      if (l.delayDays > maxDelay) maxDelay = l.delayDays;
    }
    if (maxDelay > 0) return maxDelay;
    if (_updatedPodEta != null) {
      final diff = _updatedPodEta!.difference(widget.shipment.effectiveBaselinePodEta).inDays;
      if (diff > 0) return diff;
    }
    return widget.shipment.totalDelayDays;
  }

  Future<void> _handleQuickConfirm() async {
    setState(() => _isConfirming = true);
    try {
      await widget.onConfirmOnSchedule(widget.shipment.importFileId);
    } finally {
      if (mounted) setState(() => _isConfirming = false);
    }
  }

  Future<void> _handleSaveDetailed() async {
    if (!_formKey.currentState!.validate()) return;
    setState(() => _isSaving = true);
    try {
      await widget.onSaveFollowUp(
        importFileId: widget.shipment.importFileId,
        currentLocationStatus: _selectedStatus,
        handlingFacility: _facilityCtrl.text.trim(),
        latestMove: _latestMoveCtrl.text.trim(),
        updatedPodEta: _updatedPodEta,
        notes: _notesCtrl.text.trim(),
        updatedLegs: _legs,
      );
    } finally {
      if (mounted) setState(() => _isSaving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';
    final s = widget.shipment;
    final totalDelay = _calculatedDelayDays;

    return SelectionArea(
      child: Container(
        decoration: AppTheme.cardDecorationOf(context),
        padding: const EdgeInsetsDirectional.all(16),
        child: Form(
          key: _formKey,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              _buildHeader(context, s, isArabic),
              const SizedBox(height: 12),
              AppButton(
                label: isArabic ? 'تأكيد الالتزام بالموعد' : 'Confirm On-Schedule',
                icon: Icons.check_circle_outline,
                variant: AppButtonVariant.success,
                size: AppButtonSize.medium,
                isLoading: _isConfirming,
                onPressed: (_isConfirming || _isSaving) ? null : _handleQuickConfirm,
              ),
              const SizedBox(height: 12),
              SearchableDropdownField<String>(
                value: _selectedStatus,
                labelText: isArabic ? 'موقع الشحنة الحالي' : 'Current Location Status',
                isRequired: true,
                items: _statusOptions
                    .map((opt) => SearchableDropdownItem<String>(
                          value: opt.$1,
                          label: isArabic ? opt.$2 : opt.$3,
                          icon: opt.$4,
                        ))
                    .toList(),
                onChanged: (val) => val != null ? setState(() => _selectedStatus = val) : null,
              ),
              const SizedBox(height: 10),
              CustomTextField(
                controller: _facilityCtrl,
                label: isArabic ? 'اسم المحطة أو الرصيف' : 'Handling Facility or Terminal',
                hint: isArabic ? 'مثال: محطة تحيا مصر بالدخيلة' : 'e.g. Tahya Misr Terminal',
                icon: Icons.domain_outlined,
              ),
              const SizedBox(height: 10),
              CustomTextField(
                controller: _latestMoveCtrl,
                label: isArabic ? 'آخر تحرك مسجل' : 'Latest Movement',
                hint: isArabic ? 'مثال: تفريغ ترانزيت في ميناء بيرايوس' : 'e.g. Discharged at Piraeus',
                icon: Icons.near_me_outlined,
              ),
              const SizedBox(height: 12),
              LegFollowUpEditor(
                initialLegs: _legs,
                onLegsChanged: (updated) {
                  _legs = updated;
                  int maxDelay = 0;
                  for (final l in _legs) {
                    if (l.delayDays > maxDelay) maxDelay = l.delayDays;
                  }
                  final baseline = widget.shipment.effectiveBaselinePodEta;
                  setState(() {
                    _updatedPodEta = maxDelay > 0 ? baseline.add(Duration(days: maxDelay)) : baseline;
                  });
                },
              ),
              const SizedBox(height: 10),
              AppDatePickerField(
                label: isArabic ? 'تاريخ وصول الميناء المتوقع المحدث' : 'Updated POD ETA Date',
                value: _updatedPodEta,
                isRequired: true,
                onChanged: (date) => setState(() => _updatedPodEta = date),
              ),
              const SizedBox(height: 12),
              SiteDeliveryFormulaBox(
                effectiveEta: _updatedPodEta ?? s.effectiveBaselinePodEta,
                baselineEta: s.effectiveBaselinePodEta,
                totalDelayDays: totalDelay,
                rippleReason: totalDelay > 0
                    ? (isArabic ? 'تأخر مراحل الترانزيت أدى لترحيل موعد التوريد' : 'Transshipment delay cascading to site arrival')
                    : null,
              ),
              const SizedBox(height: 10),
              CustomTextField(
                controller: _notesCtrl,
                label: isArabic ? 'ملاحظات وتفاصيل إضافية' : 'Follow-up Remarks & Notes',
                hint: isArabic ? 'أي تفاصيل تشغيلية أو توجيهات...' : 'Operational remarks...',
                maxLines: 2,
                icon: Icons.notes_outlined,
              ),
              const SizedBox(height: 12),
              AppButton(
                label: isArabic ? 'حفظ التحديث التفصيلي' : 'Save Detailed Follow-up',
                icon: Icons.save_outlined,
                variant: AppButtonVariant.primary,
                size: AppButtonSize.medium,
                isLoading: _isSaving,
                onPressed: (_isSaving || _isConfirming) ? null : _handleSaveDetailed,
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildHeader(BuildContext context, ShipmentTrackingModel s, bool isArabic) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Row(
              children: [
                const Icon(Icons.tune_outlined, color: AppTheme.cobalt, size: 20),
                const SizedBox(width: 8),
                Text(
                  isArabic ? 'لوحة تدقيق ومتابعة الشحنة' : 'Shipment Telemetry Cockpit',
                  style: TextStyle(fontSize: 14, fontWeight: FontWeight.bold, color: AppTheme.textPrimaryOf(context)),
                ),
              ],
            ),
            IconButton(
              icon: const Icon(Icons.close, size: 18),
              tooltip: isArabic ? 'إغلاق' : 'Close',
              color: AppTheme.textSecondaryOf(context),
              onPressed: widget.onClose,
            ),
          ],
        ),
        const SizedBox(height: 6),
        Container(
          padding: const EdgeInsetsDirectional.all(10),
          decoration: BoxDecoration(
            color: AppTheme.surfaceAltOf(context),
            borderRadius: BorderRadius.circular(AppTheme.radiusSm),
            border: Border.all(color: AppTheme.borderOf(context)),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Wrap(
                alignment: WrapAlignment.spaceBetween,
                crossAxisAlignment: WrapCrossAlignment.center,
                spacing: 8,
                runSpacing: 4,
                children: [
                  Directionality(
                    textDirection: TextDirection.ltr,
                    child: Text(s.effectiveShipmentCode, style: const TextStyle(fontSize: 13, fontWeight: FontWeight.bold, color: AppTheme.cobalt)),
                  ),
                  RouteTypeBadge(
                    isDirectRoute: s.isDirectRoute,
                    transshipmentCount: s.transshipmentCount,
                    hubNames: s.transshipmentHubNames,
                    isCompact: true,
                  ),
                ],
              ),
              const SizedBox(height: 6),
              Wrap(
                alignment: WrapAlignment.spaceBetween,
                crossAxisAlignment: WrapCrossAlignment.center,
                spacing: 8,
                runSpacing: 4,
                children: [
                  Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Text(isArabic ? 'بوليسة: ' : 'B/L: ', style: TextStyle(fontSize: 11, color: AppTheme.textSecondaryOf(context))),
                      Directionality(
                        textDirection: TextDirection.ltr,
                        child: Text(s.effectiveBlNumber, style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, fontFamily: 'monospace', color: AppTheme.textPrimaryOf(context))),
                      ),
                      const SizedBox(width: 4),
                      InkWell(
                        onTap: () => CopyHelper.copy(context, s.effectiveBlNumber),
                        child: Icon(Icons.copy, size: 12, color: AppTheme.textSecondaryOf(context)),
                      ),
                    ],
                  ),
                  if (s.shippingLineName != null && s.shippingLineName!.isNotEmpty)
                    Text(s.shippingLineName!, style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: AppTheme.textSecondaryOf(context))),
                ],
              ),
              const SizedBox(height: 8),
              Wrap(
                spacing: 8,
                runSpacing: 6,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  Container(
                    padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 3),
                    decoration: BoxDecoration(
                      color: (s.isLiveTracking ? AppTheme.emerald : AppTheme.orange).withValues(alpha: 0.14),
                      borderRadius: BorderRadius.circular(20),
                    ),
                    child: Text(
                      s.isLiveTracking
                          ? (isArabic ? 'مصدر حي (LIVE)' : 'LIVE Source')
                          : (isArabic ? 'مصدر تجريبي (MOCK)' : 'MOCK Source'),
                      style: TextStyle(
                        fontSize: 11,
                        fontWeight: FontWeight.bold,
                        color: s.isLiveTracking ? AppTheme.emerald : AppTheme.orange,
                      ),
                    ),
                  ),
                  Text(
                    '${isArabic ? "المزامنة" : "Sync"}: ${s.lastSyncStatus}',
                    style: TextStyle(
                      fontSize: 11,
                      color: (s.syncError != null && s.syncError!.isNotEmpty)
                          ? AppTheme.crimson
                          : AppTheme.textSecondaryOf(context),
                    ),
                  ),
                ],
              ),
              if (s.syncError != null && s.syncError!.isNotEmpty) ...[
                const SizedBox(height: 4),
                Text(
                  s.syncError!,
                  style: const TextStyle(fontSize: 11, color: AppTheme.crimson),
                ),
              ],
              const SizedBox(height: 8),
              AppButton(
                label: isArabic ? 'تتبع الخط الملاحي' : 'Carrier Portal',
                icon: Icons.open_in_new,
                variant: AppButtonVariant.outline,
                size: AppButtonSize.small,
                onPressed: () => CarrierDeepLinkResolver.openCarrierPortal(context, s.shippingLineName ?? '', s.effectiveBlNumber),
              ),
            ],
          ),
        ),
      ],
    );
  }
}
