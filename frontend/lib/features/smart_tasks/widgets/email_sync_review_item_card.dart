import 'package:flutter/material.dart';

import '../../../core/theme/app_theme.dart';
import '../models/email_settings_model.dart';

class ItemReviewState {
  final ArrivalNoticeParseResultModel item;
  bool isSelected;
  String assignedUser;
  String priority;
  String dueDate;

  ItemReviewState({
    required this.item,
    this.isSelected = true,
    required this.assignedUser,
    required this.priority,
    required this.dueDate,
  });
}

class EmailSyncReviewItemCard extends StatelessWidget {
  final ItemReviewState itemState;
  final bool isDark;
  final Color borderColor;
  final Color textColor;
  final Color secTextColor;
  final bool isArabic;
  final List<Map<String, String>> assigneeOptions;
  final List<Map<String, String>> priorityOptions;
  final ValueChanged<bool> onSelectionChanged;
  final ValueChanged<String> onAssigneeChanged;
  final ValueChanged<String> onPriorityChanged;

  const EmailSyncReviewItemCard({
    super.key,
    required this.itemState,
    required this.isDark,
    required this.borderColor,
    required this.textColor,
    required this.secTextColor,
    required this.isArabic,
    required this.assigneeOptions,
    required this.priorityOptions,
    required this.onSelectionChanged,
    required this.onAssigneeChanged,
    required this.onPriorityChanged,
  });

  @override
  Widget build(BuildContext context) {
    final it = itemState.item;
    final shipmentCode = it.importFileCode ?? 'IMP-UNKNOWN';
    final shipmentTitle = it.shipmentTitle ?? shipmentCode;
    final matchReason = it.matchReason ?? 'مطابقة بريدية';

    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: itemState.isSelected
            ? (isDark ? AppTheme.cobalt.withValues(alpha: 0.08) : const Color(0xFFF8FAFF))
            : (isDark ? AppTheme.darkInputBackground : AppTheme.surface),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(
          color: itemState.isSelected ? AppTheme.cobalt.withValues(alpha: 0.5) : borderColor,
          width: itemState.isSelected ? 1.5 : 1,
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // Row 1: Checkbox + Shipment Badges + Match Reason
          Wrap(
            spacing: 8,
            runSpacing: 6,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Checkbox(
                value: itemState.isSelected,
                onChanged: (val) => onSelectionChanged(val ?? false),
                activeColor: AppTheme.cobalt,
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                decoration: BoxDecoration(
                  color: AppTheme.cobalt.withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(6),
                ),
                child: Text(
                  shipmentTitle,
                  style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12.5, color: AppTheme.cobalt),
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 3),
                decoration: BoxDecoration(
                  color: AppTheme.charcoal.withValues(alpha: 0.08),
                  borderRadius: BorderRadius.circular(4),
                ),
                child: Text(
                  shipmentCode,
                  style: TextStyle(fontSize: 11, color: secTextColor),
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                decoration: BoxDecoration(
                  color: AppTheme.emerald.withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(6),
                  border: Border.all(color: AppTheme.emerald.withValues(alpha: 0.4)),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    const Icon(Icons.verified_rounded, size: 12, color: AppTheme.emerald),
                    const SizedBox(width: 4),
                    Text(
                      'مطابقة: $matchReason',
                      style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: AppTheme.emerald),
                    ),
                  ],
                ),
              ),
              if (it.taskCode != null)
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                  decoration: BoxDecoration(
                    color: AppTheme.orange.withValues(alpha: 0.15),
                    borderRadius: BorderRadius.circular(4),
                  ),
                  child: Text(
                    it.taskCode!,
                    style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: AppTheme.orange),
                  ),
                ),
            ],
          ),
          const SizedBox(height: 6),

          // Row 2: Email Details (Subject + Sender)
          if (it.subject != null && it.subject!.isNotEmpty)
            Padding(
              padding: const EdgeInsetsDirectional.only(end: 38, bottom: 6),
              child: Row(
                children: [
                  const Icon(Icons.mail_outline_rounded, size: 14, color: AppTheme.textMuted),
                  const SizedBox(width: 6),
                  Expanded(
                    child: Text(
                      '${it.subject}  —  [من: ${it.senderEmail ?? 'غير محدد'}]',
                      style: TextStyle(fontSize: 11.5, color: secTextColor),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                ],
              ),
            ),

          // Row 3: Task Title + Routing Controls (Assignee + Priority + Due Date)
          Padding(
            padding: const EdgeInsetsDirectional.only(end: 38),
            child: Wrap(
              spacing: 12,
              runSpacing: 8,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                // Assigned To Dropdown
                Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text('توجيه إلى:', style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600, color: textColor)),
                    const SizedBox(width: 6),
                    Container(
                      height: 32,
                      padding: const EdgeInsets.symmetric(horizontal: 8),
                      decoration: BoxDecoration(
                        color: isDark ? AppTheme.darkInputBackground : AppTheme.surface,
                        borderRadius: BorderRadius.circular(6),
                        border: Border.all(color: borderColor),
                      ),
                      child: DropdownButtonHideUnderline(
                        child: DropdownButton<String>(
                          value: itemState.assignedUser,
                          icon: const Icon(Icons.arrow_drop_down, size: 16),
                          style: TextStyle(fontSize: 11.5, color: textColor),
                          dropdownColor: isDark ? AppTheme.darkSurface : AppTheme.surface,
                          items: assigneeOptions.map((opt) {
                            return DropdownMenuItem<String>(
                              value: opt['value'],
                              child: Text(opt['label']!),
                            );
                          }).toList(),
                          onChanged: (val) {
                            if (val != null) onAssigneeChanged(val);
                          },
                        ),
                      ),
                    ),
                  ],
                ),

                // Priority Dropdown
                Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text('الأولوية:', style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600, color: textColor)),
                    const SizedBox(width: 6),
                    Container(
                      height: 32,
                      padding: const EdgeInsets.symmetric(horizontal: 8),
                      decoration: BoxDecoration(
                        color: isDark ? AppTheme.darkInputBackground : AppTheme.surface,
                        borderRadius: BorderRadius.circular(6),
                        border: Border.all(color: borderColor),
                      ),
                      child: DropdownButtonHideUnderline(
                        child: DropdownButton<String>(
                          value: itemState.priority,
                          icon: const Icon(Icons.arrow_drop_down, size: 16),
                          style: TextStyle(fontSize: 11.5, color: textColor),
                          dropdownColor: isDark ? AppTheme.darkSurface : AppTheme.surface,
                          items: priorityOptions.map((opt) {
                            return DropdownMenuItem<String>(
                              value: opt['value'],
                              child: Text(opt['label']!),
                            );
                          }).toList(),
                          onChanged: (val) {
                            if (val != null) onPriorityChanged(val);
                          },
                        ),
                      ),
                    ),
                  ],
                ),

                // Due Date field
                Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text('الاستحقاق:', style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600, color: textColor)),
                    const SizedBox(width: 6),
                    Container(
                      height: 32,
                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
                      decoration: BoxDecoration(
                        color: isDark ? AppTheme.darkInputBackground : AppTheme.surface,
                        borderRadius: BorderRadius.circular(6),
                        border: Border.all(color: borderColor),
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          const Icon(Icons.calendar_today_rounded, size: 13, color: AppTheme.textMuted),
                          const SizedBox(width: 4),
                          Text(itemState.dueDate, style: TextStyle(fontSize: 11.5, color: textColor)),
                        ],
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
