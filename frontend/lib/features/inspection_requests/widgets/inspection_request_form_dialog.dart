import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/searchable_dropdown_field.dart';
import '../models/inspection_request_model.dart';
import '../providers/inspection_requests_provider.dart';
import 'inspection_contact_fields.dart';
import 'inspection_override_card.dart';

class InspectionRequestFormDialog extends ConsumerStatefulWidget {
  final int importFileId;
  final InspectionRequestModel? existingRequest;

  const InspectionRequestFormDialog({
    super.key,
    required this.importFileId,
    this.existingRequest,
  });

  static Future<void> show(BuildContext context, {required int importFileId, InspectionRequestModel? existingRequest}) {
    return showDialog<void>(
      context: context,
      barrierDismissible: false,
      builder: (ctx) => InspectionRequestFormDialog(
        importFileId: importFileId,
        existingRequest: existingRequest,
      ),
    );
  }

  @override
  ConsumerState<InspectionRequestFormDialog> createState() => _InspectionRequestFormDialogState();
}

class _InspectionRequestFormDialogState extends ConsumerState<InspectionRequestFormDialog> {
  final _formKey = GlobalKey<FormState>();
  int? _selectedProviderId;
  String _certType = 'COC';
  bool _isOverridden = false;
  late final TextEditingController _overrideReasonCtrl;
  late final TextEditingController _productSummaryCtrl;
  late final TextEditingController _hsCodeCtrl;
  late final TextEditingController _standardCtrl;
  late final TextEditingController _factoryNameCtrl;
  late final TextEditingController _factoryCountryCtrl;
  late final TextEditingController _locationCtrl;
  late final TextEditingController _reqDateCtrl;
  late final TextEditingController _cargoReadyCtrl;
  late final TextEditingController _loadingDateCtrl;
  late final TextEditingController _contactNameCtrl;
  late final TextEditingController _contactPhoneCtrl;
  late final TextEditingController _contactEmailCtrl;
  late final TextEditingController _notesCtrl;
  bool _isInitialized = false;
  bool _isSubmitting = false;

  @override
  void initState() {
    super.initState();
    final req = widget.existingRequest;
    _overrideReasonCtrl = TextEditingController(text: req?.overrideReason ?? '');
    _productSummaryCtrl = TextEditingController(text: req?.productSummary ?? '');
    _hsCodeCtrl = TextEditingController(text: req?.hsCode ?? '');
    _standardCtrl = TextEditingController(text: req?.standardSpecification ?? '');
    _factoryNameCtrl = TextEditingController(text: req?.factoryName ?? '');
    _factoryCountryCtrl = TextEditingController(text: req?.factoryCountry ?? '');
    _locationCtrl = TextEditingController(text: req?.inspectionLocation ?? '');
    _reqDateCtrl = TextEditingController(text: req?.requestedInspectionDate ?? '');
    _cargoReadyCtrl = TextEditingController(text: req?.cargoReadyDate ?? '');
    _loadingDateCtrl = TextEditingController(text: req?.expectedLoadingDate ?? '');
    _contactNameCtrl = TextEditingController(text: req?.contactPersonName ?? '');
    _contactPhoneCtrl = TextEditingController(text: req?.contactPersonPhone ?? '');
    _contactEmailCtrl = TextEditingController(text: req?.contactPersonEmail ?? '');
    _notesCtrl = TextEditingController(text: req?.notes ?? '');
    if (req != null) {
      _selectedProviderId = req.inspectionBodyId;
      _certType = req.requestedCertificateType;
      _isOverridden = req.isOverridden;
      _isInitialized = true;
    }
  }

  @override
  void dispose() {
    _overrideReasonCtrl.dispose();
    _productSummaryCtrl.dispose();
    _hsCodeCtrl.dispose();
    _standardCtrl.dispose();
    _factoryNameCtrl.dispose();
    _factoryCountryCtrl.dispose();
    _locationCtrl.dispose();
    _reqDateCtrl.dispose();
    _cargoReadyCtrl.dispose();
    _loadingDateCtrl.dispose();
    _contactNameCtrl.dispose();
    _contactPhoneCtrl.dispose();
    _contactEmailCtrl.dispose();
    _notesCtrl.dispose();
    super.dispose();
  }

  void _applyPrefill(InspectionRequestPrefill prefill) {
    if (_isInitialized) return;
    _isInitialized = true;
    if (_productSummaryCtrl.text.isEmpty && prefill.productSummary != null) {
      _productSummaryCtrl.text = prefill.productSummary!;
    }
    if (_hsCodeCtrl.text.isEmpty && prefill.hsCode != null) {
      _hsCodeCtrl.text = prefill.hsCode!;
    }
    if (_standardCtrl.text.isEmpty && prefill.standardSpecification != null) {
      _standardCtrl.text = prefill.standardSpecification!;
    }
    if (_factoryCountryCtrl.text.isEmpty && prefill.supplierCountry != null) {
      _factoryCountryCtrl.text = prefill.supplierCountry!;
    }
    if (_cargoReadyCtrl.text.isEmpty && prefill.cargoReadyDate != null) {
      _cargoReadyCtrl.text = prefill.cargoReadyDate!;
    }
    if (_loadingDateCtrl.text.isEmpty && prefill.expectedLoadingDate != null) {
      _loadingDateCtrl.text = prefill.expectedLoadingDate!;
    }
    if (_selectedProviderId == null && prefill.accreditedAgencies.isNotEmpty) {
      _selectedProviderId = prefill.accreditedAgencies.first.providerId;
    }
  }

  Future<void> _submit(InspectionRequestPrefill prefill) async {
    if (!_formKey.currentState!.validate()) return;
    if (_selectedProviderId == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('يرجى اختيار جهة الفحص المعتمدة'), backgroundColor: AppTheme.crimson),
      );
      return;
    }

    if (!prefill.inspectionRequiredMandated && !_isOverridden) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('الفحص غير إلزامي لهذه الشحنة. يرجى تفعيل خيار الطلب الطوعي وكتابة التبرير.'),
          backgroundColor: AppTheme.crimson,
        ),
      );
      return;
    }

    setState(() => _isSubmitting = true);
    final payload = <String, dynamic>{
      'import_file_id': widget.importFileId,
      'inspection_body_id': _selectedProviderId,
      'assessment_id': prefill.assessmentId,
      'is_overridden': _isOverridden,
      'override_reason': _isOverridden ? _overrideReasonCtrl.text.trim() : null,
      'po_ids': prefill.poIds,
      'product_summary': _productSummaryCtrl.text.trim().isEmpty ? null : _productSummaryCtrl.text.trim(),
      'hs_code': _hsCodeCtrl.text.trim().isEmpty ? null : _hsCodeCtrl.text.trim(),
      'factory_name': _factoryNameCtrl.text.trim().isEmpty ? null : _factoryNameCtrl.text.trim(),
      'factory_country': _factoryCountryCtrl.text.trim().isEmpty ? null : _factoryCountryCtrl.text.trim(),
      'inspection_location': _locationCtrl.text.trim().isEmpty ? null : _locationCtrl.text.trim(),
      'requested_inspection_date': _reqDateCtrl.text.trim().isEmpty ? null : _reqDateCtrl.text.trim(),
      'cargo_ready_date': _cargoReadyCtrl.text.trim().isEmpty ? null : _cargoReadyCtrl.text.trim(),
      'expected_loading_date': _loadingDateCtrl.text.trim().isEmpty ? null : _loadingDateCtrl.text.trim(),
      'standard_specification': _standardCtrl.text.trim().isEmpty ? null : _standardCtrl.text.trim(),
      'requested_certificate_type': _certType,
      'contact_person_name': _contactNameCtrl.text.trim().isEmpty ? null : _contactNameCtrl.text.trim(),
      'contact_person_phone': _contactPhoneCtrl.text.trim().isEmpty ? null : _contactPhoneCtrl.text.trim(),
      'contact_person_email': _contactEmailCtrl.text.trim().isEmpty ? null : _contactEmailCtrl.text.trim(),
      'notes': _notesCtrl.text.trim().isEmpty ? null : _notesCtrl.text.trim(),
    };

    try {
      if (widget.existingRequest != null) {
        await ref.read(inspectionRequestsProvider.notifier).updateRequest(widget.existingRequest!.requestId, payload);
      } else {
        await ref.read(inspectionRequestsProvider.notifier).createRequest(payload);
      }
      if (mounted) {
        Navigator.of(context).pop();
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('تم حفظ طلب فحص ما قبل الشحن بنجاح'), backgroundColor: AppTheme.emerald),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('خطأ أثناء الحفظ: $e'), backgroundColor: AppTheme.crimson),
        );
      }
    } finally {
      if (mounted) setState(() => _isSubmitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final prefillAsync = ref.watch(inspectionPrefillProvider(widget.importFileId));

    return prefillAsync.when(
      loading: () => const Center(child: CircularProgressIndicator()),
      error: (err, _) => AlertDialog(
        title: const Text('خطأ في تحميل بيانات الشحنة'),
        content: Text(err.toString()),
        actions: [TextButton(onPressed: () => Navigator.of(context).pop(), child: Text(l.close))],
      ),
      data: (prefill) {
        _applyPrefill(prefill);

        final agencyItems = prefill.accreditedAgencies
            .map((a) => SearchableDropdownItem(
                  value: a.providerId,
                  label: '${a.partnerName} (${a.accreditationNumber ?? 'معتمد'})',
                ))
            .toList();

        return AlertDialog(
          title: Row(
            children: [
              const Icon(Icons.assignment_turned_in, color: AppTheme.cobalt),
              const SizedBox(width: 8),
              Text(
                widget.existingRequest != null
                    ? 'تعديل طلب فحص ما قبل الشحن [${widget.existingRequest!.requestCode}]'
                    : 'إنشاء طلب فحص ما قبل الشحن (COC/PSI) - [${prefill.importFileCode}]',
              ),
            ],
          ),
          content: SizedBox(
            width: 750,
            child: Form(
              key: _formKey,
              child: SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    if (!prefill.inspectionRequiredMandated)
                      InspectionOverrideCard(
                        isOverridden: _isOverridden,
                        onOverrideChanged: (v) => setState(() => _isOverridden = v),
                        reasonController: _overrideReasonCtrl,
                      ),
                    Row(
                      children: [
                        Expanded(
                          flex: 2,
                          child: SearchableDropdownField<int>(
                            labelText: 'الشركة الرقابية / جهة الفحص المعتمدة (GOEIC)',
                            value: _selectedProviderId,
                            items: agencyItems,
                            onChanged: (val) => setState(() => _selectedProviderId = val),
                          ),
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: SearchableDropdownField<String>(
                            labelText: 'نوع الشهادة المطلوبة',
                            value: _certType,
                            items: const [
                              SearchableDropdownItem(value: 'COC', label: 'شهادة مطابقة (COC)'),
                              SearchableDropdownItem(value: 'PSI', label: 'فحص ما قبل الشحن (PSI)'),
                            ],
                            onChanged: (val) {
                              if (val != null) setState(() => _certType = val);
                            },
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 12),
                    Row(
                      children: [
                        Expanded(
                          flex: 2,
                          child: TextFormField(
                            controller: _productSummaryCtrl,
                            decoration: const InputDecoration(
                              labelText: 'وصف وتفاصيل البضاعة',
                              border: OutlineInputBorder(),
                              isDense: true,
                            ),
                            validator: (v) => v == null || v.trim().isEmpty ? 'وصف البضاعة مطلوب' : null,
                          ),
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: TextFormField(
                            controller: _hsCodeCtrl,
                            decoration: const InputDecoration(
                              labelText: 'بند التعريفة الجمركية (HS Code)',
                              border: OutlineInputBorder(),
                              isDense: true,
                            ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 12),
                    TextFormField(
                      controller: _standardCtrl,
                      decoration: const InputDecoration(
                        labelText: 'المواصفة القياسية / اللائحة الفنية المرجعية (Standard / Regulation)',
                        border: OutlineInputBorder(),
                        isDense: true,
                      ),
                      validator: (v) => v == null || v.trim().isEmpty ? 'المواصفة المرجعية مطلوبة' : null,
                    ),
                    const SizedBox(height: 12),
                    Row(
                      children: [
                        Expanded(
                          child: TextFormField(
                            controller: _reqDateCtrl,
                            decoration: const InputDecoration(
                              labelText: 'تاريخ الفحص المطلوب (YYYY-MM-DD)',
                              border: OutlineInputBorder(),
                              prefixIcon: Icon(Icons.event, size: 16),
                              isDense: true,
                            ),
                            validator: (v) => v == null || v.trim().isEmpty ? 'تاريخ الفحص مطلوب' : null,
                          ),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: TextFormField(
                            controller: _cargoReadyCtrl,
                            decoration: const InputDecoration(
                              labelText: 'جاهزية البضاعة (Cargo Ready)',
                              border: OutlineInputBorder(),
                              prefixIcon: Icon(Icons.inventory, size: 16),
                              isDense: true,
                            ),
                          ),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: TextFormField(
                            controller: _loadingDateCtrl,
                            decoration: const InputDecoration(
                              labelText: 'تاريخ الشحن المتوقع (Loading)',
                              border: OutlineInputBorder(),
                              prefixIcon: Icon(Icons.sailing, size: 16),
                              isDense: true,
                            ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 12),
                    InspectionContactFields(
                      factoryNameCtrl: _factoryNameCtrl,
                      factoryCountryCtrl: _factoryCountryCtrl,
                      locationCtrl: _locationCtrl,
                      contactNameCtrl: _contactNameCtrl,
                      contactPhoneCtrl: _contactPhoneCtrl,
                      contactEmailCtrl: _contactEmailCtrl,
                    ),
                    const SizedBox(height: 12),
                    TextFormField(
                      controller: _notesCtrl,
                      maxLines: 2,
                      decoration: const InputDecoration(
                        labelText: 'ملاحظات إضافية وتوجيهات خاصة',
                        border: OutlineInputBorder(),
                        isDense: true,
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
          actions: [
            TextButton(
              onPressed: _isSubmitting ? null : () => Navigator.of(context).pop(),
              child: Text(l.cancel),
            ),
            AppButton(
              label: widget.existingRequest != null ? 'تحديث الطلب' : 'إصدار طلب الفحص',
              icon: Icons.check,
              variant: AppButtonVariant.primary,
              isLoading: _isSubmitting,
              onPressed: () => _submit(prefill),
            ),
          ],
        );
      },
    );
  }
}
