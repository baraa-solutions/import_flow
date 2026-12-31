import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../localization/api_error_text.dart';
import '../localization/app_localizations.dart';
import '../services/record_lock_service.dart';
import '../theme/app_theme.dart';
import '../theme/density_provider.dart';
import 'app_confirm_dialog.dart';
import 'buttons/app_button.dart';
import 'permission_gate.dart';

/// Shared RTL-safe banner communicating pessimistic record edit-lock status:
/// - Locked by another user: editor name, lock timestamp, read-only badge, and
///   ADMIN-only Force Unlock action gated by `records.force_unlock`.
/// - Idle warning (minute 13): remaining time warning + "Keep editing" action.
/// - Expired (minute 15 or revoked): read-only badge + optional reload/retry.
class RecordEditLockBanner extends ConsumerWidget {
  final RecordLockKey? lockKey;
  final RecordLockState? lockState;
  final Future<bool> Function(String? reason)? onForceUnlock;
  final VoidCallback? onKeepEditing;
  final VoidCallback? onRetryAcquire;
  final bool requireForceUnlockReason;
  final String? defaultForceUnlockReason;

  const RecordEditLockBanner({
    super.key,
    required RecordLockKey this.lockKey,
    this.onForceUnlock,
    this.onKeepEditing,
    this.onRetryAcquire,
    this.requireForceUnlockReason = false,
    this.defaultForceUnlockReason,
  }) : lockState = null;

  /// Controlled constructor for screens or tests that pass [lockState] directly.
  const RecordEditLockBanner.fromState({
    super.key,
    required RecordLockState this.lockState,
    this.lockKey,
    this.onForceUnlock,
    this.onKeepEditing,
    this.onRetryAcquire,
    this.requireForceUnlockReason = false,
    this.defaultForceUnlockReason,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final providedState = lockState;
    final key = lockKey;
    final RecordLockState effectiveState = providedState ??
        (key != null
            ? ref.watch(recordLockControllerProvider(key))
            : const RecordLockState());

    if (effectiveState.status != RecordLockStatus.lockedByOther &&
        effectiveState.status != RecordLockStatus.idleWarning &&
        effectiveState.status != RecordLockStatus.expired) {
      return const SizedBox.shrink();
    }

    final isArabic = Localizations.localeOf(context).languageCode == 'ar';
    final density = ref.watch(displayDensityProvider);
    final isDark = AppTheme.isDark(context);

    final AppSeverity severity;
    final IconData icon;
    switch (effectiveState.status) {
      case RecordLockStatus.lockedByOther:
        severity = AppSeverity.warning;
        icon = Icons.lock_outline_rounded;
      case RecordLockStatus.idleWarning:
        severity = AppSeverity.warning;
        icon = Icons.hourglass_bottom_rounded;
      case RecordLockStatus.expired:
        severity = AppSeverity.danger;
        icon = Icons.lock_clock_outlined;
      default:
        return const SizedBox.shrink();
    }

    final bgColor = AppTheme.severityBackgroundOf(context, severity);
    final fgColor = AppTheme.severityForegroundOf(context, severity);
    final accentColor = AppTheme.severityColor(severity, dark: isDark);
    final fontSize = DisplayDensityMode.clampFontSize(
      density == DisplayDensityMode.ultraCompact ? 11.5 : 12.5,
    );
    final badgeFontSize = DisplayDensityMode.clampFontSize(11.0);

    final messageText = _buildMessage(effectiveState, isArabic: isArabic);
    final metaText = _buildMeta(effectiveState, isArabic: isArabic);

    return SelectionArea(
      child: Container(
        key: const Key('record_edit_lock_banner'),
        width: double.infinity,
        padding: const EdgeInsetsDirectional.fromSTEB(14, 9, 14, 9),
        decoration: BoxDecoration(
          color: bgColor,
          border: BorderDirectional(
            start: BorderSide(color: accentColor, width: 4),
            bottom: BorderSide(color: accentColor.withValues(alpha: 0.35)),
          ),
        ),
        child: Wrap(
          alignment: WrapAlignment.spaceBetween,
          crossAxisAlignment: WrapCrossAlignment.center,
          spacing: 12,
          runSpacing: 8,
          children: [
            ConstrainedBox(
              constraints: const BoxConstraints(minWidth: 220, maxWidth: 900),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.center,
                children: [
                  Icon(icon, color: fgColor, size: density.buttonIconSize),
                  const SizedBox(width: 10),
                  Flexible(
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          messageText,
                          style: TextStyle(
                            color: fgColor,
                            fontSize: fontSize,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        if (metaText != null) ...[
                          const SizedBox(height: 2),
                          Text(
                            metaText,
                            style: TextStyle(
                              color: fgColor.withValues(alpha: 0.9),
                              fontSize: DisplayDensityMode.clampFontSize(fontSize - 1.0),
                              fontWeight: FontWeight.w500,
                            ),
                          ),
                        ],
                      ],
                    ),
                  ),
                ],
              ),
            ),
            Wrap(
              crossAxisAlignment: WrapCrossAlignment.center,
              spacing: 8,
              runSpacing: 6,
              children: [
                if (effectiveState.isReadOnly)
                  _ReadOnlyBadge(
                    label: isArabic ? 'للقراءة فقط' : 'Read-only',
                    color: fgColor,
                    accentColor: accentColor,
                    fontSize: badgeFontSize,
                  ),
                if (effectiveState.isIdleWarning)
                  AppButton(
                    key: const Key('record_lock_keep_editing_btn'),
                    label: isArabic ? 'متابعة التعديل' : 'Keep Editing',
                    variant: AppButtonVariant.warning,
                    size: AppButtonSize.small,
                    icon: Icons.play_arrow_rounded,
                    onPressed: onKeepEditing ??
                        (lockKey != null
                            ? () => ref
                                .read(recordLockControllerProvider(lockKey!).notifier)
                                .recordUserActivity(sendImmediateHeartbeat: true)
                            : null),
                  ),
                if (effectiveState.isExpired && onRetryAcquire != null)
                  AppButton(
                    key: const Key('record_lock_retry_btn'),
                    label: isArabic ? 'إعادة فتح التعديل' : 'Re-acquire Lock',
                    variant: AppButtonVariant.danger,
                    size: AppButtonSize.small,
                    icon: Icons.lock_open_rounded,
                    onPressed: onRetryAcquire,
                  ),
                if (effectiveState.isLockedByOther)
                  PermissionGate(
                    code: RecordLockConstants.forceUnlockPermission,
                    child: AppButton(
                      key: const Key('record_lock_force_unlock_btn'),
                      label: isArabic ? 'فك القفل إجبارياً' : 'Force Unlock',
                      variant: AppButtonVariant.danger,
                      size: AppButtonSize.small,
                      icon: Icons.lock_open_rounded,
                      isLoading: effectiveState.isSubmittingForceUnlock,
                      onPressed: () => _handleForceUnlock(
                        context,
                        ref,
                        effectiveState,
                        isArabic: isArabic,
                      ),
                    ),
                  ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  /// Localized label for a record currently held by another editor.
  static String formatOpenForEditingMessage({
    required bool isArabic,
    required String user,
    String? lockedAt,
  }) {
    final trimmedTime = lockedAt?.trim();
    if (trimmedTime != null && trimmedTime.isNotEmpty) {
      return isArabic
          ? 'مفتوح للتعديل بواسطة $user منذ $trimmedTime'
          : 'Open for editing by $user since $trimmedTime';
    }
    return isArabic
        ? 'مفتوح للتعديل بواسطة $user'
        : 'Open for editing by $user';
  }

  String _buildMessage(RecordLockState state, {required bool isArabic}) {
    switch (state.status) {
      case RecordLockStatus.lockedByOther:
        final holder = state.lock?.displayLockedBy(isArabic: isArabic) ??
            (isArabic ? 'مستخدم آخر' : 'Another user');
        return formatOpenForEditingMessage(
          isArabic: isArabic,
          user: holder,
        );
      case RecordLockStatus.idleWarning:
        final remainingMinutes = _formatRemainingMinutes(state.remainingUntilTimeout);
        return isArabic
            ? 'تنبيه عدم نشاط: سيتم تحرير قفل التعديل تلقائياً خلال $remainingMinutes دقيقة'
            : 'Inactivity warning: your edit lock will be released automatically in $remainingMinutes min';
      case RecordLockStatus.expired:
        return isArabic
            ? 'انتهت صلاحية قفل التعديل بسبب عدم النشاط أو انتهاء المهلة'
            : 'Your edit lock has expired due to inactivity or timeout';
      default:
        return '';
    }
  }

  String? _buildMeta(RecordLockState state, {required bool isArabic}) {
    if (state.status == RecordLockStatus.lockedByOther) {
      final formattedTime = _formatLockTime(state.lock?.lockedAt);
      if (formattedTime == null) return null;
      return isArabic ? 'وقت القفل: $formattedTime' : 'Locked at: $formattedTime';
    }
    if (state.status == RecordLockStatus.idleWarning) {
      return isArabic
          ? 'حرك المؤشر أو اضغط "متابعة التعديل" للحفاظ على القفل'
          : 'Interact with the form or click "Keep Editing" to maintain your lock';
    }
    if (state.status == RecordLockStatus.expired) {
      return isArabic
          ? 'تم تحويل الشاشة إلى وضع القراءة فقط لحماية البيانات'
          : 'Switched to read-only mode to protect data integrity';
    }
    return null;
  }

  String _formatRemainingMinutes(Duration? remaining) {
    if (remaining == null) return '2';
    final totalSeconds = remaining.inSeconds;
    if (totalSeconds <= 0) return '0';
    final mins = (totalSeconds / 60).ceil();
    return mins.toString();
  }

  String? _formatLockTime(DateTime? dt) {
    if (dt == null) return null;
    final local = dt.toLocal();
    final y = local.year.toString().padLeft(4, '0');
    final m = local.month.toString().padLeft(2, '0');
    final d = local.day.toString().padLeft(2, '0');
    final h = local.hour.toString().padLeft(2, '0');
    final min = local.minute.toString().padLeft(2, '0');
    return '$y-$m-$d $h:$min';
  }

  Future<void> _handleForceUnlock(
    BuildContext context,
    WidgetRef ref,
    RecordLockState effectiveState, {
    required bool isArabic,
  }) async {
    final holder = effectiveState.lock?.displayLockedBy(isArabic: isArabic) ??
        (isArabic ? 'مستخدم آخر' : 'Another user');

    final confirmed = await AppConfirmDialog.show(
      context,
      title: isArabic ? 'تأكيد فك القفل إجبارياً' : 'Confirm Force Unlock',
      message: isArabic
          ? 'هل أنت متأكد من فك قفل التعديل الخاص بـ ($holder)؟ قد يؤدي ذلك إلى فقدان أي تغييرات غير محفوظة لديه.'
          : 'Are you sure you want to force unlock the edit lock held by ($holder)? Any unsaved changes by that user may be lost.',
      confirmLabel: isArabic ? 'فك القفل' : 'Force Unlock',
      cancelLabel: isArabic ? 'إلغاء' : 'Cancel',
      confirmVariant: AppButtonVariant.danger,
      icon: Icons.lock_open_rounded,
    );
    if (!confirmed || !context.mounted) return;

    String? reason = defaultForceUnlockReason;
    if (requireForceUnlockReason) {
      reason = await _showReasonDialog(context, isArabic: isArabic);
      if (reason == null || !context.mounted) return;
    } else if (reason == null || reason.trim().isEmpty) {
      reason = isArabic ? 'فك قفل إداري' : 'Administrative force unlock';
    }

    try {
      final callback = onForceUnlock;
      if (callback != null) {
        await callback(reason);
      } else if (lockKey != null) {
        await ref
            .read(recordLockControllerProvider(lockKey!).notifier)
            .forceUnlock(reason: reason);
      }
      if (!context.mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            isArabic
                ? 'تم فك قفل السجل بنجاح.'
                : 'Record lock released successfully.',
          ),
          backgroundColor: AppTheme.emerald,
        ),
      );
    } catch (error) {
      if (!context.mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(ApiErrorText.of(context.l10n, error)),
          backgroundColor: AppTheme.crimson,
        ),
      );
    }
  }

  Future<String?> _showReasonDialog(
    BuildContext context, {
    required bool isArabic,
  }) async {
    final formKey = GlobalKey<FormState>();
    final controller = TextEditingController();
    try {
      return await showDialog<String>(
        context: context,
        barrierDismissible: true,
        builder: (ctx) {
          return Dialog(
            backgroundColor: AppTheme.surfaceOf(ctx),
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(AppTheme.radiusLg),
            ),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 420),
              child: Padding(
                padding: const EdgeInsets.all(20),
                child: Form(
                  key: formKey,
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Text(
                        isArabic ? 'سبب فك القفل' : 'Force Unlock Reason',
                        style: TextStyle(
                          fontSize: 15,
                          fontWeight: FontWeight.w700,
                          color: AppTheme.textPrimaryOf(ctx),
                        ),
                      ),
                      const SizedBox(height: 12),
                      TextFormField(
                        controller: controller,
                        autofocus: true,
                        maxLines: 3,
                        decoration: InputDecoration(
                          hintText: isArabic
                              ? 'اكتب سبب فك القفل الإداري...'
                              : 'Enter reason for administrative unlock...',
                          border: OutlineInputBorder(
                            borderRadius: BorderRadius.circular(AppTheme.radiusMd),
                          ),
                        ),
                        validator: (val) {
                          if (val == null || val.trim().isEmpty) {
                            return isArabic
                                ? 'السبب مطلوب'
                                : 'Reason is required';
                          }
                          return null;
                        },
                      ),
                      const SizedBox(height: 16),
                      Row(
                        mainAxisAlignment: MainAxisAlignment.end,
                        children: [
                          AppButton(
                            label: isArabic ? 'إلغاء' : 'Cancel',
                            variant: AppButtonVariant.secondary,
                            size: AppButtonSize.small,
                            onPressed: () => Navigator.of(ctx).pop(null),
                          ),
                          const SizedBox(width: 8),
                          AppButton(
                            label: isArabic ? 'تأكيد' : 'Confirm',
                            variant: AppButtonVariant.danger,
                            size: AppButtonSize.small,
                            onPressed: () {
                              if (formKey.currentState?.validate() ?? false) {
                                Navigator.of(ctx).pop(controller.text.trim());
                              }
                            },
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
              ),
            ),
          );
        },
      );
    } finally {
      controller.dispose();
    }
  }
}

/// Wraps a lock-protected form/dialog so pointer interactions automatically
/// call [RecordLockController.recordUserActivity] (preventing false minute-15
/// idle expiration while the user is actively editing).
class RecordLockActivityScope extends ConsumerWidget {
  final RecordLockKey? lockKey;
  final Widget child;

  const RecordLockActivityScope({
    super.key,
    required this.lockKey,
    required this.child,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final lk = lockKey;
    if (lk == null) return child;
    return Listener(
      behavior: HitTestBehavior.translucent,
      onPointerDown: (_) =>
          ref.read(recordLockControllerProvider(lk).notifier).recordUserActivity(),
      child: child,
    );
  }
}

class _ReadOnlyBadge extends StatelessWidget {
  final String label;
  final Color color;
  final Color accentColor;
  final double fontSize;

  const _ReadOnlyBadge({
    required this.label,
    required this.color,
    required this.accentColor,
    required this.fontSize,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      key: const Key('record_lock_read_only_badge'),
      padding: const EdgeInsetsDirectional.fromSTEB(8, 4, 8, 4),
      decoration: BoxDecoration(
        color: accentColor.withValues(alpha: 0.14),
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: accentColor.withValues(alpha: 0.45)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(Icons.visibility_outlined, size: 14, color: color),
          const SizedBox(width: 5),
          Text(
            label,
            style: TextStyle(
              color: color,
              fontSize: fontSize,
              fontWeight: FontWeight.w700,
            ),
          ),
        ],
      ),
    );
  }
}
