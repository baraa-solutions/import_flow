import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/app_status_badge.dart';
import '../../../smart_tasks/providers/smart_tasks_provider.dart';
import 'duty_calculator_state.dart';

/// Tri-state customs exemption checklist row for a single invoice line item.
class DutyCalcExemptionRow extends StatelessWidget {
  final int index;
  final Map<String, dynamic> line;
  final DutyCalculatorState state;
  final bool isArabic;
  final bool isDark;
  final WidgetRef ref;
  final int? initialImportFileId;

  const DutyCalcExemptionRow({
    super.key,
    required this.index,
    required this.line,
    required this.state,
    required this.isArabic,
    required this.isDark,
    required this.ref,
    required this.initialImportFileId,
  });

  @override
  Widget build(BuildContext context) {
    final bool? exemptionMet = line['is_exemption_conditions_met'] as bool?;
    final bool isMet = exemptionMet == true;

    return Container(
      margin: const EdgeInsets.only(top: 8),
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: isMet
            ? AppTheme.emeraldLight
            : (isDark ? AppTheme.darkSurface : AppTheme.charcoalSurface),
        borderRadius: BorderRadius.circular(6),
        border: Border.all(
          color: isMet
              ? AppTheme.emerald
              : (isDark
                  ? AppTheme.darkBorder
                  : AppTheme.charcoal.withValues(alpha: 0.25)),
        ),
      ),
      child: Row(
        children: [
          Checkbox(
            tristate: true,
            value: exemptionMet,
            activeColor: AppTheme.emerald,
            onChanged: (bool? val) async {
              state.updateLineExemptionMet(index, val);

              // Task Automation:
              if (val == true && initialImportFileId != null) {
                final hsCodeStr =
                    (line['hs'] as TextEditingController).text.trim();
                try {
                  await ref.read(smartTasksProvider.notifier).createTask({
                    'title':
                        'Mandatory task: meet the exemption conditions for HS [$hsCodeStr] (matching certificate of origin / agreement requirements / required documents) to avoid the import duty.',
                    'description':
                        'The customs exemption conditions option was enabled in the customs calculator for HS $hsCodeStr. Meet the agreement conditions and provide the matching certificate of origin and all required documents to avoid the import duty.',
                    'task_type': 'System Generated',
                    'priority': 'Critical',
                    'reminder_type': 'Document',
                    'status': 'Pending',
                    'import_file_id': initialImportFileId,
                  });
                  if (context.mounted) {
                    ScaffoldMessenger.of(context).showSnackBar(
                      AppTheme.snackBar(
                        context,
                        isArabic
                            ? 'مهمة إلزامية: تم تسجيل مهمة في قائمة مهام الشحنة لاستيفاء شروط ومستندات إعفاء البند [$hsCodeStr]'
                            : 'Mandatory task created in shipment checklist for HS [$hsCodeStr] exemption conditions',
                        severity: AppSeverity.success,
                        duration: const Duration(seconds: 4),
                      ),
                    );
                  }
                } catch (_) {}
              }
            },
          ),
          const SizedBox(width: 4),
          Expanded(
            child: Text(
              isArabic
                  ? 'هل سيتم استيفاء وتطبيق شروط الإعفاء الجمركي لهذا البند؟ (اتفاقية شراكة / تصنيع / شهادة منشأ مستوفاة)'
                  : 'Will customs exemption conditions be fulfilled for this item? (Partnership / Manufacturing / COO fulfilled)',
              style: TextStyle(
                fontSize: 11,
                fontWeight: isMet ? FontWeight.bold : FontWeight.w500,
                color: isMet
                    ? (isDark ? AppTheme.darkEmeraldText : AppTheme.emerald)
                    : (isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal),
              ),
            ),
          ),
          if (isMet)
            AppStatusBadge(
              label: isArabic ? 'معفى (0% جمرك)' : 'Exempt (0% Duty)',
              severity: AppSeverity.success,
              size: AppStatusBadgeSize.small,
            )
          else if (exemptionMet == false)
            AppStatusBadge(
              label: isArabic ? 'قياسي (غير مستوفى)' : 'Standard (Not Met)',
              severity: AppSeverity.warning,
              size: AppStatusBadgeSize.small,
            )
          else
            AppStatusBadge(
              label: isArabic ? 'غير محدد' : 'Undecided',
              severity: AppSeverity.info,
              size: AppStatusBadgeSize.small,
            ),
        ],
      ),
    );
  }
}
