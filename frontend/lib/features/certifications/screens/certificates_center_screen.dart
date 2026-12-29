import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../../auth/providers/current_permissions_provider.dart';
import '../models/unified_certificate_model.dart';
import '../providers/certificates_center_provider.dart';
import '../widgets/certificate_record_dialog.dart';

/// Type B Unified Certificates Center Screen (G-39).
/// Consolidates ILAC, COO, EUR.1, ISO, GOEIC Decree 43, White List, WIPO, EUIPO,
/// and Global Brand certificates with live expiry status via [CertificateExpiryBadge].
class CertificatesCenterScreen extends ConsumerStatefulWidget {
  const CertificatesCenterScreen({super.key});

  @override
  ConsumerState<CertificatesCenterScreen> createState() =>
      _CertificatesCenterScreenState();
}

class _CertificatesCenterScreenState
    extends ConsumerState<CertificatesCenterScreen> {
  final TextEditingController _searchCtrl = TextEditingController();
  String _selectedType = 'ALL';
  String _selectedStatus = 'ALL';
  bool _isCheckingExpiries = false;

  @override
  void dispose() {
    _searchCtrl.dispose();
    super.dispose();
  }

  void _applyFilters() {
    ref.read(certificatesCenterProvider.notifier).setFilters(
          certificateType: _selectedType,
          expiryStatus: _selectedStatus,
          search: _searchCtrl.text,
        );
  }

  Future<void> _openCreateDialog() async {
    final saved = await CertificateRecordDialog.show(context);
    if (saved == true && mounted) {
      AppTheme.snackBar(
        context,
        context.l10n.savedSuccessfully,
        severity: AppSeverity.success,
      );
    }
  }

  Future<void> _openEditDialog(UnifiedCertificateItemModel item) async {
    final saved = await CertificateRecordDialog.show(context, existing: item);
    if (saved == true && mounted) {
      AppTheme.snackBar(
        context,
        context.l10n.savedSuccessfully,
        severity: AppSeverity.success,
      );
    }
  }

  Future<void> _deleteRecord(UnifiedCertificateItemModel item) async {
    if (item.recordId == null) return;
    final l10n = context.l10n;
    final confirmed = await AppConfirmDialog.showDelete(
      context,
      entityName: item.certificateNumber ?? item.title,
    );
    if (!confirmed) return;

    try {
      await ref
          .read(certificatesCenterProvider.notifier)
          .deleteRecord(item.recordId!);
      if (mounted) {
        AppTheme.snackBar(
          context,
          l10n.deletedSuccessfully,
          severity: AppSeverity.success,
        );
      }
    } catch (e) {
      if (mounted) {
        AppTheme.snackBar(
          context,
          ApiErrorText.of(l10n, e),
          severity: AppSeverity.danger,
        );
      }
    }
  }

  Future<void> _runExpiryCheck() async {
    final l10n = context.l10n;
    setState(() => _isCheckingExpiries = true);
    try {
      final count =
          await ref.read(certificatesCenterProvider.notifier).runExpiryCheck();
      if (mounted) {
        AppTheme.snackBar(
          context,
          '${l10n.certsExpiryCheckDone} ($count)',
          severity: count > 0 ? AppSeverity.warning : AppSeverity.success,
        );
      }
    } catch (e) {
      if (mounted) {
        AppTheme.snackBar(
          context,
          ApiErrorText.of(l10n, e),
          severity: AppSeverity.danger,
        );
      }
    } finally {
      if (mounted) setState(() => _isCheckingExpiries = false);
    }
  }

  String _typeLabel(String code) {
    switch (code) {
      case 'EUR1':
        return 'EUR.1';
      case 'GOEIC_DECREE_43':
        return 'GOEIC Decree 43';
      case 'WHITE_LIST':
        return 'White List 770';
      case 'GLOBAL_BRAND':
        return 'Global Brand';
      default:
        return code;
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final centerAsync = ref.watch(certificatesCenterProvider);
    final perms = ref.watch(currentPermissionsProvider).valueOrNull;
    final canCreate = perms?.can('master_data.create') ?? false;
    final canEdit = perms?.can('master_data.edit') ?? false;
    final canDelete = perms?.can('master_data.delete') ?? false;

    return SelectionArea(
      child: Scaffold(
        backgroundColor: AppTheme.surfaceAltOf(context),
        appBar: PageHeader(
          icon: Icons.workspace_premium_outlined,
          iconColor: AppTheme.cobalt,
          title: l10n.certsCenterTitle,
          subtitle: l10n.certsCenterSubtitle,
          actions: [
            if (canCreate)
              AppButton(
                label: l10n.certsAddBtn,
                icon: Icons.add,
                variant: AppButtonVariant.primary,
                size: AppButtonSize.small,
                onPressed: _openCreateDialog,
              ),
            const BackToDashboardButton(),
          ],
        ),
        body: Padding(
          padding: const EdgeInsetsDirectional.all(16),
          child: centerAsync.when(
            loading: () => const AppLoadingState(),
            error: (err, _) => AppErrorState(
              error: err,
              onRetry: () =>
                  ref.read(certificatesCenterProvider.notifier).fetchCenter(),
            ),
            data: (center) => Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                MetricCardStrip(
                  metrics: [
                    MetricCardData(
                      title: l10n.certsMetricTotal,
                      value: '${center.summary.totalCount}',
                      icon: Icons.workspace_premium_outlined,
                      color: AppTheme.cobalt,
                    ),
                    MetricCardData(
                      title: l10n.certsMetricValid,
                      value: '${center.summary.validCount}',
                      icon: Icons.check_circle_outline_rounded,
                      color: AppTheme.emerald,
                    ),
                    MetricCardData(
                      title: l10n.certsMetricExpiringSoon,
                      value: '${center.summary.expiringSoonCount}',
                      icon: Icons.warning_amber_rounded,
                      color: AppTheme.orange,
                    ),
                    MetricCardData(
                      title: l10n.certsMetricExpired,
                      value: '${center.summary.expiredCount}',
                      icon: Icons.error_outline_rounded,
                      color: AppTheme.crimson,
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                ActionToolbar(
                  primaryActions: [
                    if (canEdit)
                      AppButton(
                        label: l10n.certsRunExpiryCheckBtn,
                        icon: Icons.notifications_active_outlined,
                        variant: AppButtonVariant.warning,
                        size: AppButtonSize.small,
                        isLoading: _isCheckingExpiries,
                        onPressed: _isCheckingExpiries ? null : _runExpiryCheck,
                      ),
                  ],
                  searchController: _searchCtrl,
                  onSearchChanged: (_) => _applyFilters(),
                  filters: [
                    SizedBox(
                      width: 155,
                      child: SearchableDropdownField<String>(
                        value: _selectedType,
                        labelText: l10n.certsColType,
                        items: [
                          SearchableDropdownItem(
                            value: 'ALL',
                            label: l10n.certsFilterAllTypes,
                          ),
                          const SearchableDropdownItem(value: 'ILAC', label: 'ILAC'),
                          const SearchableDropdownItem(value: 'COO', label: 'COO'),
                          const SearchableDropdownItem(value: 'EUR1', label: 'EUR.1'),
                          const SearchableDropdownItem(value: 'ISO', label: 'ISO 9001'),
                          const SearchableDropdownItem(
                              value: 'GOEIC_DECREE_43', label: 'GOEIC Decree 43'),
                          const SearchableDropdownItem(
                              value: 'WHITE_LIST', label: 'White List 770'),
                          const SearchableDropdownItem(value: 'WIPO', label: 'WIPO'),
                          const SearchableDropdownItem(value: 'EUIPO', label: 'EUIPO'),
                          const SearchableDropdownItem(
                              value: 'GLOBAL_BRAND', label: 'Global Brand'),
                        ],
                        onChanged: (v) {
                          if (v != null) {
                            setState(() => _selectedType = v);
                            _applyFilters();
                          }
                        },
                      ),
                    ),
                    const SizedBox(width: 8),
                    SizedBox(
                      width: 150,
                      child: SearchableDropdownField<String>(
                        value: _selectedStatus,
                        labelText: l10n.certsColExpiryStatus,
                        items: [
                          SearchableDropdownItem(
                            value: 'ALL',
                            label: l10n.certsFilterAllStatuses,
                          ),
                          SearchableDropdownItem(
                            value: 'VALID',
                            label: l10n.certsMetricValid,
                          ),
                          SearchableDropdownItem(
                            value: 'EXPIRING_SOON',
                            label: l10n.certsMetricExpiringSoon,
                          ),
                          SearchableDropdownItem(
                            value: 'EXPIRED',
                            label: l10n.certsMetricExpired,
                          ),
                          SearchableDropdownItem(
                            value: 'NO_EXPIRY',
                            label: l10n.certsNoExpiryLabel,
                          ),
                        ],
                        onChanged: (v) {
                          if (v != null) {
                            setState(() => _selectedStatus = v);
                            _applyFilters();
                          }
                        },
                      ),
                    ),
                  ],
                  quickDataActions: [
                    IconButton(
                      icon: const Icon(Icons.refresh, size: 18),
                      tooltip: l10n.refresh,
                      onPressed: () => ref
                          .read(certificatesCenterProvider.notifier)
                          .fetchCenter(),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                Expanded(
                  child: EnterpriseDataTable<UnifiedCertificateItemModel>(
                    data: center.items,
                    storageKey: 'unified_certificates_center_table',
                    emptyMessage: l10n.certsEmptyMessage,
                    emptyIcon: Icons.workspace_premium_outlined,
                    showHeaderToolbar: false,
                    isScrollable: true,
                    columns: [
                      EnterpriseColumn<UnifiedCertificateItemModel>(
                        id: 'certificate_type',
                        title: l10n.certsColType,
                        width: 145,
                        searchValue: (i) => i.certificateType,
                        exportValue: (i) => _typeLabel(i.certificateType),
                        cellBuilder: (_, item, __) => AppStatusBadge(
                          label: _typeLabel(item.certificateType),
                          severity: AppSeverity.info,
                          size: AppStatusBadgeSize.small,
                        ),
                      ),
                      EnterpriseColumn<UnifiedCertificateItemModel>(
                        id: 'certificate_number',
                        title: l10n.certsColNumber,
                        width: 140,
                        isNumeric: true,
                        searchValue: (i) => i.certificateNumber ?? '',
                        exportValue: (i) => i.certificateNumber ?? '-',
                        cellBuilder: (_, item, __) => Text(
                          item.certificateNumber ?? '-',
                          style: const TextStyle(fontWeight: FontWeight.w600),
                        ),
                      ),
                      EnterpriseColumn<UnifiedCertificateItemModel>(
                        id: 'title',
                        title: l10n.certsColTitle,
                        width: 220,
                        searchValue: (i) => i.title,
                        exportValue: (i) => i.title,
                        cellBuilder: (_, item, __) => Text(
                          item.title,
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                      EnterpriseColumn<UnifiedCertificateItemModel>(
                        id: 'holder_name',
                        title: l10n.certsColHolder,
                        width: 190,
                        searchValue: (i) => '${i.holderName} ${i.importFileCode ?? ""}',
                        exportValue: (i) => i.holderName,
                        cellBuilder: (_, item, __) => Column(
                          mainAxisAlignment: MainAxisAlignment.center,
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              item.holderName,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(fontWeight: FontWeight.w600),
                            ),
                            if (item.importFileCode != null)
                              Text(
                                item.importFileCode!,
                                style: TextStyle(
                                  fontSize: 11,
                                  color: AppTheme.textSecondaryOf(context),
                                ),
                              ),
                          ],
                        ),
                      ),
                      EnterpriseColumn<UnifiedCertificateItemModel>(
                        id: 'issuing_body',
                        title: l10n.certsColIssuingBody,
                        width: 150,
                        searchValue: (i) => i.issuingBody ?? '',
                        exportValue: (i) => i.issuingBody ?? '-',
                        cellBuilder: (_, item, __) => Text(
                          item.issuingBody ?? '-',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                      EnterpriseColumn<UnifiedCertificateItemModel>(
                        id: 'expiry_status',
                        title: l10n.certsColExpiryStatus,
                        width: 240,
                        sortComparator: (a, b) =>
                            (a.daysRemaining ?? 999999)
                                .compareTo(b.daysRemaining ?? 999999),
                        searchValue: (i) => '${i.expiryStatus} ${i.expiryDate ?? ""}',
                        exportValue: (i) =>
                            '${i.expiryDate ?? "-"} (${i.expiryStatus})',
                        cellBuilder: (_, item, __) {
                          if (item.parsedExpiryDate != null) {
                            return CertificateExpiryBadge(
                              expiryDate: item.parsedExpiryDate,
                              daysToRenew: item.daysRemaining,
                              compact: true,
                            );
                          }
                          return AppStatusBadge(
                            label: item.sourceStatus ?? l10n.certsNoExpiryLabel,
                            severity: AppSeverity.info,
                            size: AppStatusBadgeSize.small,
                          );
                        },
                      ),
                      EnterpriseColumn<UnifiedCertificateItemModel>(
                        id: 'actions',
                        title: l10n.certsColActions,
                        width: 110,
                        isSortable: false,
                        isSearchable: false,
                        cellBuilder: (_, item, __) {
                          if (!item.isEditable || item.recordId == null) {
                            return const SizedBox.shrink();
                          }
                          return RowActionsPill(
                            onEdit: canEdit ? () => _openEditDialog(item) : null,
                            onDelete: canDelete ? () => _deleteRecord(item) : null,
                          );
                        },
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
