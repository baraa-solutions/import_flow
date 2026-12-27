import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/localization/locale_provider.dart';
import '../../../core/services/file_save_helper.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/permission_gate.dart';
import '../../../core/widgets/widgets.dart';
import '../models/document_validity_models.dart';
import '../providers/document_validity_provider.dart';

/// Screen 92 (Type C): Document Validity Compliance & Expiry Report.
class DocumentValidityReportScreen extends ConsumerStatefulWidget {
  const DocumentValidityReportScreen({super.key});

  @override
  ConsumerState<DocumentValidityReportScreen> createState() =>
      _DocumentValidityReportScreenState();
}

class _DocumentValidityReportScreenState
    extends ConsumerState<DocumentValidityReportScreen> {
  final TextEditingController _searchCtrl = TextEditingController();
  final TextEditingController _docTypeCtrl = TextEditingController();
  String _selectedStatus = 'ALL';
  bool _isExporting = false;

  @override
  void initState() {
    super.initState();
    Future.microtask(
      () => ref.read(documentValidityReportProvider.notifier).fetchReport(),
    );
  }

  @override
  void dispose() {
    _searchCtrl.dispose();
    _docTypeCtrl.dispose();
    super.dispose();
  }

  void _applyFilters() {
    ref.read(documentValidityReportProvider.notifier).fetchReport(
          status: _selectedStatus,
          documentType: _docTypeCtrl.text.trim(),
          search: _searchCtrl.text.trim(),
        );
  }

  Future<void> _exportReport() async {
    setState(() => _isExporting = true);
    try {
      await FileSaveHelper.exportAndSaveFile(
        context: context,
        stageName: 'Document Validity',
        importFileNameOrCode: 'ALL',
        extension: 'xlsx',
        fetchBytes: () =>
            ref.read(documentValidityReportProvider.notifier).exportBytes(),
      );
    } finally {
      if (mounted) setState(() => _isExporting = false);
    }
  }

  AppSeverity _validitySeverity(String status) {
    switch (status.toUpperCase()) {
      case 'VALID':
        return AppSeverity.success;
      case 'EXPIRING_SOON':
        return AppSeverity.warning;
      case 'EXPIRED':
        return AppSeverity.danger;
      case 'MISSING_DATE':
      default:
        return AppSeverity.info;
    }
  }

  @override
  Widget build(BuildContext context) {
    final isArabic = ref.watch(localeProvider).languageCode == 'ar';
    final l10n = context.l10n;
    final reportAsync = ref.watch(documentValidityReportProvider);

    return SelectionArea(
      child: Scaffold(
        backgroundColor: AppTheme.surfaceAltOf(context),
        appBar: PageHeader(
          icon: Icons.fact_check_outlined,
          iconColor: AppTheme.emerald,
          title: isArabic
              ? 'تقرير صلاحية المستندات'
              : 'Document Validity Report',
          subtitle: isArabic
              ? 'مراقبة الصلاحية والانتهاء والمستندات بدون تاريخ أو غير المحددة'
              : 'Monitor valid, expiring, expired, missing-date, and legacy documents',
          actions: [
            PermissionGate(
              code: 'reports.export',
              child: AppButton(
                label: isArabic ? 'تصدير إكسل' : 'Export Excel',
                icon: Icons.table_chart_outlined,
                variant: AppButtonVariant.success,
                size: AppButtonSize.small,
                isLoading: _isExporting,
                onPressed: _isExporting ? null : _exportReport,
              ),
            ),
            const BackToDashboardButton(),
          ],
        ),
        body: Padding(
          padding: const EdgeInsetsDirectional.all(16),
          child: reportAsync.when(
            loading: () => const AppLoadingState(),
            error: (err, _) => AppErrorState(
              error: err,
              onRetry: () => ref
                  .read(documentValidityReportProvider.notifier)
                  .fetchReport(),
            ),
            data: (report) => Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                MetricCardStrip(
                  metrics: [
                    MetricCardData(
                      title: isArabic ? 'الإجمالي' : 'Total',
                      value: '${report.summary.total}',
                      icon: Icons.folder_copy_outlined,
                      color: AppTheme.cobalt,
                    ),
                    MetricCardData(
                      title: isArabic ? 'ساري' : 'Valid',
                      value: '${report.summary.valid}',
                      icon: Icons.check_circle_outline_rounded,
                      color: AppTheme.emerald,
                    ),
                    MetricCardData(
                      title: isArabic ? 'قريب الانتهاء' : 'Expiring Soon',
                      value: '${report.summary.expiringSoon}',
                      icon: Icons.warning_amber_rounded,
                      color: AppTheme.orange,
                    ),
                    MetricCardData(
                      title: isArabic ? 'منتهي' : 'Expired',
                      value: '${report.summary.expired}',
                      icon: Icons.error_outline_rounded,
                      color: AppTheme.crimson,
                    ),
                    MetricCardData(
                      title: isArabic ? 'بدون تاريخ' : 'Missing Date',
                      value: '${report.summary.missingDate}',
                      icon: Icons.event_busy_outlined,
                      color: AppTheme.charcoal,
                    ),
                    MetricCardData(
                      title: isArabic ? 'غير محدد' : 'Unspecified',
                      value: '${report.summary.unspecifiedLegacyInspection}',
                      icon: Icons.help_outline_rounded,
                      color: AppTheme.orange,
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                ActionToolbar(
                  searchController: _searchCtrl,
                  onSearchChanged: (_) => _applyFilters(),
                  filters: [
                    SizedBox(
                      width: 170,
                      child: SearchableDropdownField<String>(
                        value: _selectedStatus,
                        labelText: isArabic ? 'حالة الصلاحية' : 'Status',
                        items: const [
                          SearchableDropdownItem(value: 'ALL', label: 'ALL'),
                          SearchableDropdownItem(value: 'VALID', label: 'VALID'),
                          SearchableDropdownItem(
                            value: 'EXPIRING_SOON',
                            label: 'EXPIRING_SOON',
                          ),
                          SearchableDropdownItem(
                            value: 'EXPIRED',
                            label: 'EXPIRED',
                          ),
                          SearchableDropdownItem(
                            value: 'MISSING_DATE',
                            label: 'MISSING_DATE',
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
                    const SizedBox(width: 8),
                    SizedBox(
                      width: 170,
                      child: AppSearchField(
                        controller: _docTypeCtrl,
                        hint: isArabic ? 'نوع المستند...' : 'Doc type...',
                        onChanged: (_) => _applyFilters(),
                      ),
                    ),
                  ],
                  quickDataActions: [
                    IconButton(
                      icon: const Icon(Icons.refresh, size: 18),
                      tooltip: l10n.refresh,
                      onPressed: _applyFilters,
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                Expanded(
                  child: EnterpriseDataTable<DocumentValidityReportItemModel>(
                    data: report.items,
                    storageKey: 'document_validity_report_table',
                    emptyMessage: isArabic
                        ? 'لا توجد مستندات مطابقة للتصفية'
                        : 'No matching documents',
                    emptyIcon: Icons.fact_check_outlined,
                    showHeaderToolbar: false,
                    isScrollable: true,
                    columns: [
                      EnterpriseColumn<DocumentValidityReportItemModel>(
                        id: 'document_type',
                        title: isArabic ? 'نوع المستند' : 'Doc Type',
                        width: 145,
                        cellBuilder: (_, item, __) => AppStatusBadge(
                          label: item.documentType,
                          severity: AppSeverity.info,
                          size: AppStatusBadgeSize.small,
                        ),
                      ),
                      EnterpriseColumn<DocumentValidityReportItemModel>(
                        id: 'document_number',
                        title: isArabic ? 'رقم المستند' : 'Document',
                        width: 175,
                        cellBuilder: (_, item, __) => Column(
                          mainAxisAlignment: MainAxisAlignment.center,
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              item.documentNumberDisplay,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style:
                                  const TextStyle(fontWeight: FontWeight.w600),
                            ),
                            if (item.documentType.isNotEmpty)
                              Text(
                                item.documentTypeLabel(isArabic),
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: TextStyle(
                                  fontSize: 11,
                                  color: AppTheme.textSecondaryOf(context),
                                ),
                              ),
                          ],
                        ),
                      ),
                      EnterpriseColumn<DocumentValidityReportItemModel>(
                        id: 'import_file_code',
                        title: isArabic ? 'ملف الاستيراد' : 'Import File',
                        width: 125,
                        cellBuilder: (_, item, __) =>
                            Text(item.importFileCode ?? '—'),
                      ),
                      EnterpriseColumn<DocumentValidityReportItemModel>(
                        id: 'stage_code',
                        title: isArabic ? 'المرحلة' : 'Stage',
                        width: 145,
                        cellBuilder: (_, item, __) =>
                            item.stageCode != null && item.stageCode!.isNotEmpty
                                ? AppStatusBadge(
                                    label: item.stageDisplay,
                                    severity: AppSeverity.info,
                                    size: AppStatusBadgeSize.small,
                                  )
                                : const Text('—'),
                      ),
                      EnterpriseColumn<DocumentValidityReportItemModel>(
                        id: 'originating_request_code',
                        title: isArabic ? 'طلب الفحص' : 'Origin Request',
                        width: 135,
                        cellBuilder: (_, item, __) {
                          if (item.isLegacyUnlinkedInspection ||
                              item.originatingRequestCode == 'غير محدد') {
                            return AppStatusBadge(
                              label: item.originatingRequestDisplay,
                              severity: AppSeverity.warning,
                              size: AppStatusBadgeSize.small,
                            );
                          }
                          return Text(item.originatingRequestDisplay);
                        },
                      ),
                      EnterpriseColumn<DocumentValidityReportItemModel>(
                        id: 'reference_date',
                        title: isArabic ? 'تاريخ المرجع' : 'Ref Date',
                        width: 110,
                        cellBuilder: (_, item, __) =>
                            Text(item.referenceDateDisplay),
                      ),
                      EnterpriseColumn<DocumentValidityReportItemModel>(
                        id: 'expiry_date',
                        title: isArabic ? 'تاريخ الانتهاء' : 'Expiry Date',
                        width: 110,
                        cellBuilder: (_, item, __) =>
                            Text(item.expiryDateDisplay),
                      ),
                      EnterpriseColumn<DocumentValidityReportItemModel>(
                        id: 'days_remaining',
                        title: isArabic ? 'الأيام المتبقية' : 'Days Left',
                        width: 95,
                        isNumeric: true,
                        cellBuilder: (_, item, __) => Text(
                          item.daysRemaining != null
                              ? '${item.daysRemaining}'
                              : '—',
                        ),
                      ),
                      EnterpriseColumn<DocumentValidityReportItemModel>(
                        id: 'validity_status',
                        title: isArabic ? 'حالة الصلاحية' : 'Validity',
                        width: 135,
                        cellBuilder: (_, item, __) => AppStatusBadge(
                          label: item.validityStatus,
                          severity: _validitySeverity(item.validityStatus),
                          size: AppStatusBadgeSize.small,
                        ),
                      ),
                      EnterpriseColumn<DocumentValidityReportItemModel>(
                        id: 'verification_status',
                        title: isArabic ? 'حالة القاعدة' : 'Rule Status',
                        width: 120,
                        cellBuilder: (_, item, __) =>
                            item.verificationStatus == null
                                ? const Text('—')
                                : AppStatusBadge(
                                    label: item.verificationStatusDisplay,
                                    severity:
                                        item.verificationStatus == 'CONFIRMED'
                                            ? AppSeverity.success
                                            : AppSeverity.warning,
                                    size: AppStatusBadgeSize.small,
                                  ),
                      ),
                      EnterpriseColumn<DocumentValidityReportItemModel>(
                        id: 'warnings',
                        title: isArabic ? 'التنبيهات' : 'Warnings',
                        width: 110,
                        isSortable: false,
                        cellBuilder: (_, item, __) => item.warnings.isEmpty
                            ? const Text('—')
                            : Tooltip(
                                message: item.warnings.join('\n'),
                                child: AppStatusBadge(
                                  label: isArabic
                                      ? '${item.warnings.length} تنبيه'
                                      : '${item.warnings.length} warn',
                                  severity: AppSeverity.warning,
                                  size: AppStatusBadgeSize.small,
                                  icon: Icons.warning_amber_rounded,
                                ),
                              ),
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
