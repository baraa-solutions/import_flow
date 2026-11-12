import 'package:flutter/material.dart';

import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/app_date_picker_field.dart';
import '../../../core/widgets/app_dialog_layout.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/custom_text_field.dart';
import '../../../core/widgets/searchable_dropdown_field.dart';
import '../models/vessel_tracking_model.dart';
import 'leg_follow_up_editor.dart';

class _LocationStatusOption {
  final String value;
  final String arabicLabel;
  final String englishLabel;
  final IconData icon;

  const _LocationStatusOption({
    required this.value,
    required this.arabicLabel,
    required this.englishLabel,
    required this.icon,
  });
}

const List<_LocationStatusOption> _locationStatusOptions = [
  _LocationStatusOption(
    value: 'غادرت ميناء المنشأ',
    arabicLabel: 'غادرت ميناء المنشأ',
    englishLabel: 'Departed Origin Port',
    icon: Icons.directions_boat,
  ),
  _LocationStatusOption(
    value: 'ترانزيت في ميناء وسيط',
    arabicLabel: 'ترانزيت في ميناء وسيط',
    englishLabel: 'In Transit at Intermediate Port',
    icon: Icons.swap_horiz,
  ),
  _LocationStatusOption(
    value: 'في المياه الإقليمية',
    arabicLabel: 'في المياه الإقليمية',
    englishLabel: 'In Territorial Waters',
    icon: Icons.waves,
  ),
  _LocationStatusOption(
    value: 'في منطقة الغاطس',
    arabicLabel: 'في منطقة الغاطس',
    englishLabel: 'In Anchorage Area',
    icon: Icons.anchor,
  ),
  _LocationStatusOption(
    value: 'رست على الرصيف بالميناء المصري',
    arabicLabel: 'رست على الرصيف بالميناء المصري',
    englishLabel: 'Berthed at Egyptian Terminal',
    icon: Icons.location_on,
  ),
];

/// ⏱️ 72-Hour Periodic Follow-up Dialog — ImportFlow ERP
///
/// Records periodic shipment telemetry checks, multi-leg ATD/ATA confirmation,
/// delay variances, handling terminal, and updated cascaded POD ETA estimates.
class RecordFollowUpDialog extends StatefulWidget {
  final ShipmentTrackingModel shipment;
  final Future<void> Function({
    required int importFileId,
    required String currentLocationStatus,
    String? handlingFacility,
    String? latestMove,
    DateTime? updatedPodEta,
    String? notes,
    List<TransshipmentLegModel>? updatedLegs,
  }) onSave;

  const RecordFollowUpDialog({
    super.key,
    required this.shipment,
    required this.onSave,
  });

  static Future<bool?> show(
    BuildContext context, {
    required ShipmentTrackingModel shipment,
    required Future<void> Function({
      required int importFileId,
      required String currentLocationStatus,
      String? handlingFacility,
      String? latestMove,
      DateTime? updatedPodEta,
      String? notes,
      List<TransshipmentLegModel>? updatedLegs,
    }) onSave,
  }) {
    return showDialog<bool>(
      context: context,
      barrierDismissible: false,
      builder: (ctx) => RecordFollowUpDialog(
        shipment: shipment,
        onSave: onSave,
      ),
    );
  }

  @override
  State<RecordFollowUpDialog> createState() => _RecordFollowUpDialogState();
}

class _RecordFollowUpDialogState extends State<RecordFollowUpDialog> {
  final _formKey = GlobalKey<FormState>();
  late String _selectedStatus;
  late final TextEditingController _facilityCtrl;
  late final TextEditingController _latestMoveCtrl;
  late final TextEditingController _notesCtrl;
  DateTime? _updatedPodEta;
  late List<TransshipmentLegModel> _legs;
  bool _isSaving = false;

  @override
  void initState() {
    super.initState();
    final current = widget.shipment.effectiveLocationStatus;
    final match = _locationStatusOptions.any((opt) => opt.value == current);
    _selectedStatus = match ? current : _locationStatusOptions.first.value;

    _facilityCtrl = TextEditingController(text: widget.shipment.handlingFacility ?? '');
    _latestMoveCtrl = TextEditingController(text: widget.shipment.latestMove ?? '');
    _notesCtrl = TextEditingController(text: widget.shipment.notes ?? '');
    _updatedPodEta = widget.shipment.effectivePodEta;
    _legs = widget.shipment.legs.isNotEmpty
        ? List.of(widget.shipment.legs)
        : TransshipmentLegModel.sampleMultiLegRoute();
  }

  @override
  void dispose() {
    _facilityCtrl.dispose();
    _latestMoveCtrl.dispose();
    _notesCtrl.dispose();
    super.dispose();
  }

  Future<void> _handleSubmit() async {
    if (!_formKey.currentState!.validate()) return;

    setState(() => _isSaving = true);
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';

    try {
      await widget.onSave(
        importFileId: widget.shipment.importFileId,
        currentLocationStatus: _selectedStatus,
        handlingFacility: _facilityCtrl.text.trim(),
        latestMove: _latestMoveCtrl.text.trim(),
        updatedPodEta: _updatedPodEta,
        notes: _notesCtrl.text.trim(),
        updatedLegs: _legs,
      );

      if (mounted) {
        Navigator.of(context).pop(true);
        AppTheme.snackBar(
          context,
          isArabic
              ? 'تم تسجيل تحديث المتابعة الدورية وتحديث مراحل الترانزيت بنجاح'
              : 'Periodic follow-up check & multi-leg sync recorded successfully',
          severity: AppSeverity.success,
        );
      }
    } catch (e) {
      if (mounted) {
        AppTheme.snackBar(
          context,
          isArabic
              ? 'حدث خطأ أثناء حفظ التحديث الدوري: $e'
              : 'Failed to record periodic follow-up: $e',
          severity: AppSeverity.danger,
        );
      }
    } finally {
      if (mounted) setState(() => _isSaving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';
    final s = widget.shipment;

    return SelectionArea(
      child: AppDialogLayout(
        title: isArabic ? 'تسجيل متابعة دورية للشحنة' : 'Record 72-Hour Periodic Follow-up',
        subtitle: '${s.effectiveShipmentCode} — ${s.effectiveBlNumber}',
        icon: Icons.history_toggle_off_outlined,
        iconColor: AppTheme.cobalt,
        maxWidth: 680,
        actions: [
          AppButton(
            label: isArabic ? 'إلغاء' : 'Cancel',
            variant: AppButtonVariant.secondary,
            size: AppButtonSize.medium,
            onPressed: _isSaving ? null : () => Navigator.of(context).pop(false),
          ),
          const SizedBox(width: 8),
          AppButton(
            label: isArabic ? 'حفظ التحديث الدوري' : 'Save Follow-up',
            icon: Icons.check,
            variant: AppButtonVariant.success,
            size: AppButtonSize.medium,
            isLoading: _isSaving,
            onPressed: _isSaving ? null : _handleSubmit,
          ),
        ],
        child: Form(
          key: _formKey,
          child: SingleChildScrollView(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Container(
                  padding: const EdgeInsetsDirectional.all(12),
                  decoration: BoxDecoration(
                    color: AppTheme.surfaceAltOf(context),
                    borderRadius: BorderRadius.circular(8),
                    border: Border.all(color: AppTheme.borderOf(context)),
                  ),
                  child: Row(
                    children: [
                      const Icon(Icons.info_outline, color: AppTheme.cobalt, size: 18),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Text(
                          isArabic
                              ? 'إلزامية التدقيق الدوري كل 72 ساعة لضمان استقرار مواعيد الوصول وسلاسل التوريد'
                              : 'Mandatory 72-hour periodic SLA verification to guarantee supply chain stability',
                          style: TextStyle(
                            fontSize: 12,
                            color: AppTheme.textSecondaryOf(context),
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 16),
                SearchableDropdownField<String>(
                  value: _selectedStatus,
                  labelText: isArabic ? 'موقع الشحنة الحالي' : 'Current Location Status',
                  isRequired: true,
                  items: _locationStatusOptions
                      .map((opt) => SearchableDropdownItem<String>(
                            value: opt.value,
                            label: isArabic ? opt.arabicLabel : opt.englishLabel,
                            icon: opt.icon,
                          ))
                      .toList(),
                  onChanged: (val) {
                    if (val != null) {
                      setState(() => _selectedStatus = val);
                    }
                  },
                ),
                const SizedBox(height: 14),
                CustomTextField(
                  controller: _facilityCtrl,
                  label: isArabic ? 'اسم المحطة أو الرصيف' : 'Handling Facility / Terminal Name',
                  hint: isArabic ? 'مثال: محطة تحيا مصر / محطة الدخيلة' : 'e.g. Tahya Misr Terminal',
                  icon: Icons.domain_outlined,
                ),
                const SizedBox(height: 14),
                CustomTextField(
                  controller: _latestMoveCtrl,
                  label: isArabic ? 'آخر تحرك مسجل' : 'Latest Registered Movement',
                  hint: isArabic
                      ? 'مثال: تفريغ ترانزيت في ميناء بيرايوس'
                      : 'e.g. Discharged at Piraeus transshipment hub',
                  icon: Icons.near_me_outlined,
                ),
                const SizedBox(height: 16),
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
                      _updatedPodEta = maxDelay > 0
                          ? baseline.add(Duration(days: maxDelay))
                          : baseline;
                    });
                  },
                ),
                const SizedBox(height: 14),
                AppDatePickerField(
                  label: isArabic
                      ? 'تاريخ وصول الميناء المتوقع المحدث (Final POD ETA)'
                      : 'Updated POD ETA Date',
                  value: _updatedPodEta,
                  isRequired: true,
                  onChanged: (date) {
                    setState(() => _updatedPodEta = date);
                  },
                ),
                const SizedBox(height: 14),
                CustomTextField(
                  controller: _notesCtrl,
                  label: isArabic ? 'ملاحظات وتفاصيل إضافية' : 'Follow-up Remarks & Notes',
                  hint: isArabic
                      ? 'أي تفاصيل تشغيلية أو توجيهات خاصة بالخط الملاحي...'
                      : 'Any operational remarks or carrier updates...',
                  maxLines: 3,
                  icon: Icons.notes_outlined,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
