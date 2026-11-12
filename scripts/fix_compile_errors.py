from pathlib import Path

# 1. skip_step_dialog_helper.dart
p_skip = Path("frontend/lib/features/lifecycle_board/widgets/skip_step_dialog_helper.dart")
c_skip = p_skip.read_text(encoding="utf-8")
c_skip = c_skip.replace("import 'package:frontend/core/widgets/ltr_text.dart';\n", "")
idx_actions = c_skip.find("actions: [")
idx_end = c_skip.find("              ],\n              ),\n            );\n          },", idx_actions)
if idx_actions != -1 and idx_end != -1:
    new_actions = """actions: [
                AppButton(
                  variant: AppButtonVariant.outline,
                  size: AppButtonSize.small,
                  label: l10n.cancel,
                  onPressed: isSubmitting ? null : () => Navigator.of(dialogCtx).pop(false),
                ),
                AppButton(
                  variant: AppButtonVariant.danger,
                  size: AppButtonSize.small,
                  icon: Icons.fast_forward_rounded,
                  label: isSubmitting ? 'جاري التخطي...' : l10n.confirmSkipAndAdvanceBtn,
                  isLoading: isSubmitting,
                  onPressed: isSubmitting
                      ? null
                      : () async {
                          if (!formKey.currentState!.validate()) return;
                          setDialogState(() => isSubmitting = true);

                          final notifier = ref.read(lifecycleBoardActionProvider.notifier);
                          final success = await notifier.skipStep(
                            importFileCode: importFileCode,
                            currentStepCode: resolvedStepCode,
                            skipReason: reasonController.text.trim(),
                          );

                          if (ctx.mounted) {
                            setDialogState(() => isSubmitting = false);
                            if (success) {
                              Navigator.of(dialogCtx).pop(true);
                            } else {
                              final errorMsg = notifier.lastErrorMessage ?? l10n.stepAdvanceErrorSnack;
                              ScaffoldMessenger.of(context).showSnackBar(
                                SnackBar(
                                  backgroundColor: AppTheme.crimson,
                                  duration: const Duration(seconds: 6),
                                  content: Text(
                                    errorMsg,
                                    style: const TextStyle(fontWeight: FontWeight.bold),
                                  ),
                                ),
                              );
                              Navigator.of(dialogCtx).pop(false);
                            }
                          }
                        },
                ),
              ],"""
    c_skip = c_skip[:idx_actions] + new_actions + c_skip[idx_end + len("              ],\n"):]
p_skip.write_text(c_skip, encoding="utf-8")
print("1. Fixed skip_step_dialog_helper.dart")

# 2. radar_table_cells.dart
p_cells = Path("frontend/lib/features/lifecycle_board/widgets/radar_table_cells.dart")
c_cells = p_cells.read_text(encoding="utf-8")
c_cells = c_cells.replace("import '../../demurrage_detention/screens/demurrage_detention_screen.dart';\n", "")
c_cells = c_cells.replace("import '../../import_documentation/screens/central_docs_archive_screen.dart';\n", "")
c_cells = c_cells.replace("import '../../import_documentation/screens/customs_declaration46_screen.dart';\n", "")
c_cells = c_cells.replace("import '../../import_requirements/screens/import_requirements_screen.dart';\n", "")
c_cells = c_cells.replace("import 'shipment_timeline_dossier_dialog.dart';\n", "")
p_cells.write_text(c_cells, encoding="utf-8")
print("2. Fixed radar_table_cells.dart")

# 3. lifecycle_operations_data_mapper.dart
p_mapper = Path("frontend/lib/features/operational_dashboard/widgets/lifecycle_operations_data_mapper.dart")
c_mapper = p_mapper.read_text(encoding="utf-8")
if "import '../../../../core/theme/app_theme.dart';" not in c_mapper:
    c_mapper = "import '../../../../core/theme/app_theme.dart';\nimport '../../../../core/widgets/buttons/app_button.dart';\n" + c_mapper

old_urgent = """    return activeFiles
        .where((f) => f.isAcidExpiringSoon == true || (f.demurrageWarningDays ?? 1) <= 0 || f.status == 'On Hold')
        .map((f) {
      final isOverdue = (f.demurrageWarningDays ?? 1) <= 0;
      return UrgentActionItem(
        fileNumber: f.importFileCode,
        companyName: f.companyName,
        currentPhase: f.currentModule,
        actionRequired: f.isAcidExpiringSoon == true
            ? 'تجديد أو تأكيد رقم ACID قبل الإبحار'
            : (isOverdue ? 'سداد رسوم الأرضيات وتفريغ الحاويات' : 'متابعة المتطلبات التشغيلية'),
        priority: isOverdue ? ActionPriority.critical : ActionPriority.urgent,
        slaHoursRemaining: isOverdue ? 0 : 24,
        isOverdue: isOverdue,
      );
    }).toList();"""

new_urgent = """    return activeFiles
        .where((f) => f.isAcidExpiringSoon == true || (f.demurrageWarningDays ?? 1) <= 0 || f.status == 'On Hold')
        .map((f) {
      final isOverdue = (f.demurrageWarningDays ?? 1) <= 0;
      return UrgentActionItem(
        fileNumber: f.importFileCode,
        vendorName: f.supplierName.isNotEmpty ? f.supplierName : f.companyName,
        phaseStep: f.currentModule,
        criticalCounter: isOverdue ? '0h' : '24h',
        isOverdue: isOverdue,
        actionRequired: f.isAcidExpiringSoon == true
            ? 'تجديد أو تأكيد رقم ACID قبل الإبحار'
            : (isOverdue ? 'سداد رسوم الأرضيات وتفريغ الحاويات' : 'متابعة المتطلبات التشغيلية'),
        actionVariant: isOverdue ? AppButtonVariant.danger : AppButtonVariant.primary,
        severity: isOverdue ? AppSeverity.danger : AppSeverity.warning,
      );
    }).toList();"""
c_mapper = c_mapper.replace(old_urgent, new_urgent)
p_mapper.write_text(c_mapper, encoding="utf-8")
print("3. Fixed lifecycle_operations_data_mapper.dart")

# 4. operational_dashboard_shipments_sliver.dart
p_sliver = Path("frontend/lib/features/operational_dashboard/widgets/operational_dashboard_shipments_sliver.dart")
c_sliver = p_sliver.read_text(encoding="utf-8")
if "import 'cockpit/cockpit_scope_selector_bar.dart';" not in c_sliver:
    c_sliver = "import 'cockpit/cockpit_scope_selector_bar.dart';\n" + c_sliver
p_sliver.write_text(c_sliver, encoding="utf-8")
print("4. Fixed operational_dashboard_shipments_sliver.dart")

# 5. operational_dashboard_sliver_content.dart
p_sliver_content = Path("frontend/lib/features/operational_dashboard/widgets/operational_dashboard_sliver_content.dart")
c_sliver_content = p_sliver_content.read_text(encoding="utf-8")
c_sliver_content = c_sliver_content.replace("final DisplayDensity density;", "final DisplayDensityMode density;")
p_sliver_content.write_text(c_sliver_content, encoding="utf-8")
print("5. Fixed operational_dashboard_sliver_content.dart")

# 6. operational_split_pane_view.dart
p_split = Path("frontend/lib/features/operational_dashboard/widgets/split_pane/operational_split_pane_view.dart")
c_split = p_split.read_text(encoding="utf-8")
c_split = c_split.replace(
    """        child: AppEmptyState(
          icon: Icons.check_circle_outline,
          title: 'لا توجد إجراءات عاجلة',
          message: 'جميع الشحنات والعمليات التشغيلية منتظمة ولا تتطلب تدخلاً عاجلاً.',
        ),""",
    """        child: AppEmptyState(
          icon: Icons.check_circle_outline,
          message: 'لا توجد إجراءات عاجلة',
          subtitle: 'جميع الشحنات والعمليات التشغيلية منتظمة ولا تتطلب تدخلاً عاجلاً.',
        ),"""
)
p_split.write_text(c_split, encoding="utf-8")
print("6. Fixed operational_split_pane_view.dart")

# 7. Remove unnecessary duplicate imports
files_to_clean = [
    ("frontend/lib/features/operational_dashboard/widgets/operational_control_bar.dart", [
        "import '../../../core/widgets/app_shimmer_skeleton.dart';\n",
        "import '../../../core/widgets/searchable_dropdown_field.dart';\n",
    ]),
    ("frontend/lib/features/operational_dashboard/widgets/operational_daily_checkins_card.dart", [
        "import '../../../../core/widgets/copyable_data_helper.dart';\n",
    ]),
    ("frontend/lib/features/operational_dashboard/widgets/operational_lifecycle_board_summary_card.dart", [
        "import '../../../../core/widgets/app_shimmer_skeleton.dart';\n",
    ]),
    ("frontend/lib/features/operational_dashboard/widgets/operational_linked_tasks_section.dart", [
        "import '../../../core/widgets/copyable_data_helper.dart';\n",
    ]),
    ("frontend/lib/features/operational_dashboard/widgets/operational_next_step_card.dart", [
        "import '../../../../core/widgets/copyable_data_helper.dart';\n",
    ]),
    ("frontend/lib/features/operational_dashboard/widgets/operational_quick_actions_bar.dart", [
        "import '../../../../core/widgets/directional_icon.dart';\n",
        "import '../../../../core/widgets/universal_entity_extractor_dialog.dart';\n",
    ]),
]

for file_path, imports_to_remove in files_to_clean:
    p = Path(file_path)
    if p.exists():
        content = p.read_text(encoding="utf-8")
        for imp in imports_to_remove:
            content = content.replace(imp, "")
        p.write_text(content, encoding="utf-8")
        print(f"Cleaned imports in {file_path}")
