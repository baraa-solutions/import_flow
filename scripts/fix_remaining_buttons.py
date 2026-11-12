import re
from pathlib import Path

# 1. step_config_management_screen.dart
p1 = Path("frontend/lib/features/lifecycle_board/screens/step_config_management_screen.dart")
c1 = p1.read_text(encoding="utf-8")
if "import '../../../core/widgets/widgets.dart';" not in c1:
    c1 = "import '../../../core/widgets/widgets.dart';\n" + c1
old_btn1 = """            ElevatedButton.icon(
              onPressed: () => notifier.fetchConfigs(),
              icon: const Icon(Icons.refresh_rounded),
              label: Text(l.retry),
            ),"""
new_btn1 = """            AppButton(
              variant: AppButtonVariant.primary,
              size: AppButtonSize.small,
              onPressed: () => notifier.fetchConfigs(),
              icon: Icons.refresh_rounded,
              label: l.retry,
            ),"""
c1 = c1.replace(old_btn1, new_btn1)
c1 = c1.replace("color: Colors.red", "color: AppTheme.crimson")
c1 = c1.replace("color: Colors.grey", "color: AppTheme.textMuted")
c1 = c1.replace("color: Colors.white", "color: AppTheme.white")
p1.write_text(c1, encoding="utf-8")
print("1. Fixed step_config_management_screen.dart")

# 2. step_config_access_denied_view.dart
p2 = Path("frontend/lib/features/lifecycle_board/widgets/step_config_access_denied_view.dart")
c2 = p2.read_text(encoding="utf-8")
if "import '../../../core/widgets/widgets.dart';" not in c2:
    c2 = "import '../../../core/widgets/widgets.dart';\n" + c2
old_btn2 = """              ElevatedButton.icon(
                onPressed: () {
                  ref.read(authProvider.notifier).switchDemoRole('MANAGER');
                },
                icon: const Icon(Icons.swap_horiz_rounded, size: 18),
                label: Text(l.stepConfigDemoSwitchBtn),
                style: ElevatedButton.styleFrom(
                  backgroundColor: AppTheme.flatCobalt,
                  foregroundColor: Colors.white,
                  padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 12),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(8),
                  ),
                ),
              ),"""
new_btn2 = """              AppButton(
                variant: AppButtonVariant.primary,
                size: AppButtonSize.medium,
                onPressed: () {
                  ref.read(authProvider.notifier).switchDemoRole('MANAGER');
                },
                icon: Icons.swap_horiz_rounded,
                label: l.stepConfigDemoSwitchBtn,
              ),"""
c2 = c2.replace(old_btn2, new_btn2)
p2.write_text(c2, encoding="utf-8")
print("2. Fixed step_config_access_denied_view.dart")

# 3. step_config_audit_history_dialog.dart
p3 = Path("frontend/lib/features/lifecycle_board/widgets/step_config_audit_history_dialog.dart")
c3 = p3.read_text(encoding="utf-8")
if "import '../../../core/widgets/widgets.dart';" not in c3:
    c3 = "import '../../../core/widgets/widgets.dart';\n" + c3
old_btn3 = """          TextButton(
            onPressed: () => Navigator.of(context).pop(),
            child: Text(l.stepConfigAuditCloseBtn),
          ),"""
new_btn3 = """          AppButton(
            variant: AppButtonVariant.outline,
            size: AppButtonSize.small,
            onPressed: () => Navigator.of(context).pop(),
            label: l.stepConfigAuditCloseBtn,
          ),"""
c3 = c3.replace(old_btn3, new_btn3)
p3.write_text(c3, encoding="utf-8")
print("3. Fixed step_config_audit_history_dialog.dart")

# 4. step_config_edit_dialog.dart
p4 = Path("frontend/lib/features/lifecycle_board/widgets/step_config_edit_dialog.dart")
c4 = p4.read_text(encoding="utf-8")
if "import '../../../core/widgets/widgets.dart';" not in c4:
    c4 = "import '../../../core/widgets/widgets.dart';\n" + c4

old_btns4 = """        actions: [
          TextButton(
            onPressed: isSaving ? null : () => Navigator.of(context).pop(),
            child: Text(l.stepConfigDialogCancelBtn),
          ),
          ElevatedButton.icon(
            onPressed: isSaving
                ? null
                : () async {
                    if (!_formKey.currentState!.validate()) return;
                    final nav = Navigator.of(context);
                    await ref
                        .read(stepConfigNotifierProvider.notifier)
                        .updateConfig(widget.config.stepCode, _buildPayload());
                    nav.pop();
                  },
            style: ElevatedButton.styleFrom(
              backgroundColor: AppTheme.flatCobalt,
              foregroundColor: Colors.white,
              padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 10),
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(6),
              ),
            ),
            icon: isSaving
                ? const SizedBox(
                    width: 16,
                    height: 16,
                    child: CircularProgressIndicator(
                      strokeWidth: 2,
                      color: Colors.white,
                    ),
                  )
                : const Icon(Icons.save_rounded, size: 16),
            label: Text(
              isSaving
                  ? l.stepConfigDialogSavingBtn
                  : l.stepConfigDialogSaveBtn,
            ),
          ),
        ],"""

new_btns4 = """        actions: [
          AppButton(
            variant: AppButtonVariant.outline,
            size: AppButtonSize.small,
            onPressed: isSaving ? null : () => Navigator.of(context).pop(),
            label: l.stepConfigDialogCancelBtn,
          ),
          AppButton(
            variant: AppButtonVariant.primary,
            size: AppButtonSize.small,
            isLoading: isSaving,
            icon: Icons.save_rounded,
            onPressed: isSaving
                ? null
                : () async {
                    if (!_formKey.currentState!.validate()) return;
                    final nav = Navigator.of(context);
                    await ref
                        .read(stepConfigNotifierProvider.notifier)
                        .updateConfig(widget.config.stepCode, _buildPayload());
                    nav.pop();
                  },
            label: isSaving
                ? l.stepConfigDialogSavingBtn
                : l.stepConfigDialogSaveBtn,
          ),
        ],"""
c4 = c4.replace(old_btns4, new_btns4)
p4.write_text(c4, encoding="utf-8")
print("4. Fixed step_config_edit_dialog.dart")

# 5. step_config_filter_bar.dart
p5 = Path("frontend/lib/features/lifecycle_board/widgets/step_config_filter_bar.dart")
c5 = p5.read_text(encoding="utf-8")
if "import '../../../core/widgets/widgets.dart';" not in c5:
    c5 = "import '../../../core/widgets/widgets.dart';\n" + c5

c5 = re.sub(r'OutlinedButton\.icon\(\s*onPressed:\s*onExportTsv,\s*icon:[^,]+,\s*label:[^,]+,\s*style:\s*OutlinedButton\.styleFrom\([^)]+\),\s*\)',
            """AppButton(
                variant: AppButtonVariant.outline,
                size: AppButtonSize.small,
                icon: Icons.table_view_rounded,
                label: l.stepConfigExportTsvBtn,
                onPressed: onExportTsv,
              )""", c5)

c5 = re.sub(r'OutlinedButton\.icon\(\s*onPressed:\s*onAuditHistory,\s*icon:[^,]+,\s*label:[^,]+,\s*style:\s*OutlinedButton\.styleFrom\([^)]+\),\s*\)',
            """AppButton(
                variant: AppButtonVariant.outline,
                size: AppButtonSize.small,
                icon: Icons.history_rounded,
                label: l.stepConfigAuditBtn,
                onPressed: onAuditHistory,
              )""", c5)

c5 = re.sub(r'ElevatedButton\.icon\(\s*onPressed:\s*onExportCsv,\s*icon:[^,]+,\s*label:[^,]+,\s*style:\s*ElevatedButton\.styleFrom\([^)]+\),\s*\)',
            """AppButton(
                variant: AppButtonVariant.secondary,
                size: AppButtonSize.small,
                icon: Icons.file_download_outlined,
                label: l.stepConfigExportCsvBtn,
                onPressed: onExportCsv,
              )""", c5)

c5 = re.sub(r'ElevatedButton\.icon\(\s*onPressed:\s*onExportPdf,\s*icon:[^,]+,\s*label:[^,]+,\s*style:\s*ElevatedButton\.styleFrom\([^)]+\),\s*\)',
            """AppButton(
                variant: AppButtonVariant.primary,
                size: AppButtonSize.small,
                icon: Icons.picture_as_pdf_outlined,
                label: l.stepConfigExportPdfBtn,
                onPressed: onExportPdf,
              )""", c5)

p5.write_text(c5, encoding="utf-8")
print("5. Fixed step_config_filter_bar.dart")
