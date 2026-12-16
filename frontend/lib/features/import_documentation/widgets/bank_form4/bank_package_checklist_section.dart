import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/localization/api_error_text.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';
import '../../../auth/providers/auth_provider.dart';
import '../../../auth/providers/current_permissions_provider.dart';
import '../../models/bank_package_model.dart';
import '../../providers/bank_package_provider.dart';
import '../material_exception_dialog.dart';

/// Displays live Bank Package Checklist readiness (`GET /bank-form4/bank-package/{id}`),
/// highlights `BANK_PACKAGE_INCOMPLETE` 400 blockers, and wires manager overrides
/// strictly through the shared [MaterialExceptionBanner] & [MaterialExceptionDialog].
class BankPackageChecklistSection extends ConsumerWidget {
  final int? importFileId;
  final BankPackageIncompleteDetail? incompleteDetail;
  final VoidCallback? onOverrideApproved;

  const BankPackageChecklistSection({
    super.key,
    required this.importFileId,
    this.incompleteDetail,
    this.onOverrideApproved,
  });

  static AppSeverity _statusSeverity(String status) {
    switch (status.toUpperCase()) {
      case 'COMPLETE':
      case 'PASSED':
        return AppSeverity.success;
      case 'OVERRIDDEN':
      case 'VERSION_STALE':
        return AppSeverity.warning;
      case 'INCOMPLETE':
      case 'MISSING':
      case 'FAILED':
      default:
        return AppSeverity.danger;
    }
  }

  static String _packageStatusLabel(AppLocalizations l, String status) {
    switch (status.toUpperCase()) {
      case 'COMPLETE':
        return l.bankPackageStatusComplete;
      case 'OVERRIDDEN':
        return l.bankPackageStatusOverridden;
      default:
        return l.bankPackageStatusIncomplete;
    }
  }

  static String _itemStatusLabel(AppLocalizations l, String status) {
    switch (status.toUpperCase()) {
      case 'PASSED':
        return l.bankPackageItemPassed;
      case 'VERSION_STALE':
        return l.bankPackageItemVersionStale;
      case 'FAILED':
        return l.bankPackageItemFailed;
      default:
        return l.bankPackageItemMissing;
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final fileId = importFileId;

    if (fileId == null) {
      return Container(
        key: const Key('bankPackageNoFileCard'),
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          color: AppTheme.surfaceAltOf(context),
          borderRadius: BorderRadius.circular(AppTheme.radiusMd),
          border: Border.all(color: AppTheme.borderOf(context)),
        ),
        child: Row(
          children: [
            Icon(Icons.fact_check_outlined, size: 18, color: AppTheme.textMutedOf(context)),
            const SizedBox(width: 8),
            Expanded(
              child: Text(
                l.bankPackageNoFileSelectedHint,
                style: TextStyle(fontSize: 12, color: AppTheme.textMutedOf(context)),
              ),
            ),
          ],
        ),
      );
    }

    final permAsync = ref.watch(currentPermissionsProvider);
    final authRole = ref.watch(authProvider).user?.role;
    final canViewPackage = permAsync.maybeWhen(
      data: (p) => p.can('bank_form4.view'),
      orElse: () => false,
    );
    if (permAsync.isLoading) {
      return const Padding(padding: EdgeInsets.symmetric(vertical: 12), child: AppLoadingState());
    }
    if (!canViewPackage) {
      return Container(
        key: const Key('bankPackageNoViewPermissionBanner'),
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          color: AppTheme.surfaceAltOf(context),
          borderRadius: BorderRadius.circular(AppTheme.radiusMd),
          border: Border.all(color: AppTheme.borderOf(context)),
        ),
        child: Row(
          children: [
            Icon(Icons.lock_outline_rounded, size: 18, color: AppTheme.textMutedOf(context)),
            const SizedBox(width: 8),
            Expanded(
              child: Text(
                l.bankPackageNoViewPermission,
                style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600, color: AppTheme.textSecondaryOf(context)),
              ),
            ),
          ],
        ),
      );
    }
    final canApproveOverride = permAsync.maybeWhen(
      data: (p) => p.can('bank_form4.manage') && p.canApproveMaterialException(fallbackRole: authRole),
      orElse: () => false,
    );
    final canShowExceptionBanner = permAsync.maybeWhen(
      data: (p) => p.can('bank_form4.manage'),
      orElse: () => false,
    );

    final checklistAsync = ref.watch(bankPackageChecklistProvider(fileId));

    return Container(
      key: const Key('bankPackageChecklistSection'),
      padding: const EdgeInsets.all(16),
      decoration: AppTheme.cardDecorationOf(context),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              const Icon(Icons.fact_check_outlined, color: AppTheme.cobalt, size: 20),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  l.bankPackageSectionTitle,
                  style: TextStyle(
                    fontSize: 14,
                    fontWeight: FontWeight.w800,
                    color: AppTheme.textPrimaryOf(context),
                  ),
                ),
              ),
              if (checklistAsync.valueOrNull != null)
                Padding(
                  padding: const EdgeInsetsDirectional.only(end: 8),
                  child: AppStatusBadge(
                    label: _packageStatusLabel(l, checklistAsync.valueOrNull!.status),
                    severity: _statusSeverity(checklistAsync.valueOrNull!.status),
                  ),
                ),
              IconButton(
                key: const Key('bankPackageRefreshBtn'),
                tooltip: l.bankPackageRefreshBtn,
                icon: const Icon(Icons.refresh_rounded, size: 18),
                onPressed: () => ref.invalidate(bankPackageChecklistProvider(fileId)),
              ),
            ],
          ),
          if (incompleteDetail != null) ...[
            const SizedBox(height: 10),
            BankPackageIncompleteAlert(detail: incompleteDetail!),
          ],
          const SizedBox(height: 10),
          checklistAsync.when(
            loading: () => const Padding(
              padding: EdgeInsets.symmetric(vertical: 16),
              child: AppLoadingState(),
            ),
            error: (err, _) => AppErrorState(
              message: '${l.bankPackageLoadError}: ${ApiErrorText.of(l, err)}',
              onRetry: () => ref.invalidate(bankPackageChecklistProvider(fileId)),
            ),
            data: (checklist) {
              if (checklist == null) return const SizedBox.shrink();
              final summary = [
                if (checklist.missingItems.isNotEmpty)
                  '${l.bankPackageMissingItemsLabel}: ${checklist.missingItems.map((c) => localizeBankPackageItemCode(l, c)).join(', ')}',
                if (checklist.failedItems.isNotEmpty)
                  '${l.bankPackageFailedItemsLabel}: ${checklist.failedItems.map((c) => localizeBankPackageItemCode(l, c)).join(', ')}',
                ...checklist.blockingReasons,
              ].join(' • ');

              return Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  MaterialExceptionBanner(
                    hasDiscrepancies: !checklist.canAdvanceForm4 && !checklist.isComplete,
                    isExceptionApproved: checklist.isOverridden,
                    approvedBy: checklist.overrideApprovedBy,
                    approvedReason: checklist.overrideReason,
                    summaryText: summary.isNotEmpty ? summary : l.bankPackageIncompleteBannerTitle,
                    includeNotes: true,
                    onApproveException: (canShowExceptionBanner || canApproveOverride)
                        ? (reason, notes) async {
                            await ref.read(bankPackageServiceProvider).approveOverride(
                                  fileId,
                                  reason: reason,
                                  notes: notes,
                                );
                          }
                        : null,
                    onApproved: onOverrideApproved,
                  ),
                  ...checklist.items.map((item) => _ChecklistItemTile(
                        item: item,
                        statusLabel: _itemStatusLabel(l, item.status),
                        severity: _statusSeverity(item.status),
                      )),
                ],
              );
            },
          ),
        ],
      ),
    );
  }
}

class BankPackageIncompleteAlert extends StatelessWidget {
  final BankPackageIncompleteDetail detail;

  const BankPackageIncompleteAlert({super.key, required this.detail});

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return Container(
      key: const Key('bankPackageIncompletePanel'),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: AppTheme.severityBackgroundOf(context, AppSeverity.danger),
        borderRadius: BorderRadius.circular(AppTheme.radiusMd),
        border: Border.all(color: AppTheme.crimson, width: 1.3),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.gpp_bad_outlined, color: AppTheme.crimson, size: 18),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  l.bankPackageIncompleteBannerTitle,
                  style: const TextStyle(
                    fontSize: 13,
                    fontWeight: FontWeight.w800,
                    color: AppTheme.crimson,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            ApiErrorText.of(l, detail.rawError),
            style: TextStyle(fontSize: 12, color: AppTheme.textPrimaryOf(context)),
          ),
          if (detail.missingItems.isNotEmpty) ...[
            const SizedBox(height: 6),
            Text(
              '${l.bankPackageMissingItemsLabel}: ${detail.missingItems.map((c) => localizeBankPackageItemCode(l, c)).join(' • ')}',
              key: const Key('bankPackageMissingItemsText'),
              style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: AppTheme.crimson),
            ),
          ],
          if (detail.failedItems.isNotEmpty) ...[
            const SizedBox(height: 4),
            Text(
              '${l.bankPackageFailedItemsLabel}: ${detail.failedItems.map((c) => localizeBankPackageItemCode(l, c)).join(' • ')}',
              key: const Key('bankPackageFailedItemsText'),
              style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: AppTheme.crimson),
            ),
          ],
          for (final reason in detail.blockingReasons) ...[
            const SizedBox(height: 3),
            Text('• $reason', style: TextStyle(fontSize: 11, color: AppTheme.textSecondaryOf(context))),
          ],
        ],
      ),
    );
  }
}

class _ChecklistItemTile extends StatelessWidget {
  final BankPackageChecklistItemModel item;
  final String statusLabel;
  final AppSeverity severity;

  const _ChecklistItemTile({
    required this.item,
    required this.statusLabel,
    required this.severity,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return Container(
      key: Key('bankPackageItem_${item.itemCode}'),
      margin: const EdgeInsets.only(bottom: 8),
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      decoration: BoxDecoration(
        color: AppTheme.surfaceAltOf(context),
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: AppTheme.borderOf(context)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(
            item.isPassed ? Icons.check_circle_outline : Icons.error_outline,
            size: 18,
            color: item.isPassed ? AppTheme.emerald : AppTheme.crimson,
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Flexible(
                      child: Text(
                        item.localizedTitle(l),
                        style: TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w700,
                          color: AppTheme.textPrimaryOf(context),
                        ),
                      ),
                    ),
                    if (item.currentVersionNumber != null) ...[
                      const SizedBox(width: 6),
                      LtrText(
                        l.bankPackageVersionTag(item.currentVersionNumber!),
                        style: TextStyle(fontSize: 11, color: AppTheme.textMutedOf(context)),
                      ),
                    ],
                  ],
                ),
                if (item.blockingReason != null && item.blockingReason!.trim().isNotEmpty) ...[
                  const SizedBox(height: 3),
                  Text(
                    item.blockingReason!,
                    style: TextStyle(fontSize: 11, color: AppTheme.textSecondaryOf(context)),
                  ),
                ],
              ],
            ),
          ),
          const SizedBox(width: 8),
          AppStatusBadge(label: statusLabel, severity: severity),
        ],
      ),
    );
  }
}
