import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../../import_files/models/import_file_model.dart';
import '../../smart_tasks/models/smart_task_model.dart';
import 'operational_format_helper.dart';

/// Linked Smart Tasks TO-DO List for a specific shipment card.
class OperationalLinkedTasksSection extends StatelessWidget {
  final ImportFileModel shipment;
  final List<SmartTaskModel> linkedTasks;
  final void Function(SmartTaskModel task, bool isCompleted)? onTaskStatusChanged;
  final VoidCallback? onManageAllTasks;

  const OperationalLinkedTasksSection({
    super.key,
    required this.shipment,
    required this.linkedTasks,
    this.onTaskStatusChanged,
    this.onManageAllTasks,
  });

  @override
  Widget build(BuildContext context) {
    if (linkedTasks.isEmpty) return const SizedBox.shrink();
    final isDark = AppTheme.isDark(context);
    final l = context.l10n;

    return Container(
      margin: const EdgeInsetsDirectional.only(top: 10),
      padding: const EdgeInsetsDirectional.all(10),
      decoration: BoxDecoration(
        color: isDark ? AppTheme.darkSurface : AppTheme.surfaceAlt,
        borderRadius: BorderRadius.circular(AppTheme.radiusMd),
        border: Border.all(color: isDark ? AppTheme.darkBorder : AppTheme.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(
                Icons.checklist_rounded,
                color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                size: 16,
              ),
              const SizedBox(width: 6),
              Text(
                '${l.openShipmentTasks} (${linkedTasks.length} ${l.tasksCountUnit}):',
                style: TextStyle(
                  fontWeight: FontWeight.bold,
                  fontSize: 11.5,
                  color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                ),
              ),
              const Spacer(),
              if (onManageAllTasks != null)
                AppButton(
                  onPressed: onManageAllTasks,
                  icon: Icons.open_in_new,
                  variant: AppButtonVariant.ghost,
                  size: AppButtonSize.small,
                  label: l.manageAllTasks,
                ),
            ],
          ),
          const SizedBox(height: 6),
          ...linkedTasks.map((t) {
            return Padding(
              padding: const EdgeInsetsDirectional.symmetric(vertical: 2),
              child: Row(
                children: [
                  Checkbox(
                    value: t.status == 'Completed',
                    visualDensity: VisualDensity.compact,
                    activeColor: AppTheme.emerald,
                    checkColor: AppTheme.white,
                    side: BorderSide(
                      color: isDark ? AppTheme.darkBorderLight : AppTheme.borderStrong,
                    ),
                    onChanged: (val) {
                      if (val != null) {
                        onTaskStatusChanged?.call(t, val);
                      }
                    },
                  ),
                  Expanded(
                    child: CopyableText(
                      t.displayTitle(context.l10n),
                      style: TextStyle(
                        fontSize: 11.5,
                        fontWeight: FontWeight.w500,
                        color: isDark ? AppTheme.darkTextPrimary : AppTheme.textPrimary,
                      ),
                    ),
                  ),
                  if (t.priority == 'Critical')
                    Container(
                      padding: const EdgeInsetsDirectional.fromSTEB(6, 2, 6, 2),
                      decoration: BoxDecoration(
                        color: isDark ? AppTheme.crimsonLight : AppTheme.dangerBackground,
                        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                      ),
                      child: Text(
                        OperationalFormatHelper.getPriorityLabel(t.priority, l),
                        style: TextStyle(
                          color: isDark ? AppTheme.crimsonBorder : AppTheme.crimson,
                          fontSize: 11.0,
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                    ),
                  const SizedBox(width: 8),
                  if (t.dueDate != null && t.dueDate!.trim().isNotEmpty)
                    Directionality(
                      textDirection: TextDirection.ltr,
                      child: CopyableText(
                        t.dueDate!,
                        style: TextStyle(
                          fontSize: 11.0,
                          color: isDark ? AppTheme.darkTextMuted : AppTheme.textSecondary,
                        ),
                        showIcon: false,
                      ),
                    ),
                ],
              ),
            );
          }),
        ],
      ),
    );
  }
}
