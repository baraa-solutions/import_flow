import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/custom_text_field.dart';
import '../models/customs_abandonment_model.dart';
import '../services/customs_abandonment_service.dart';
import 'hazardous_storage_warning.dart';

/// Record an internal extension request without issuing a letter.
class AbandonmentExtensionRequestDialog extends ConsumerStatefulWidget {
  final CustomsAbandonmentRadarModel item;
  final VoidCallback onSuccess;

  const AbandonmentExtensionRequestDialog({
    super.key,
    required this.item,
    required this.onSuccess,
  });

  static Future<void> show(
    BuildContext context, {
    required CustomsAbandonmentRadarModel item,
    required VoidCallback onSuccess,
  }) {
    return showDialog(
      context: context,
      builder: (ctx) => AbandonmentExtensionRequestDialog(
        item: item,
        onSuccess: onSuccess,
      ),
    );
  }

  @override
  ConsumerState<AbandonmentExtensionRequestDialog> createState() => _AbandonmentExtensionRequestDialogState();
}

class _AbandonmentExtensionRequestDialogState extends ConsumerState<AbandonmentExtensionRequestDialog> {
  final _reasonController = TextEditingController();
  final _daysController = TextEditingController(text: '30');
  final _refController = TextEditingController();
  final _planController = TextEditingController();
  bool _isSubmitting = false;

  @override
  void dispose() {
    _reasonController.dispose();
    _daysController.dispose();
    _refController.dispose();
    _planController.dispose();
    super.dispose();
  }

  Future<void> _submitExtension() async {
    if (_reasonController.text.trim().isEmpty) {
      AppTheme.snackBar(context, 'يرجى إدخال سبب طلب التمديد', severity: AppSeverity.warning);
      return;
    }

    final days = int.tryParse(_daysController.text.trim()) ?? 30;
    setState(() => _isSubmitting = true);

    try {
      final service = ref.read(customsAbandonmentServiceProvider);
      await service.requestExtension(
        widget.item.radarId,
        reason: _reasonController.text.trim(),
        requestedDays: days,
        extensionRequestRef: _refController.text.trim().isNotEmpty ? _refController.text.trim() : null,
        actionPlan: _planController.text.trim().isNotEmpty ? _planController.text.trim() : null,
      );
      if (!mounted) return;
      Navigator.of(context).pop();
      AppTheme.snackBar(context, 'تم تسجيل طلب التمديد وتحديث حالة الرادار', severity: AppSeverity.success);
      widget.onSuccess();
    } catch (e) {
      if (!mounted) return;
      setState(() => _isSubmitting = false);
      AppTheme.snackBar(context, 'خطأ أثناء تسجيل الطلب: $e', severity: AppSeverity.danger);
    }
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Row(
        children: [
          const Icon(Icons.more_time_rounded, color: AppTheme.cobalt),
          const SizedBox(width: 8),
          Expanded(
            child: Text(context.l10n.extensionRequestTitle(widget.item.importFileCode)),
          ),
        ],
      ),
      content: SizedBox(
        width: 520,
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                '${context.l10n.customsLegalReview}\n${context.l10n.estimatedPeriodNotice}',
                style: const TextStyle(fontSize: 12.5, color: AppTheme.textMuted),
              ),
              const SizedBox(height: 8),
              const HazardousStorageWarning(),
              const SizedBox(height: 16),
              CustomTextField(
                controller: _reasonController,
                label: 'سبب طلب التمديد (مثل: انتظار فحص سلامة الغذاء / تحاليل المعامل)',
                maxLines: 2,
              ),
              const SizedBox(height: 12),
              Row(
                children: [
                  Expanded(
                    child: CustomTextField(
                      controller: _daysController,
                      label: 'عدد الأيام المطلوبة',
                      keyboardType: TextInputType.number,
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: CustomTextField(
                      controller: _refController,
                      label: 'رقم الإشارة أو الخطاب الداخلي',
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 12),
              CustomTextField(
                controller: _planController,
                label: 'خطة إنهاء الإفراج السريع',
                maxLines: 2,
              ),
            ],
          ),
        ),
      ),
      actions: [
        AppButton(
          label: 'إلغاء',
          variant: AppButtonVariant.secondary,
          onPressed: () => Navigator.of(context).pop(),
        ),
        AppButton(
          label: 'إرسال طلب التمديد',
          variant: AppButtonVariant.primary,
          isLoading: _isSubmitting,
          onPressed: _submitExtension,
        ),
      ],
    );
  }
}
