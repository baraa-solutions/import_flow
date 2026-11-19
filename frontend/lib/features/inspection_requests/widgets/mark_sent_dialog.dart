import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/searchable_dropdown_field.dart';
import '../models/inspection_request_model.dart';
import '../providers/inspection_requests_provider.dart';

class MarkSentDialog extends ConsumerStatefulWidget {
  final InspectionRequestModel request;

  const MarkSentDialog({super.key, required this.request});

  static Future<void> show(BuildContext context, InspectionRequestModel request) {
    return showDialog<void>(
      context: context,
      builder: (ctx) => MarkSentDialog(request: request),
    );
  }

  @override
  ConsumerState<MarkSentDialog> createState() => _MarkSentDialogState();
}

class _MarkSentDialogState extends ConsumerState<MarkSentDialog> {
  final _formKey = GlobalKey<FormState>();
  String _method = 'Email';
  late final TextEditingController _dateCtrl;
  late final TextEditingController _emailCtrl;
  late final TextEditingController _notesCtrl;
  bool _isSubmitting = false;

  @override
  void initState() {
    super.initState();
    final today = DateTime.now();
    final todayStr = '${today.year}-${today.month.toString().padLeft(2, '0')}-${today.day.toString().padLeft(2, '0')}';
    _dateCtrl = TextEditingController(text: todayStr);
    _emailCtrl = TextEditingController(text: widget.request.contactPersonEmail ?? '');
    _notesCtrl = TextEditingController();
  }

  @override
  void dispose() {
    _dateCtrl.dispose();
    _emailCtrl.dispose();
    _notesCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    setState(() => _isSubmitting = true);
    try {
      await ref.read(inspectionRequestsProvider.notifier).markAsSent(
            widget.request.requestId,
            sendingMethod: _method,
            sentDate: _dateCtrl.text.trim(),
            recipientEmail: _emailCtrl.text.trim().isEmpty ? null : _emailCtrl.text.trim(),
            notes: _notesCtrl.text.trim().isEmpty ? null : _notesCtrl.text.trim(),
          );
      if (mounted) {
        Navigator.of(context).pop();
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('تم تسجيل إرسال طلب الفحص بنجاح'),
            backgroundColor: AppTheme.emerald,
          ),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text('خطأ أثناء تسجيل الإرسال: $e'),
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

    return AlertDialog(
      title: Row(
        children: [
          const Icon(Icons.send_rounded, color: AppTheme.cobalt),
          const SizedBox(width: 8),
          Text('تسجيل إرسال طلب الفحص [${widget.request.requestCode}]'),
        ],
      ),
      content: SizedBox(
        width: 480,
        child: Form(
          key: _formKey,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              SearchableDropdownField<String>(
                labelText: 'طريقة الإرسال',
                value: _method,
                items: const [
                  SearchableDropdownItem(value: 'Email', label: 'البريد الإلكتروني (Email)'),
                  SearchableDropdownItem(value: 'Portal', label: 'بوابة الشركة الإلكترونية (Agency Portal)'),
                  SearchableDropdownItem(value: 'Manual', label: 'تسليم يدوي / بريد سريع (Courier / Manual)'),
                ],
                onChanged: (val) {
                  if (val != null) setState(() => _method = val);
                },
              ),
              const SizedBox(height: 12),
              TextFormField(
                controller: _dateCtrl,
                decoration: const InputDecoration(
                  labelText: 'تاريخ الإرسال (YYYY-MM-DD)',
                  border: OutlineInputBorder(),
                  prefixIcon: Icon(Icons.calendar_today, size: 18),
                ),
                validator: (val) => val == null || val.trim().isEmpty ? 'تاريخ الإرسال مطلوب' : null,
              ),
              if (_method == 'Email') ...[
                const SizedBox(height: 12),
                TextFormField(
                  controller: _emailCtrl,
                  decoration: const InputDecoration(
                    labelText: 'البريد الإلكتروني للمستلم',
                    border: OutlineInputBorder(),
                    prefixIcon: Icon(Icons.email_outlined, size: 18),
                  ),
                ),
              ],
              const SizedBox(height: 12),
              TextFormField(
                controller: _notesCtrl,
                maxLines: 2,
                decoration: const InputDecoration(
                  labelText: 'ملاحظات الإرسال أو رقم التتبع',
                  border: OutlineInputBorder(),
                ),
              ),
            ],
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: _isSubmitting ? null : () => Navigator.of(context).pop(),
          child: Text(l.cancel),
        ),
        AppButton(
          label: 'تأكيد الإرسال',
          icon: Icons.check,
          variant: AppButtonVariant.primary,
          isLoading: _isSubmitting,
          onPressed: _submit,
        ),
      ],
    );
  }
}
