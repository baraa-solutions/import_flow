import 'package:flutter/material.dart';

import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../models/customs_abandonment_model.dart';

/// Dialog presenting the formal customs extension letter draft
class AbandonmentLetterDraftDialog extends StatelessWidget {
  final ExtensionLetterDraftModel draft;
  final String importFileCode;

  const AbandonmentLetterDraftDialog({
    super.key,
    required this.draft,
    required this.importFileCode,
  });

  static void show(
    BuildContext context, {
    required ExtensionLetterDraftModel draft,
    required String importFileCode,
  }) {
    showDialog(
      context: context,
      builder: (ctx) => AbandonmentLetterDraftDialog(
        draft: draft,
        importFileCode: importFileCode,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Row(
        children: [
          const Icon(Icons.article_outlined, color: AppTheme.cobalt),
          const SizedBox(width: 8),
          Expanded(child: Text('صيغة خطاب طلب مد المهلة الرسمي — $importFileCode')),
        ],
      ),
      content: SizedBox(
        width: 650,
        child: SingleChildScrollView(
          child: SelectionArea(
            child: Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: AppTheme.surfaceAlt,
                borderRadius: BorderRadius.circular(8),
                border: Border.all(color: AppTheme.border),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Text('التاريخ: ${draft.letterDate}', style: const TextStyle(fontWeight: FontWeight.bold)),
                      Text('رقم المرجع: ${draft.letterRef}', style: const TextStyle(fontWeight: FontWeight.bold)),
                    ],
                  ),
                  const Divider(height: 24),
                  Text('السيد الأستاذ / ${draft.recipientTitle}', style: const TextStyle(fontSize: 15, fontWeight: FontWeight.bold)),
                  const SizedBox(height: 8),
                  const Text('تحية طيبة وبعد ،،،', style: TextStyle(color: AppTheme.charcoal)),
                  const SizedBox(height: 12),
                  Text('الموضوع: ${draft.subject}', style: const TextStyle(fontSize: 14, fontWeight: FontWeight.bold, color: AppTheme.cobalt)),
                  const SizedBox(height: 16),
                  Text(draft.formalBodyAr, style: const TextStyle(fontSize: 13.5, height: 1.6)),
                  const SizedBox(height: 16),
                  Container(
                    padding: const EdgeInsets.all(8),
                    decoration: BoxDecoration(
                      color: AppTheme.cobalt.withValues(alpha: 0.1),
                      borderRadius: BorderRadius.circular(6),
                    ),
                    child: Text('السند القانوني: ${draft.legalBasis}', style: const TextStyle(fontSize: 12, color: AppTheme.cobalt)),
                  ),
                  const SizedBox(height: 24),
                  const Align(
                    alignment: AlignmentDirectional.centerEnd,
                    child: Text('وتفضلوا بقبول فائق الاحترام والتقدير،،،\n\nمقدمه لسيادتكم / الشركة المستوردة', style: TextStyle(fontWeight: FontWeight.bold)),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
      actions: [
        AppButton(
          label: 'إغلاق',
          variant: AppButtonVariant.secondary,
          onPressed: () => Navigator.of(context).pop(),
        ),
        AppButton(
          label: 'نسخ نص الخطاب',
          icon: Icons.copy_rounded,
          variant: AppButtonVariant.primary,
          onPressed: () {
            final fullText = '''
التاريخ: ${draft.letterDate}
مرجع: ${draft.letterRef}

السيد الأستاذ / ${draft.recipientTitle}
تحية طيبة وبعد ،،،

الموضوع: ${draft.subject}

${draft.formalBodyAr}

السند القانوني: ${draft.legalBasis}

وتفضلوا بقبول فائق الاحترام والتقدير،،،
${draft.importerName}
''';
            CopyHelper.copy(context, fullText, customMessage: 'تم نسخ مسودة الخطاب بالكامل إلى الحافظة');
          },
        ),
      ],
    );
  }
}
