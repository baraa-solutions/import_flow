import 'package:flutter/material.dart';

import '../localization/app_localizations.dart';
import '../theme/app_theme.dart';
import 'app_status_badge.dart';
import 'buttons/app_button.dart';
import 'copyable_data_helper.dart';

/// Displays a verified/unverified party row inside the smart upload preview.
class SmartUploadEntityVerificationRow extends StatelessWidget {
  final IconData icon;
  final String label;
  final String entityName;
  final bool isVerified;
  final String? entityCode;
  final String verifiedTooltip;
  final String unverifiedTooltip;
  final VoidCallback? onRegisterTap;

  const SmartUploadEntityVerificationRow({
    super.key,
    required this.icon,
    required this.label,
    required this.entityName,
    required this.isVerified,
    this.entityCode,
    required this.verifiedTooltip,
    required this.unverifiedTooltip,
    this.onRegisterTap,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final severity = isVerified ? AppSeverity.success : AppSeverity.danger;
    final badgeFg = AppTheme.severityForegroundOf(context, severity);
    final badgeBg = AppTheme.severityBackgroundOf(context, severity);
    final badgeIcon = isVerified ? Icons.check_circle_rounded : Icons.cancel_rounded;
    final badgeLabel = isVerified ? l.partyConfirmed : l.partyUnconfirmed;
    final tooltip = isVerified ? verifiedTooltip : unverifiedTooltip;

    return Tooltip(
      message: tooltip,
      child: Container(
        padding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 7),
        decoration: BoxDecoration(
          color: badgeBg,
          borderRadius: BorderRadius.circular(AppTheme.radiusMd),
          border: Border.all(color: badgeFg.withValues(alpha: 0.3)),
        ),
        child: Row(
          children: [
            Icon(icon, size: 16, color: badgeFg),
            const SizedBox(width: 8),
            SizedBox(
              width: 108,
              child: Text(
                label,
                style: TextStyle(
                  fontSize: 11.5,
                  fontWeight: FontWeight.bold,
                  color: AppTheme.textPrimaryOf(context),
                ),
              ),
            ),
            const SizedBox(width: 4),
            Expanded(
              child: Text(
                entityName,
                style: TextStyle(
                  fontSize: 11.5,
                  color: AppTheme.textPrimaryOf(context),
                ),
                overflow: TextOverflow.ellipsis,
              ),
            ),
            if (entityName.isNotEmpty && entityName != '—') ...[
              const SizedBox(width: 4),
              IconButton(
                icon: Icon(
                  Icons.copy_rounded,
                  size: 14,
                  color: AppTheme.textMutedOf(context),
                ),
                tooltip: l.smartUploadCopyNameTooltip,
                visualDensity: VisualDensity.compact,
                padding: EdgeInsets.zero,
                constraints: const BoxConstraints(),
                onPressed: () => CopyHelper.copy(context, entityName),
              ),
            ],
            const SizedBox(width: 8),
            AppStatusBadge(
              label: badgeLabel,
              severity: severity,
              icon: badgeIcon,
              size: AppStatusBadgeSize.medium,
            ),
            if (!isVerified && onRegisterTap != null) ...[
              const SizedBox(width: 6),
              AppButton(
                label: l.smartUploadRegisterBtn,
                variant: AppButtonVariant.saveDraft,
                size: AppButtonSize.small,
                icon: Icons.add_rounded,
                onPressed: onRegisterTap,
              ),
            ],
          ],
        ),
      ),
    );
  }
}

/// Displays a single extracted key/value field row with copy, edit, and delete actions.
class SmartUploadFieldRow extends StatelessWidget {
  final String? fieldKey;
  final String label;
  final String value;
  final bool isCustom;
  final bool canCopyOrEdit;
  final VoidCallback? onEdit;
  final VoidCallback? onRemove;

  const SmartUploadFieldRow({
    super.key,
    this.fieldKey,
    required this.label,
    required this.value,
    this.isCustom = false,
    this.canCopyOrEdit = true,
    this.onEdit,
    this.onRemove,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final bgColor = isCustom
        ? AppTheme.severityBackgroundOf(context, AppSeverity.info)
        : AppTheme.surfaceAltOf(context);
    final borderColor = isCustom
        ? AppTheme.cobaltBorder
        : AppTheme.borderOf(context);
    final labelColor = isCustom
        ? AppTheme.cobaltTextOf(context)
        : AppTheme.textPrimaryOf(context);

    return Container(
      margin: const EdgeInsetsDirectional.symmetric(vertical: 2.5),
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(
        color: bgColor,
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: borderColor),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.center,
        children: [
          SizedBox(
            width: 180,
            child: Row(
              children: [
                if (isCustom)
                  Padding(
                    padding: const EdgeInsetsDirectional.only(end: 4),
                    child: Icon(
                      Icons.star_rounded,
                      size: 13,
                      color: AppTheme.cobaltTextOf(context),
                    ),
                  ),
                Expanded(
                  child: Text(
                    label,
                    style: TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.w600,
                      color: labelColor,
                    ),
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              value,
              style: TextStyle(
                fontSize: 12,
                color: AppTheme.textPrimaryOf(context),
                fontWeight: isCustom ? FontWeight.w500 : FontWeight.normal,
              ),
            ),
          ),
          if (canCopyOrEdit && value.isNotEmpty && value != '—') ...[
            const SizedBox(width: 4),
            IconButton(
              icon: Icon(
                Icons.copy_rounded,
                size: 15,
                color: AppTheme.textMutedOf(context),
              ),
              tooltip: l.copyValue,
              visualDensity: VisualDensity.compact,
              padding: EdgeInsets.zero,
              constraints: const BoxConstraints(),
              onPressed: () => CopyHelper.copy(context, value),
            ),
          ],
          if (onEdit != null && canCopyOrEdit)
            IconButton(
              icon: Icon(
                Icons.edit_outlined,
                size: 16,
                color: AppTheme.cobaltTextOf(context),
              ),
              tooltip: l.smartUploadEditFieldTooltip,
              visualDensity: VisualDensity.compact,
              padding: EdgeInsets.zero,
              constraints: const BoxConstraints(),
              onPressed: onEdit,
            ),
          if (onRemove != null && isCustom) ...[
            const SizedBox(width: 6),
            IconButton(
              icon: Icon(
                Icons.delete_outline,
                size: 16,
                color: AppTheme.crimsonTextOf(context),
              ),
              tooltip: l.smartUploadDeleteFieldTooltip,
              visualDensity: VisualDensity.compact,
              padding: EdgeInsets.zero,
              constraints: const BoxConstraints(),
              onPressed: onRemove,
            ),
          ],
        ],
      ),
    );
  }
}
