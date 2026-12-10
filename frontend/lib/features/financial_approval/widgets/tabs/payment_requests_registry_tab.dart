import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:frontend/core/widgets/widgets.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/network/api_error.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';
import '../../../import_files/providers/import_files_provider.dart';
import '../../models/financial_approval_model.dart';
import '../../providers/financial_approval_provider.dart';
import '../../services/financial_export_service.dart';
import '../dialogs/clone_payment_review_dialog.dart';
import '../financial_ui.dart';
import '../payment_request_details_dialog.dart';
import 'payment_requests_registry_columns.dart';

class PaymentRequestsRegistryTab extends ConsumerStatefulWidget {
  final void Function(PaymentRequestModel payment) onEditPayment;
  final void Function(PaymentRequestModel payment)? onViewPayment;
  final void Function(PaymentRequestModel payment)? onClonePayment;
  final VoidCallback? onOpenSwiftReconciliation;

  const PaymentRequestsRegistryTab({
    super.key,
    required this.onEditPayment,
    this.onViewPayment,
    this.onClonePayment,
    this.onOpenSwiftReconciliation,
  });

  @override
  ConsumerState<PaymentRequestsRegistryTab> createState() =>
      _PaymentRequestsRegistryTabState();
}

class _PaymentRequestsRegistryTabState
    extends ConsumerState<PaymentRequestsRegistryTab> {
  String _searchQuery = '';
  String _statusFilter = 'All';

  Future<void> _confirmDeletePaymentRequest(PaymentRequestModel p) async {
    final confirm = await AppConfirmDialog.showDelete(
      context,
      title: context.l10n.confirmDeletePaymentTitle,
      message: context.l10n.confirmDeletePaymentMessage(p.paymentCode, p.title),
      entityName: '${p.paymentCode} - ${p.title}',
    );

    if (confirm == true) {
      try {
        await ref
            .read(paymentRequestsProvider.notifier)
            .softDeletePaymentRequest(p.paymentId);
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            AppTheme.snackBar(
              context,
              context.l10n.paymentDeletedSuccess(p.paymentCode),
              severity: AppSeverity.success,
            ),
          );
        }
      } catch (e) {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            AppTheme.snackBar(
              context,
              context.l10n.deleteErrorMsg(ApiError.message(e)),
              severity: AppSeverity.danger,
            ),
          );
        }
      }
    }
  }

  void _showPaymentDetailsDialog(PaymentRequestModel pay) {
    if (widget.onViewPayment != null) {
      widget.onViewPayment!(pay);
      return;
    }
    PaymentRequestDetailsDialog.show(
      context,
      payment: pay,
      onOpenSwiftReconciliation: widget.onOpenSwiftReconciliation,
      onStatusChanged: () {
        ref.read(paymentRequestsProvider.notifier).fetchPaymentRequests();
      },
    );
  }

  void _openClonePayment(PaymentRequestModel p) {
    if (widget.onClonePayment != null) {
      widget.onClonePayment!(p);
      return;
    }
    ClonePaymentReviewDialog.show(
      context: context,
      ref: ref,
      payment: p,
      onCloned: (cloned) {
        widget.onEditPayment(cloned);
      },
    );
  }

  List<PaymentRequestModel> _filterPayments(List<PaymentRequestModel> payments) {
    final q = _searchQuery.toLowerCase();
    return payments.where((p) {
      final matchQ = q.isEmpty ||
          p.paymentCode.toLowerCase().contains(q) ||
          p.supplierName.toLowerCase().contains(q) ||
          p.title.toLowerCase().contains(q) ||
          (p.importFileCode ?? '').toLowerCase().contains(q);
      final matchS = _statusFilter == 'All' || p.status == _statusFilter;
      return matchQ && matchS;
    }).toList();
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final density = ref.watch(displayDensityProvider);
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final paymentsState = ref.watch(paymentRequestsProvider);

    return SelectionArea(
      child: Padding(
        padding: density.contentPadding,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            paymentsState.maybeWhen(
              data: (payments) {
                final pending = payments.where((p) {
                  final s = p.status.toLowerCase();
                  return s.contains('pending') || s == 'draft';
                }).length;
                final paid =
                    payments.where((p) => p.status.toLowerCase() == 'paid').length;
                final totalEgp =
                    payments.fold<double>(0.0, (sum, p) => sum + p.requestedAmountEgp);
                return Padding(
                  padding: const EdgeInsets.only(bottom: 12),
                  child: FinancialUi.metrics([
                    MetricCardData(
                      icon: Icons.receipt_long_outlined,
                      title: l.swiftTotalRequestsMetric,
                      value: '${payments.length}',
                      color: AppTheme.cobalt,
                    ),
                    MetricCardData(
                      icon: Icons.hourglass_top_rounded,
                      title: l.statusPendingReview,
                      value: '$pending',
                      color: AppTheme.orange,
                    ),
                    MetricCardData(
                      icon: Icons.check_circle_outline,
                      title: l.paidStatus,
                      value: '$paid',
                      color: AppTheme.emerald,
                    ),
                    MetricCardData(
                      icon: Icons.monetization_on_outlined,
                      title: l.totalValueEgpMetric,
                      value: '${totalEgp.toStringAsFixed(2)} EGP',
                      color: AppTheme.emerald,
                    ),
                  ]),
                );
              },
              orElse: () => const SizedBox.shrink(),
            ),

            paymentsState.when(
              loading: () => const SizedBox.shrink(),
              error: (_, __) => const SizedBox.shrink(),
              data: (payments) {
                final filtered = _filterPayments(payments);
                return MasterDataToolbarWidget(
                  moduleEndpoint: 'financial-approval',
                  title: '${l.paymentRequestsLogTitle} (${filtered.length})',
                  onExportExcel: () =>
                      FinancialExportService.exportPaymentRequestsListToExcel(
                    context: context,
                    list: filtered,
                  ),
                  onRefreshNeeded: () =>
                      ref.read(paymentRequestsProvider.notifier).fetchPaymentRequests(),
                );
              },
            ),
            const SizedBox(height: 12),

            Row(
              children: [
                Expanded(
                  child: TextField(
                    style: TextStyle(
                      fontSize: DisplayDensityMode.clampFontSize(density.inputFontSize),
                    ),
                    decoration: InputDecoration(
                      hintText: l.searchPaymentsHint,
                      prefixIcon: const Icon(Icons.search),
                      border: const OutlineInputBorder(),
                      contentPadding: const EdgeInsets.symmetric(
                        horizontal: 14,
                        vertical: 10,
                      ),
                    ),
                    onChanged: (v) => setState(() => _searchQuery = v),
                  ),
                ),
                const SizedBox(width: 12),
                SizedBox(
                  width: 220,
                  child: SearchableDropdownField<String>(
                    value: _statusFilter,
                    labelText: l.filterByStatus,
                    searchHintText: l.search,
                    items: [
                      SearchableDropdownItem(value: 'All', label: l.allStatuses),
                      SearchableDropdownItem(value: 'Draft', label: l.draftStatus),
                      SearchableDropdownItem(
                          value: 'Approved', label: l.approvedBudgetsMetric),
                      SearchableDropdownItem(value: 'Paid', label: l.paidStatus),
                      SearchableDropdownItem(
                          value: 'Reconciled', label: l.reconciledStatus),
                    ],
                    onChanged: (v) {
                      if (v != null) setState(() => _statusFilter = v);
                    },
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),

            Expanded(
              child: paymentsState.when(
                loading: () => const FinancialStateView.loading(),
                error: (err, stack) => FinancialStateView.error(
                  message: l.faLoadFailed(ApiError.message(err)),
                  actionLabel: l.retry,
                  onAction: () =>
                      ref.read(paymentRequestsProvider.notifier).fetchPaymentRequests(),
                ),
                data: (payments) {
                  final allFiles = ref.watch(importFilesProvider).valueOrNull ?? [];
                  final isAr = Localizations.localeOf(context).languageCode == 'ar';
                  final filtered = _filterPayments(payments);

                  return EnterpriseDataTable<PaymentRequestModel>(
                    storageKey: 'financial_approval_payments_table',
                    data: filtered,
                    minWidth: 1380,
                    rowHeight: density.tableRowHeight,
                    headerHeight: density.tableHeadingHeight,
                    isScrollable: false,
                    showHeaderToolbar: false,
                    showPagination: true,
                    initialPageSize: 25,
                    emptyMessage: l.noMatchingPayments,
                    columns: buildPaymentRequestRegistryColumns(
                      context: context,
                      l10n: l,
                      density: density,
                      isDark: isDark,
                      isArabic: isAr,
                      allFiles: allFiles,
                      onViewPayment: _showPaymentDetailsDialog,
                      onEditPayment: widget.onEditPayment,
                      onClonePayment: _openClonePayment,
                      onDeletePayment: _confirmDeletePaymentRequest,
                    ),
                  );
                },
              ),
            ),
          ],
        ),
      ),
    );
  }
}
