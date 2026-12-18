import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../models/import_company_model.dart';

enum GoeicPillStatus { valid, grace, expired, inProgress, inactive }

class GoeicStatusPillsHeader extends StatelessWidget {
  final ImportCompanyModel company;
  final void Function(String pillType)? onPillTap;

  const GoeicStatusPillsHeader({
    super.key,
    required this.company,
    this.onPillTap,
  });

  static GoeicPillStatus resolveStatus({
    required bool isRegistered,
    required String? status,
    required int? daysRemaining,
  }) {
    if (status?.toUpperCase() == 'IN_PROGRESS') return GoeicPillStatus.inProgress;
    if (!isRegistered) return GoeicPillStatus.inactive;
    if (daysRemaining == null) return GoeicPillStatus.valid;
    if (daysRemaining < 0) return GoeicPillStatus.expired;
    if (daysRemaining <= 30) return GoeicPillStatus.grace;
    return GoeicPillStatus.valid;
  }

  static Color statusColor(GoeicPillStatus status) {
    switch (status) {
      case GoeicPillStatus.valid:
        return AppTheme.emerald;
      case GoeicPillStatus.grace:
        return AppTheme.orange;
      case GoeicPillStatus.expired:
        return AppTheme.crimson;
      case GoeicPillStatus.inProgress:
        return AppTheme.cobalt;
      case GoeicPillStatus.inactive:
        return AppTheme.textSecondary;
    }
  }

  static IconData statusIcon(GoeicPillStatus status) {
    switch (status) {
      case GoeicPillStatus.valid:
        return Icons.check_circle_outline_rounded;
      case GoeicPillStatus.grace:
        return Icons.warning_amber_rounded;
      case GoeicPillStatus.expired:
        return Icons.cancel_outlined;
      case GoeicPillStatus.inProgress:
        return Icons.hourglass_top_rounded;
      case GoeicPillStatus.inactive:
        return Icons.remove_circle_outline_rounded;
    }
  }

  Widget _buildPill(
    BuildContext context, {
    required String pillKey,
    required String label,
    required GoeicPillStatus status,
    required int? daysRemaining,
    required IconData defaultIcon,
  }) {
    final isArabic = context.l10n.isArabic;
    final color = statusColor(status);
    final icon = statusIcon(status);

    String statusText;
    switch (status) {
      case GoeicPillStatus.valid:
        statusText = daysRemaining != null
            ? (isArabic ? 'سارٍ ($daysRemaining يوم)' : 'Valid (${daysRemaining}d)')
            : (isArabic ? 'سارٍ' : 'Valid');
      case GoeicPillStatus.grace:
        statusText = daysRemaining != null
            ? (isArabic ? 'مهلة تجديد ($daysRemaining يوم)' : 'Grace (${daysRemaining}d)')
            : (isArabic ? 'مهلة تجديد' : 'Renewal Due');
      case GoeicPillStatus.expired:
        statusText = isArabic ? 'منتهي الصلاحية' : 'Expired';
      case GoeicPillStatus.inProgress:
        statusText = isArabic ? 'قيد التسجيل' : 'In Progress';
      case GoeicPillStatus.inactive:
        statusText = isArabic ? 'غير مسجل' : 'Not Required';
    }

    return Tooltip(
      message: '$label: $statusText',
      child: Material(
        color: AppTheme.transparent,
        child: InkWell(
          onTap: onPillTap != null ? () => onPillTap!(pillKey) : null,
          borderRadius: BorderRadius.circular(20),
          child: Container(
            padding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 5),
            decoration: BoxDecoration(
              color: color.withValues(alpha: 0.10),
              borderRadius: BorderRadius.circular(20),
              border: Border.all(color: color.withValues(alpha: 0.5), width: 1.2),
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(icon, size: 14, color: color),
                const SizedBox(width: 6),
                Text(
                  label,
                  style: TextStyle(
                    fontSize: 11.5,
                    fontWeight: FontWeight.bold,
                    color: color,
                  ),
                ),
                const SizedBox(width: 6),
                Container(
                  padding: const EdgeInsetsDirectional.symmetric(horizontal: 6, vertical: 2),
                  decoration: BoxDecoration(
                    color: color.withValues(alpha: 0.18),
                    borderRadius: BorderRadius.circular(10),
                  ),
                  child: Text(
                    statusText,
                    style: TextStyle(
                      fontSize: 10,
                      fontWeight: FontWeight.w600,
                      color: color,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final certs = company.certifications;
    final isArabic = context.l10n.isArabic;

    final dec43Status = resolveStatus(
      isRegistered: certs.registeredDecree43,
      status: certs.decree43Status,
      daysRemaining: certs.daysUntilDecree43Expiry,
    );

    final wlStatus = resolveStatus(
      isRegistered: certs.whiteListRegistered,
      status: certs.whiteListStatus,
      daysRemaining: certs.daysUntilWhiteListExpiry,
    );

    final isoStatus = resolveStatus(
      isRegistered: certs.hasIso,
      status: null,
      daysRemaining: certs.daysUntilIsoExpiry,
    );

    final wipoStatus = resolveStatus(
      isRegistered: certs.hasWipo,
      status: null,
      daysRemaining: certs.daysUntilWipoExpiry,
    );

    final euipoStatus = resolveStatus(
      isRegistered: certs.hasEuipo,
      status: null,
      daysRemaining: certs.daysUntilEuipoExpiry,
    );

    return Container(
      width: double.infinity,
      padding: const EdgeInsetsDirectional.all(12),
      decoration: BoxDecoration(
        color: AppTheme.cloudWhite,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: AppTheme.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.shield_outlined, size: 16, color: AppTheme.cobalt),
              const SizedBox(width: 6),
              Flexible(
                child: Text(
                  isArabic ? 'مؤشرات امتثال الهيئة والرقابة (GOEIC Compliance)' : 'GOEIC Compliance Status',
                  style: const TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.bold,
                    color: AppTheme.charcoal,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              _buildPill(
                context,
                pillKey: 'decree_43',
                label: isArabic ? 'القرار 43' : 'Decree 43',
                status: dec43Status,
                daysRemaining: certs.daysUntilDecree43Expiry,
                defaultIcon: Icons.policy_outlined,
              ),
              _buildPill(
                context,
                pillKey: 'white_list',
                label: isArabic ? 'القائمة البيضاء' : 'White List',
                status: wlStatus,
                daysRemaining: certs.daysUntilWhiteListExpiry,
                defaultIcon: Icons.shield_outlined,
              ),
              _buildPill(
                context,
                pillKey: 'iso_9001',
                label: 'ISO 9001',
                status: isoStatus,
                daysRemaining: certs.daysUntilIsoExpiry,
                defaultIcon: Icons.workspace_premium_outlined,
              ),
              _buildPill(
                context,
                pillKey: 'wipo',
                label: 'WIPO Madrid',
                status: wipoStatus,
                daysRemaining: certs.daysUntilWipoExpiry,
                defaultIcon: Icons.verified_outlined,
              ),
              _buildPill(
                context,
                pillKey: 'euipo',
                label: 'EUIPO',
                status: euipoStatus,
                daysRemaining: certs.daysUntilEuipoExpiry,
                defaultIcon: Icons.verified_outlined,
              ),
            ],
          ),
        ],
      ),
    );
  }
}
