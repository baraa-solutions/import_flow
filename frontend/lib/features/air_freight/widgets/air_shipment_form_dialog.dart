import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/localization/locale_provider.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../../import_files/providers/import_files_provider.dart';
import '../models/air_shipment_model.dart';
import '../providers/air_freight_provider.dart';

class AirShipmentFormDialog extends ConsumerStatefulWidget {
  final AirShipmentRecordModel? existing;

  const AirShipmentFormDialog({super.key, this.existing});

  /// Builds the air-freight create/update API payload without early client rounding.
  ///
  /// Full-precision numeric values are preserved so the backend owns final rounding.
  static Map<String, dynamic> buildPayload({
    required int importFileId,
    required String masterAwb,
    required String houseAwb,
    required String airlineName,
    required String flightNumber,
    required String originAirport,
    required String destinationAirport,
    required double actualWeightKg,
    required double chargeableWeightKg,
    required double ratePerKg,
    required String currency,
    required String status,
    required String notes,
  }) {
    final trimmedMawb = masterAwb.trim();
    final trimmedHawb = houseAwb.trim();
    final trimmedAirline = airlineName.trim();
    final trimmedFlight = flightNumber.trim();
    final trimmedOrigin = originAirport.trim();
    final trimmedDest = destinationAirport.trim();
    final trimmedNotes = notes.trim();
    return {
      'import_file_id': importFileId,
      'master_awb': trimmedMawb.isEmpty ? null : trimmedMawb,
      'house_awb': trimmedHawb.isEmpty ? null : trimmedHawb,
      'airline_name': trimmedAirline.isEmpty ? null : trimmedAirline,
      'flight_number': trimmedFlight.isEmpty ? null : trimmedFlight,
      'origin_airport': trimmedOrigin.isEmpty ? null : trimmedOrigin,
      'destination_airport': trimmedDest.isEmpty ? null : trimmedDest,
      'actual_weight_kg': actualWeightKg,
      'chargeable_weight_kg': chargeableWeightKg,
      'rate_per_kg': ratePerKg,
      'freight_total_amount': chargeableWeightKg * ratePerKg,
      'currency': currency,
      'status': status,
      'notes': trimmedNotes.isEmpty ? null : trimmedNotes,
    };
  }

  static Future<void> show(
    BuildContext context, {
    AirShipmentRecordModel? existing,
  }) {
    return showDialog(
      context: context,
      barrierDismissible: false,
      builder: (_) => AirShipmentFormDialog(existing: existing),
    );
  }

  @override
  ConsumerState<AirShipmentFormDialog> createState() => _AirShipmentFormDialogState();
}

class _AirShipmentFormDialogState extends ConsumerState<AirShipmentFormDialog> {
  final _formKey = GlobalKey<FormState>();
  int? _importFileId;
  String _status = 'DRAFT';
  String _currency = 'USD';
  bool _isSaving = false;

  late final TextEditingController _mawbCtrl;
  late final TextEditingController _hawbCtrl;
  late final TextEditingController _airlineCtrl;
  late final TextEditingController _flightCtrl;
  late final TextEditingController _originCtrl;
  late final TextEditingController _destCtrl;
  late final TextEditingController _actualWtCtrl;
  late final TextEditingController _chargeWtCtrl;
  late final TextEditingController _ratePerKgCtrl;
  late final TextEditingController _notesCtrl;

  @override
  void initState() {
    super.initState();
    final e = widget.existing;
    _importFileId = e?.importFileId;
    _status = e?.status ?? 'DRAFT';
    _currency = e?.currency ?? 'USD';
    _mawbCtrl = TextEditingController(text: e?.masterAwb ?? '');
    _hawbCtrl = TextEditingController(text: e?.houseAwb ?? '');
    _airlineCtrl = TextEditingController(text: e?.airlineName ?? '');
    _flightCtrl = TextEditingController(text: e?.flightNumber ?? '');
    _originCtrl = TextEditingController(text: e?.originAirport ?? '');
    _destCtrl = TextEditingController(text: e?.destinationAirport ?? 'CAI');
    _actualWtCtrl = TextEditingController(
      text: (e != null && e.actualWeightKg > 0) ? e.actualWeightKg.toString() : '',
    );
    _chargeWtCtrl = TextEditingController(
      text: (e != null && e.chargeableWeightKg > 0) ? e.chargeableWeightKg.toString() : '',
    );
    _ratePerKgCtrl = TextEditingController(
      text: (e != null && e.ratePerKg > 0) ? e.ratePerKg.toString() : '',
    );
    _notesCtrl = TextEditingController(text: e?.notes ?? '');
  }

  @override
  void dispose() {
    _mawbCtrl.dispose();
    _hawbCtrl.dispose();
    _airlineCtrl.dispose();
    _flightCtrl.dispose();
    _originCtrl.dispose();
    _destCtrl.dispose();
    _actualWtCtrl.dispose();
    _chargeWtCtrl.dispose();
    _ratePerKgCtrl.dispose();
    _notesCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate() || _importFileId == null) return;
    setState(() => _isSaving = true);
    try {
      final chargeWt = double.tryParse(_chargeWtCtrl.text.trim()) ?? 0.0;
      final rate = double.tryParse(_ratePerKgCtrl.text.trim()) ?? 0.0;
      final payload = AirShipmentFormDialog.buildPayload(
        importFileId: _importFileId!,
        masterAwb: _mawbCtrl.text,
        houseAwb: _hawbCtrl.text,
        airlineName: _airlineCtrl.text,
        flightNumber: _flightCtrl.text,
        originAirport: _originCtrl.text,
        destinationAirport: _destCtrl.text,
        actualWeightKg: double.tryParse(_actualWtCtrl.text.trim()) ?? 0.0,
        chargeableWeightKg: chargeWt,
        ratePerKg: rate,
        currency: _currency,
        status: _status,
        notes: _notesCtrl.text,
      );
      final actions = ref.read(airFreightActionsProvider);
      if (widget.existing == null) {
        await actions.createRecord(payload);
      } else {
        await actions.updateRecord(widget.existing!.recordId, payload);
      }
      if (mounted) Navigator.of(context).pop();
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(
            context,
            ApiErrorText.of(context.l10n, e),
            severity: AppSeverity.danger,
          ),
        );
      }
    } finally {
      if (mounted) setState(() => _isSaving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final isAr = ref.watch(localeProvider).languageCode == 'ar';
    final files = ref.watch(importFilesProvider).valueOrNull ?? [];
    final fileItems = files
        .map(
          (f) => SearchableDropdownItem<int>(
            value: f.importFileId,
            label: f.importFileCode,
            subtitle: f.supplierName,
          ),
        )
        .toList();

    final statusItems = ['DRAFT', 'BOOKED', 'IN_TRANSIT', 'ARRIVED', 'RELEASED', 'DELIVERED']
        .map((s) => SearchableDropdownItem<String>(value: s, label: s))
        .toList();

    return SelectionArea(
      child: AlertDialog(
        title: Text(
          widget.existing == null
              ? (isAr ? 'تسجيل شحنة جوية جديدة' : 'New Air Freight Record')
              : (isAr ? 'تعديل سجل الشحن الجوي' : 'Edit Air Freight Record'),
        ),
        content: SizedBox(
          width: 640,
          child: Form(
            key: _formKey,
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  SearchableDropdownField<int>(
                    value: _importFileId,
                    items: fileItems,
                    isRequired: true,
                    labelText: isAr ? 'ملف الاستيراد' : 'Import File',
                    onChanged: (v) => setState(() => _importFileId = v),
                    validator: (v) => v == null ? (isAr ? 'مطلوب' : 'Required') : null,
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Expanded(
                        child: CustomTextField(
                          controller: _mawbCtrl,
                          label: isAr ? 'رقم البوليصة الرئيسية MAWB' : 'Master AWB',
                          textDirection: TextDirection.ltr,
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: CustomTextField(
                          controller: _hawbCtrl,
                          label: isAr ? 'رقم البوليصة الفرعية HAWB' : 'House AWB',
                          textDirection: TextDirection.ltr,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Expanded(
                        child: CustomTextField(
                          controller: _airlineCtrl,
                          label: isAr ? 'شركة الطيران' : 'Airline',
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: CustomTextField(
                          controller: _flightCtrl,
                          label: isAr ? 'رقم الرحلة' : 'Flight Number',
                          textDirection: TextDirection.ltr,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Expanded(
                        child: CustomTextField(
                          controller: _originCtrl,
                          label: isAr ? 'مطار المغادرة' : 'Origin Airport',
                          textDirection: TextDirection.ltr,
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: CustomTextField(
                          controller: _destCtrl,
                          label: isAr ? 'مطار الوصول' : 'Destination Airport',
                          textDirection: TextDirection.ltr,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Expanded(
                        child: CustomTextField(
                          controller: _actualWtCtrl,
                          label: isAr ? 'الوزن الفعلي كجم' : 'Actual Weight KG',
                          keyboardType: TextInputType.number,
                          textDirection: TextDirection.ltr,
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: CustomTextField(
                          controller: _chargeWtCtrl,
                          label: isAr ? 'الوزن المحاسبي كجم' : 'Chargeable Weight KG',
                          keyboardType: TextInputType.number,
                          textDirection: TextDirection.ltr,
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: CustomTextField(
                          controller: _ratePerKgCtrl,
                          label: isAr ? 'سعر الكيلو' : 'Rate per KG',
                          keyboardType: TextInputType.number,
                          textDirection: TextDirection.ltr,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  SearchableDropdownField<String>(
                    value: _status,
                    items: statusItems,
                    labelText: isAr ? 'الحالة' : 'Status',
                    onChanged: (v) => setState(() => _status = v ?? 'DRAFT'),
                  ),
                  const SizedBox(height: 12),
                  CustomTextField(
                    controller: _notesCtrl,
                    label: isAr ? 'ملاحظات' : 'Notes',
                    maxLines: 2,
                  ),
                ],
              ),
            ),
          ),
        ),
        actions: [
          AppButton(
            label: isAr ? 'إلغاء' : 'Cancel',
            variant: AppButtonVariant.outline,
            onPressed: _isSaving ? null : () => Navigator.of(context).pop(),
          ),
          AppButton(
            label: isAr ? 'حفظ' : 'Save',
            variant: AppButtonVariant.primary,
            isLoading: _isSaving,
            onPressed: _submit,
          ),
        ],
      ),
    );
  }
}
