import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/providers/navigation_provider.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../models/email_settings_model.dart';
import '../providers/email_settings_provider.dart';
import 'email_sync_review_item_card.dart';
import 'email_sync_review_toolbar.dart';

class EmailSyncReviewDialog extends ConsumerStatefulWidget {
  final InboxFetchResultModel result;

  const EmailSyncReviewDialog({
    super.key,
    required this.result,
  });

  static Future<void> show(BuildContext context, {required InboxFetchResultModel result}) {
    return showDialog(
      context: context,
      barrierDismissible: false,
      builder: (ctx) => EmailSyncReviewDialog(result: result),
    );
  }

  @override
  ConsumerState<EmailSyncReviewDialog> createState() => _EmailSyncReviewDialogState();
}

class _EmailSyncReviewDialogState extends ConsumerState<EmailSyncReviewDialog> {
  late List<ItemReviewState> _items;
  bool _isSubmitting = false;

  List<Map<String, String>> _assigneeOptions(bool isArabic) => [
    {'value': 'Finance Team', 'label': isArabic ? 'فريق الحسابات' : 'Finance Team'},
    {'value': 'Clearance Team', 'label': isArabic ? 'فريق التخليص الجمركي' : 'Clearance Team'},
    {'value': 'Operations Team', 'label': isArabic ? 'إدارة العمليات' : 'Operations Team'},
    {'value': 'Ahmed Sorour', 'label': isArabic ? 'أحمد سرور' : 'Ahmed Sorour'},
    {'value': 'Kamal', 'label': isArabic ? 'كمال' : 'Kamal'},
  ];

  List<Map<String, String>> _priorityOptions(bool isArabic) => [
    {'value': 'Critical', 'label': isArabic ? 'عاجل جداً' : 'Critical'},
    {'value': 'High', 'label': isArabic ? 'مرتفع' : 'High'},
    {'value': 'Medium', 'label': isArabic ? 'متوسط' : 'Medium'},
  ];

  @override
  void initState() {
    super.initState();
    _initItems();
  }

  void _initItems() {
    final matchedItems = widget.result.parsedResults.where((r) => r.isMatchedFile).toList();
    _items = matchedItems.map((item) {
      return ItemReviewState(
        item: item,
        isSelected: true,
        assignedUser: item.assignedUser.isNotEmpty ? item.assignedUser : 'Finance Team',
        priority: item.priority.isNotEmpty ? item.priority : 'High',
        dueDate: item.dueDate ?? item.extractedEta ?? DateTime.now().toIso8601String().substring(0, 10),
      );
    }).toList();
  }

  void _toggleSelectAll(bool? value) {
    setState(() {
      final select = value ?? false;
      for (final item in _items) {
        item.isSelected = select;
      }
    });
  }

  void _bulkAssignTo(String newAssignee) {
    setState(() {
      for (final item in _items) {
        if (item.isSelected) {
          item.assignedUser = newAssignee;
        }
      }
    });
    ScaffoldMessenger.of(context).showSnackBar(
      AppTheme.snackBar(context, 'تم توجيه كافة المهام المحددة إلى: $newAssignee'),
    );
  }

  Future<void> _handleApproveAndRoute() async {
    final selected = _items.where((i) => i.isSelected).toList();
    if (selected.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        AppTheme.snackBar(context, 'يرجى تحديد مهمة واحدة على الأقل للاعتماد والتوجيه.', severity: AppSeverity.danger),
      );
      return;
    }

    setState(() => _isSubmitting = true);

    final approvalList = selected.map((s) {
      final it = s.item;
      final fileCode = it.importFileCode ?? 'IMP';
      return TaskRouteApprovalItemModel(
        importFileId: it.importFileId ?? 0,
        importFileCode: fileCode,
        title: it.taskTitle ?? 'سداد مصاريف إذن التسليم للشحنة ($fileCode)',
        description: it.summaryMessage.isNotEmpty ? it.summaryMessage : 'تم الاعتماد والتوجيه عبر مراجعة البريد الذكي.',
        assignedUser: s.assignedUser,
        priority: s.priority,
        dueDate: s.dueDate,
        reminderType: 'Arrival Notice Payment',
        blNumber: it.extractedBlNumber,
        emailId: it.emailId,
        taskId: it.taskId,
      );
    }).toList();

    final success = await ref.read(emailSettingsProvider.notifier).approveAndRouteTasks(approvalList);

    if (mounted) {
      setState(() => _isSubmitting = false);
      if (success) {
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(context, 'تم بنجاح اعتماد وتوجيه ${selected.length} مهمة ذكية وحفظها في النظام!', severity: AppSeverity.success),
        );
        Navigator.of(context).pop();
      } else {
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(context, 'حدث خطأ أثناء اعتماد وتوجيه المهام.', severity: AppSeverity.danger),
        );
      }
    }
  }

  void _navigateToSmartTasks() {
    ref.read(navigationIndexProvider.notifier).state = 40;
    Navigator.of(context).pop();
  }

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final bgCardColor = isDark ? AppTheme.darkInputBackground : AppTheme.surfaceAlt;
    final borderColor = isDark ? AppTheme.darkBorder : AppTheme.border;
    final textColor = isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal;
    final secTextColor = isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary;

    final selectedCount = _items.where((i) => i.isSelected).length;
    final allSelected = _items.isNotEmpty && selectedCount == _items.length;

    final isArabic = Localizations.localeOf(context).languageCode == 'ar';

    return Directionality(
      textDirection: isArabic ? TextDirection.rtl : TextDirection.ltr,
      child: Dialog(
        backgroundColor: isDark ? AppTheme.darkSurface : AppTheme.surface,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
        child: SelectionArea(
          child: Container(
            width: 880,
            constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * 0.85),
            padding: const EdgeInsets.all(24),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                // Header
                Row(
                  crossAxisAlignment: CrossAxisAlignment.center,
                  children: [
                    Container(
                      padding: const EdgeInsets.all(10),
                      decoration: BoxDecoration(
                        color: AppTheme.emerald.withValues(alpha: 0.12),
                        borderRadius: BorderRadius.circular(10),
                      ),
                      child: const Icon(Icons.rule_folder_rounded, color: AppTheme.emerald, size: 28),
                    ),
                    const SizedBox(width: 14),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'نتائج فحص البريد وتوجيه المهام الذكية',
                            style: TextStyle(
                              fontSize: 18,
                              fontWeight: FontWeight.bold,
                              color: textColor,
                            ),
                          ),
                          const SizedBox(height: 4),
                          Text(
                            'تم فحص ${widget.result.totalFetched} إيميل ومطابقة ${widget.result.matchedFilesCount} شحنة بنجاح. يرجى مراجعة وتحديد توجيه المهام قبل اعتمادها.',
                            style: TextStyle(fontSize: 12.5, color: secTextColor),
                          ),
                        ],
                      ),
                    ),
                    IconButton(
                      icon: const Icon(Icons.close),
                      onPressed: () => Navigator.of(context).pop(),
                    ),
                  ],
                ),
                const SizedBox(height: 16),

                // Statistics Banner and Bulk Controls
                EmailSyncReviewToolbar(
                  totalFetched: widget.result.totalFetched,
                  matchedCount: widget.result.matchedFilesCount,
                  itemsCount: _items.length,
                  selectedCount: selectedCount,
                  allSelected: allSelected,
                  isDark: isDark,
                  bgCardColor: bgCardColor,
                  borderColor: borderColor,
                  textColor: textColor,
                  secTextColor: secTextColor,
                  isArabic: isArabic,
                  assigneeOptions: _assigneeOptions(isArabic),
                  onToggleSelectAll: _toggleSelectAll,
                  onBulkAssign: _bulkAssignTo,
                ),
                const SizedBox(height: 12),

                // Items List
                Expanded(
                  child: _items.isEmpty
                      ? Center(
                          child: Text(
                            'لا توجد شحنات مطابقة بحاجة للمراجعة.',
                            style: TextStyle(color: secTextColor, fontSize: 13),
                          ),
                        )
                      : ListView.separated(
                          itemCount: _items.length,
                          separatorBuilder: (ctx, i) => const SizedBox(height: 10),
                          itemBuilder: (ctx, index) {
                            final itemState = _items[index];
                            return EmailSyncReviewItemCard(
                              itemState: itemState,
                              isDark: isDark,
                              borderColor: borderColor,
                              textColor: textColor,
                              secTextColor: secTextColor,
                              isArabic: isArabic,
                              assigneeOptions: _assigneeOptions(isArabic),
                              priorityOptions: _priorityOptions(isArabic),
                              onSelectionChanged: (val) => setState(() => itemState.isSelected = val),
                              onAssigneeChanged: (val) => setState(() => itemState.assignedUser = val),
                              onPriorityChanged: (val) => setState(() => itemState.priority = val),
                            );
                          },
                        ),
                ),
                const SizedBox(height: 16),
                const Divider(height: 1),
                const SizedBox(height: 14),

                // Footer Actions
                SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  child: Row(
                    children: [
                      AppButton(
                        label: 'الانتقال إلى شاشة المهام الذكية',
                        icon: Icons.open_in_new_rounded,
                        variant: AppButtonVariant.secondary,
                        size: AppButtonSize.medium,
                        onPressed: _navigateToSmartTasks,
                      ),
                      const SizedBox(width: 16),
                      AppButton(
                        label: 'إغلاق',
                        variant: AppButtonVariant.ghost,
                        size: AppButtonSize.medium,
                        onPressed: () => Navigator.of(context).pop(),
                      ),
                      const SizedBox(width: 10),
                      AppButton(
                        label: _isSubmitting ? 'جارٍ الاعتماد والتوجيه...' : 'اعتماد وتوجيه المهام المختارة ($selectedCount)',
                        icon: Icons.check_circle_outline_rounded,
                        variant: AppButtonVariant.success,
                        size: AppButtonSize.medium,
                        isLoading: _isSubmitting,
                        onPressed: _isSubmitting ? null : _handleApproveAndRoute,
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
