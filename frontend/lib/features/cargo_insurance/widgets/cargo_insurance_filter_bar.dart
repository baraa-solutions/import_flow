import 'package:flutter/material.dart';

import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/theme/app_theme.dart';
import 'package:frontend/core/widgets/app_search_field.dart';
import 'package:frontend/core/widgets/app_status_badge.dart';

/// Severity of a certificate status (ISSUED / DEFERRED / DRAFT / CANCELLED / CLAIMED).
AppSeverity insuranceStatusSeverity(String status) {
  switch (status) {
    case 'ISSUED':
      return AppSeverity.success;
    case 'CANCELLED':
      return AppSeverity.danger;
    case 'CLAIMED':
      return AppSeverity.info;
    case 'DEFERRED':
    default:
      return AppSeverity.warning;
  }
}

String insuranceStatusLabel(AppLocalizations l, String status) {
  switch (status) {
    case 'ISSUED':
      return l.insuranceStatusIssuedBadge;
    case 'DEFERRED':
      return l.insuranceStatusDeferredBadge;
    case 'CLAIMED':
      return l.insuranceStatusClaimedBadge;
    case 'CANCELLED':
      return l.insuranceStatusCancelledBadge;
    default:
      return l.insuranceStatusDraftBadge;
  }
}

class CargoInsuranceFilterBar extends StatelessWidget {
  final TextEditingController searchController;
  final String selectedStatusFilter;
  final bool showInactive;
  final int count;
  final ValueChanged<String> onStatusFilterChanged;
  final ValueChanged<bool> onShowInactiveChanged;
  final VoidCallback onSearchChanged;

  const CargoInsuranceFilterBar({
    super.key,
    required this.searchController,
    required this.selectedStatusFilter,
    required this.showInactive,
    required this.count,
    required this.onStatusFilterChanged,
    required this.onShowInactiveChanged,
    required this.onSearchChanged,
  });

  Widget _buildStatusFilterChip(BuildContext context, String status, String label, [Color? activeColor]) {
    final isSelected = selectedStatusFilter == status;
    return FilterChip(
      label: Text(
        label,
        style: TextStyle(
          fontSize: 11.5,
          fontWeight: isSelected ? FontWeight.bold : FontWeight.normal,
          color: isSelected ? AppTheme.white : AppTheme.textPrimaryOf(context),
        ),
      ),
      selected: isSelected,
      selectedColor: activeColor ?? AppTheme.cobalt,
      checkmarkColor: AppTheme.white,
      onSelected: (val) {
        if (val) {
          onStatusFilterChanged(status);
        }
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;

    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
      child: Container(
        padding: const EdgeInsetsDirectional.symmetric(horizontal: 12, vertical: 10),
        decoration: AppTheme.cardDecorationOf(context),
        child: Wrap(
          spacing: 12,
          runSpacing: 8,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            ConstrainedBox(
              constraints: const BoxConstraints(minWidth: 260, maxWidth: 420),
              child: AppSearchField(
                controller: searchController,
                hint: l.insuranceSearchHint,
                onChanged: (_) => onSearchChanged(),
              ),
            ),
            Wrap(
              spacing: 6,
              runSpacing: 6,
              children: [
                _buildStatusFilterChip(context, 'All', l.insuranceFilterAll),
                _buildStatusFilterChip(context, 'ISSUED', l.insuranceFilterIssued, AppTheme.emerald),
                _buildStatusFilterChip(context, 'DEFERRED', l.insuranceFilterDeferred, AppTheme.orange),
                _buildStatusFilterChip(context, 'DRAFT', l.insuranceFilterDraft, AppTheme.orange),
                _buildStatusFilterChip(context, 'CLAIMED', l.insuranceFilterClaimed, AppTheme.cobalt),
                _buildStatusFilterChip(context, 'CANCELLED', l.insuranceFilterCancelled, AppTheme.crimson),
              ],
            ),
            FilterChip(
              avatar: Icon(
                showInactive ? Icons.visibility_off : Icons.visibility,
                size: 16,
                color: showInactive ? AppTheme.crimson : AppTheme.textMutedOf(context),
              ),
              label: Text(
                showInactive ? l.insuranceShowDeleted : l.insuranceHideDeleted,
                style: TextStyle(
                  fontSize: 12,
                  color: showInactive ? AppTheme.crimson : AppTheme.textSecondaryOf(context),
                  fontWeight: showInactive ? FontWeight.bold : FontWeight.normal,
                ),
              ),
              selected: showInactive,
              selectedColor: AppTheme.crimson.withValues(alpha: 0.12),
              checkmarkColor: AppTheme.crimson,
              onSelected: (val) => onShowInactiveChanged(val),
            ),
            AppStatusBadge(
              label: '$count',
              severity: AppSeverity.info,
              size: AppStatusBadgeSize.small,
            ),
          ],
        ),
      ),
    );
  }
}
