import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/searchable_dropdown_field.dart';
import '../models/inspection_request_model.dart';
import '../providers/inspection_requests_provider.dart';

class InspectionStatusUpdateDialog extends ConsumerStatefulWidget {
  final InspectionRequestModel request;

  const InspectionStatusUpdateDialog({super.key, required this.request});

  static Future<void> show(BuildContext context, InspectionRequestModel request) {
    return showDialog<void>(
      context: context,
      builder: (ctx) => InspectionStatusUpdateDialog(request: request),
    );
  }

  @override
  ConsumerState<InspectionStatusUpdateDialog> createState() => _InspectionStatusUpdateDialogState();
}

class _InspectionStatusUpdateDialogState extends ConsumerState<InspectionStatusUpdateDialog> {
  final _formKey = GlobalKey<FormState>();
  late String _selectedStatus;
  late final TextEditingController _scheduledDateCtrl;
  late final TextEditingController _actualDateCtrl;
  late final TextEditingController _certNumberCtrl;
  late final TextEditingController _certIssueDateCtrl;
  late final TextEditingController _certExpiryDateCtrl;
  late final TextEditingController _notesCtrl;
  bool _isSubmitting = false;

  @override
  void initState() {
    super.initState();
    _selectedStatus = _allowedNextStatuses.isNotEmpty ? _allowedNextStatuses.first : widget.request.status;
    _scheduledDateCtrl = TextEditingController(text: widget.request.scheduledInspectionDate ?? '');
    _actualDateCtrl = TextEditingController(text: widget.request.actualInspectionDate ?? '');
    _certNumberCtrl = TextEditingController(text: widget.request.certificateNumber ?? '');
    _certIssueDateCtrl = TextEditingController(text: widget.request.certificateIssueDate ?? '');
    _certExpiryDateCtrl = TextEditingController(text: widget.request.certificateExpiryDate ?? '');
    _notesCtrl = TextEditingController(text: widget.request.notes ?? '');
  }

  @override
  void dispose() {
    _scheduledDateCtrl.dispose();
    _actualDateCtrl.dispose();
    _certNumberCtrl.dispose();
    _certIssueDateCtrl.dispose();
    _certExpiryDateCtrl.dispose();
    _notesCtrl.dispose();
    super.dispose();
  }

  List<String> get _allowedNextStatuses {
    switch (widget.request.status) {
      case 'Draft':
        return ['Submitted', 'Cancelled'];
      case 'Submitted':
        return ['Accepted by inspection body', 'Rejected', 'Cancelled'];
      case 'Accepted by inspection body':
        return ['Inspection scheduled', 'Cancelled'];
      case 'Inspection scheduled':
        return ['Inspection completed', 'Cancelled'];
      case 'Inspection completed':
        return ['Certificate issued', 'Rejected'];
      case 'Rejected':
      case 'Cancelled':
        return ['Draft'];
      default:
        return [];
    }
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    setState(() => _isSubmitting = true);
    try {
      await ref.read(inspectionRequestsProvider.notifier).updateStatus(
            widget.request.requestId,
            _selectedStatus,
            scheduledDate: _scheduledDateCtrl.text.trim().isEmpty ? null : _scheduledDateCtrl.text.trim(),
            actualDate: _actualDateCtrl.text.trim().isEmpty ? null : _actualDateCtrl.text.trim(),
            certNumber: _certNumberCtrl.text.trim().isEmpty ? null : _certNumberCtrl.text.trim(),
            certIssueDate: _certIssueDateCtrl.text.trim().isEmpty ? null : _certIssueDateCtrl.text.trim(),
            certExpiryDate: _certExpiryDateCtrl.text.trim().isEmpty ? null : _certExpiryDateCtrl.text.trim(),
            notes: _notesCtrl.text.trim().isEmpty ? null : _notesCtrl.text.trim(),
          );
      if (mounted) {
        Navigator.of(context).pop();
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('تم تحديث حالة طلب الفحص بنجاح'),
            backgroundColor: AppTheme.emerald,
          ),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text('خطأ أثناء تحديث الحالة: $e'),
            backgroundColor: AppTheme.crimson,
          ),
        );
      }
    } finally {
      if (mounted) setState(() => _isSubmitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final options = _allowedNextStatuses.map((s) => SearchableDropdownItem(value: s, label: s)).toList();

    return AlertDialog(
      title: Row(
        children: [
          const Icon(Icons.sync_alt, color: AppTheme.cobalt),
          const SizedBox(width: 8),
          Text('تحديث مسار فحص الشحنة [${widget.request.requestCode}]'),
        ],
      ),
      content: SizedBox(
        width: 500,
        child: Form(
          key: _formKey,
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'الحالة الحالية: ${widget.request.status}',
                  style: const TextStyle(fontWeight: FontWeight.bold, color: AppTheme.charcoal),
                ),
                const SizedBox(height: 12),
                SearchableDropdownField<String>(
                  labelText: 'الحالة الجديدة المستهدفة',
                  value: _selectedStatus,
                  items: options,
                  onChanged: (val) {
                    if (val != null) setState(() => _selectedStatus = val);
                  },
                ),
                if (_selectedStatus == 'Inspection scheduled') ...[
                  const SizedBox(height: 12),
                  TextFormField(
                    controller: _scheduledDateCtrl,
                    decoration: const InputDecoration(
                      labelText: 'تاريخ الفحص المجدول (YYYY-MM-DD)',
                      border: OutlineInputBorder(),
                      prefixIcon: Icon(Icons.event, size: 18),
                    ),
                    validator: (val) => val == null || val.trim().isEmpty ? 'تاريخ الفحص المجدول مطلوب' : null,
                  ),
                ],
                if (_selectedStatus == 'Inspection completed') ...[
                  const SizedBox(height: 12),
                  TextFormField(
                    controller: _actualDateCtrl,
                    decoration: const InputDecoration(
                      labelText: 'تاريخ الفحص الفعلي (YYYY-MM-DD)',
                      border: OutlineInputBorder(),
                      prefixIcon: Icon(Icons.event_available, size: 18),
                    ),
                    validator: (val) => val == null || val.trim().isEmpty ? 'تاريخ الفحص الفعلي مطلوب' : null,
                  ),
                ],
                if (_selectedStatus == 'Certificate issued') ...[
                  const SizedBox(height: 12),
                  TextFormField(
                    controller: _certNumberCtrl,
                    decoration: const InputDecoration(
                      labelText: 'رقم شهادة المطابقة / الفحص الصادرة',
                      border: OutlineInputBorder(),
                      prefixIcon: Icon(Icons.verified, size: 18),
                    ),
                    validator: (val) => val == null || val.trim().isEmpty ? 'رقم الشهادة مطلوب' : null,
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Expanded(
                        child: TextFormField(
                          controller: _certIssueDateCtrl,
                          decoration: const InputDecoration(
                            labelText: 'تاريخ الإصدار',
                            border: OutlineInputBorder(),
                            prefixIcon: Icon(Icons.calendar_today, size: 18),
                          ),
                          validator: (val) => val == null || val.trim().isEmpty ? 'مطلوب' : null,
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: TextFormField(
                          controller: _certExpiryDateCtrl,
                          decoration: const InputDecoration(
                            labelText: 'تاريخ الانتهاء',
                            border: OutlineInputBorder(),
                            prefixIcon: Icon(Icons.event_busy, size: 18),
                          ),
                        ),
                      ),
                    ],
                  ),
                ],
                const SizedBox(height: 12),
                TextFormField(
                  controller: _notesCtrl,
                  maxLines: 2,
                  decoration: const InputDecoration(
                    labelText: 'ملاحظات وتحديثات',
                    border: OutlineInputBorder(),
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
          label: 'حفظ التحديث',
          icon: Icons.check,
          variant: AppButtonVariant.primary,
          isLoading: _isSubmitting,
          onPressed: _submit,
        ),
      ],
    );
  }
}
