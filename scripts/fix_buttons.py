import re
from pathlib import Path

def replace_in_file(path, old, new):
    p = Path(path)
    if not p.exists():
        print(f"File not found: {path}")
        return False
    content = p.read_text(encoding="utf-8")
    if old in content:
        p.write_text(content.replace(old, new), encoding="utf-8")
        print(f"Successfully replaced in {path}")
        return True
    else:
        print(f"Old text not found in {path}")
        return False

# 1. step_action_dialog_handlers.dart
handlers_path = "frontend/lib/features/lifecycle_board/widgets/step_action/step_action_dialog_handlers.dart"
content = Path(handlers_path).read_text(encoding="utf-8")
if "import '../../../../core/widgets/widgets.dart';" not in content:
    content = content.replace(
        "import '../../../../core/widgets/copyable_data_helper.dart';",
        "import '../../../../core/widgets/copyable_data_helper.dart';\nimport '../../../../core/widgets/widgets.dart';"
    )

old_skip = """            actions: [
              TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(l10n.cancel)),
              ElevatedButton.icon(
                style: ElevatedButton.styleFrom(backgroundColor: AppTheme.orange),
                onPressed: () {
                  if (formKey.currentState!.validate()) {
                    Navigator.pop(ctx, true);
                  }
                },
                icon: const Icon(Icons.fast_forward_rounded, color: Colors.white, size: 18),
                label: Text(l10n.confirmSkipAndAdvanceBtn, style: const TextStyle(color: Colors.white, fontWeight: FontWeight.bold)),
              ),
            ],"""

new_skip = """            actions: [
              AppButton(
                variant: AppButtonVariant.outline,
                size: AppButtonSize.small,
                onPressed: () => Navigator.pop(ctx, false),
                label: l10n.cancel,
              ),
              AppButton(
                variant: AppButtonVariant.outline,
                size: AppButtonSize.small,
                icon: Icons.fast_forward_rounded,
                onPressed: () {
                  if (formKey.currentState!.validate()) {
                    Navigator.pop(ctx, true);
                  }
                },
                label: l10n.confirmSkipAndAdvanceBtn,
              ),
            ],"""

old_hold = """              actions: [
                TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(l10n.cancel)),
                ElevatedButton.icon(
                  style: ElevatedButton.styleFrom(backgroundColor: AppTheme.crimson),
                  onPressed: () {
                    if (formKey.currentState!.validate()) {
                      Navigator.pop(ctx, true);
                    }
                  },
                  icon: const Icon(Icons.pause_circle_filled_rounded, color: Colors.white, size: 18),
                  label: Text(l10n.confirmHoldBtn, style: const TextStyle(color: Colors.white, fontWeight: FontWeight.bold)),
                ),
              ],"""

new_hold = """              actions: [
                AppButton(
                  variant: AppButtonVariant.outline,
                  size: AppButtonSize.small,
                  onPressed: () => Navigator.pop(ctx, false),
                  label: l10n.cancel,
                ),
                AppButton(
                  variant: AppButtonVariant.danger,
                  size: AppButtonSize.small,
                  icon: Icons.pause_circle_filled_rounded,
                  onPressed: () {
                    if (formKey.currentState!.validate()) {
                      Navigator.pop(ctx, true);
                    }
                  },
                  label: l10n.confirmHoldBtn,
                ),
              ],"""

content = content.replace(old_skip, new_skip).replace(old_hold, new_hold)
Path(handlers_path).write_text(content, encoding="utf-8")
print("Updated step_action_dialog_handlers.dart")
