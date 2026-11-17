import 'package:flutter/material.dart';

import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/buttons/app_button.dart';
import '../../../../core/widgets/copyable_data_helper.dart';
import '../models/supplier_request_letter_model.dart';
import '../services/supplier_request_letter_service.dart';
import 'idoc_ui.dart';

class SupplierRequestEmailActions extends StatelessWidget {
  final SupplierRequestStatusModel status;
  final bool isSaving;
  final VoidCallback onGenerateLetter;

  const SupplierRequestEmailActions({
    super.key,
    required this.status,
    required this.isSaving,
    required this.onGenerateLetter,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text(
          'إجراءات تجهيز وإرسال البريد الإلكتروني للمورد (Copy-Ready Email):',
          style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: AppTheme.charcoal),
        ),
        const SizedBox(height: 8),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            IdocUi.fit(
              AppButton(
                label: 'نسخ عنوان الإيميل (Subject)',
                icon: Icons.copy,
                variant: AppButtonVariant.secondary,
                onPressed: () => CopyHelper.copy(context, status.emailSubject, customMessage: 'تم نسخ عنوان الإيميل'),
              ),
            ),
            IdocUi.fit(
              AppButton(
                label: 'نسخ نص الإيميل (Body)',
                icon: Icons.content_copy,
                variant: AppButtonVariant.secondary,
                onPressed: () => CopyHelper.copy(context, status.emailBody, customMessage: 'تم نسخ نص الإيميل بالكامل'),
              ),
            ),
            IdocUi.fit(
              AppButton(
                label: 'فتح برنامج البريد (Mailto)',
                icon: Icons.email_outlined,
                variant: AppButtonVariant.primary,
                onPressed: () => SupplierRequestLetterService.launchMailto(status.mailtoLink),
              ),
            ),
            IdocUi.fit(
              AppButton(
                label: 'إصدار وتسجيل الخطاب الرسمي',
                icon: Icons.post_add,
                variant: AppButtonVariant.ghost,
                isLoading: isSaving,
                onPressed: isSaving ? null : onGenerateLetter,
              ),
            ),
          ],
        ),
      ],
    );
  }
}

class SupplierRequestMarkSentForm extends StatelessWidget {
  final TextEditingController sentDateController;
  final TextEditingController dueDateController;
  final TextEditingController responseDateController;
  final TextEditingController responseNotesController;
  final TextEditingController notesController;
  final String sentMethod;
  final bool supplierResponded;
  final bool isSaving;
  final ValueChanged<String?> onMethodChanged;
  final ValueChanged<bool?> onRespondedChanged;
  final VoidCallback onSave;

  const SupplierRequestMarkSentForm({
    super.key,
    required this.sentDateController,
    required this.dueDateController,
    required this.responseDateController,
    required this.responseNotesController,
    required this.notesController,
    required this.sentMethod,
    required this.supplierResponded,
    required this.isSaving,
    required this.onMethodChanged,
    required this.onRespondedChanged,
    required this.onSave,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsetsDirectional.all(14),
      decoration: BoxDecoration(
        color: AppTheme.surfaceOf(context),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: AppTheme.charcoal.withValues(alpha: 0.15)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text(
            'تسجيل الإرسال وتحديث مهمة المتابعة الذكية (Mark as Sent & Smart Task Link):',
            style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: AppTheme.charcoal),
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              Expanded(
                child: TextField(
                  controller: sentDateController,
                  decoration: const InputDecoration(
                    labelText: 'تاريخ الإرسال (YYYY-MM-DD)',
                    prefixIcon: Icon(Icons.calendar_today, size: 18),
                    isDense: true,
                    border: OutlineInputBorder(),
                  ),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: DropdownButtonFormField<String>(
                  isExpanded: true,
                  initialValue: sentMethod,
                  decoration: const InputDecoration(
                    labelText: 'وسيلة الإرسال (Method)',
                    prefixIcon: Icon(Icons.send_outlined, size: 18),
                    isDense: true,
                    border: OutlineInputBorder(),
                  ),
                  items: const [
                    DropdownMenuItem(value: 'Email', child: Text('Email (بريد إلكتروني)')),
                    DropdownMenuItem(value: 'Courier', child: Text('Courier (بريد سريع)')),
                    DropdownMenuItem(value: 'WhatsApp', child: Text('WhatsApp (واتساب)')),
                    DropdownMenuItem(value: 'Supplier Portal', child: Text('Supplier Portal (بوابة المورد)')),
                  ],
                  onChanged: onMethodChanged,
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: TextField(
                  controller: dueDateController,
                  decoration: const InputDecoration(
                    labelText: 'تاريخ استحقاق المتابعة',
                    prefixIcon: Icon(Icons.event_available, size: 18),
                    isDense: true,
                    border: OutlineInputBorder(),
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              Checkbox(
                value: supplierResponded,
                onChanged: onRespondedChanged,
              ),
              const Text('تم استلام رد من المورد (Supplier Responded)', style: TextStyle(fontSize: 13)),
              if (supplierResponded) ...[
                const SizedBox(width: 16),
                Expanded(
                  child: TextField(
                    controller: responseDateController,
                    decoration: const InputDecoration(
                      labelText: 'تاريخ الرد (YYYY-MM-DD)',
                      prefixIcon: Icon(Icons.date_range, size: 18),
                      isDense: true,
                      border: OutlineInputBorder(),
                    ),
                  ),
                ),
              ],
            ],
          ),
          if (supplierResponded) ...[
            const SizedBox(height: 8),
            TextField(
              controller: responseNotesController,
              decoration: const InputDecoration(
                labelText: 'ملاحظات وتفاصيل رد المورد (مثل رقم البوليصة السريعة DHL)',
                prefixIcon: Icon(Icons.comment_outlined, size: 18),
                isDense: true,
                border: OutlineInputBorder(),
              ),
            ),
          ],
          const SizedBox(height: 12),
          Align(
            alignment: AlignmentDirectional.centerEnd,
            child: IdocUi.fit(
              AppButton(
                label: 'حفظ حالة الإرسال وتحديث المهمة الذكية',
                icon: Icons.check,
                variant: AppButtonVariant.success,
                isLoading: isSaving,
                onPressed: isSaving ? null : onSave,
              ),
            ),
          ),
        ],
      ),
    );
  }
}
