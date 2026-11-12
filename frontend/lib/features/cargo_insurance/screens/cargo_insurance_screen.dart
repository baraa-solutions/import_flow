import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/services/display_name_resolver.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../../cargo_shipping/providers/cargo_shipping_provider.dart';
import '../../currencies/providers/currencies_provider.dart';
import '../../external_service_providers/providers/partners_provider.dart';
import '../../freight_booking/providers/freight_booking_provider.dart';
import '../../import_companies/providers/import_companies_provider.dart';
import '../../import_files/providers/import_files_provider.dart';
import '../../purchase_orders/providers/purchase_orders_provider.dart';
import '../models/cargo_insurance_model.dart';
import '../providers/cargo_insurance_provider.dart';
import '../widgets/cargo_insurance_filter_bar.dart';
import '../widgets/cargo_insurance_metrics_strip.dart';
import '../widgets/cargo_insurance_toolbar.dart';
import '../widgets/insurance_certificates_table.dart';
import '../widgets/insurance_details_dialog.dart';
import '../widgets/insurance_form_dialog.dart';
import '../widgets/insurance_policy_card.dart';

class CargoInsuranceScreen extends ConsumerStatefulWidget {
  final int? initialImportFileId;
  final bool isEmbedded;

  const CargoInsuranceScreen({
    super.key,
    this.initialImportFileId,
    this.isEmbedded = false,
  });

  static void showCreateDialog(BuildContext context, {int? initialImportFileId}) {
    showDialog(
      context: context,
      barrierDismissible: false,
      builder: (context) => CargoInsuranceFormDialog(
        initialImportFileId: initialImportFileId,
      ),
    );
  }

  @override
  ConsumerState<CargoInsuranceScreen> createState() => _CargoInsuranceScreenState();
}

class _CargoInsuranceScreenState extends ConsumerState<CargoInsuranceScreen> {
  final TextEditingController _searchController = TextEditingController();
  String _selectedStatusFilter = 'All';
  bool _showInactive = false;
  bool _isLoadingMore = false;

  @override
  void initState() {
    super.initState();
    Future.microtask(() {
      _refreshData();
    });
  }

  void _refreshData() {
    final notifier = ref.read(cargoInsuranceProvider.notifier);
    if (!ref.read(cargoInsuranceProvider).isLoading) notifier.fetchCertificates();
    if (!ref.read(importFilesProvider).isLoading) ref.read(importFilesProvider.notifier).fetchImportFiles();
    if (!ref.read(partnersProvider).isLoading) ref.read(partnersProvider.notifier).fetchPartners();
    if (!ref.read(importCompaniesProvider).isLoading) ref.read(importCompaniesProvider.notifier).fetchCompanies();
    if (!ref.read(currenciesProvider).isLoading) ref.read(currenciesProvider.notifier).fetchCurrencies();
    if (!ref.read(freightBookingProvider).isLoading) ref.read(freightBookingProvider.notifier).fetchBookings();
    if (!ref.read(cargoShippingProvider).isLoading) ref.read(cargoShippingProvider.notifier).fetchRecords();
    if (!ref.read(purchaseOrdersProvider).isLoading) ref.read(purchaseOrdersProvider.notifier).fetchPurchaseOrders();
  }

  @override
  void dispose() {
    _searchController.dispose();
    super.dispose();
  }

  void _showAddEditCertificateDialog([CargoInsuranceModel? certificateToEdit]) {
    showDialog(
      context: context,
      barrierDismissible: false,
      builder: (context) => CargoInsuranceFormDialog(
        certificateToEdit: certificateToEdit,
        initialImportFileId: widget.initialImportFileId,
      ),
    );
  }

  void _showViewCertificateDialog(CargoInsuranceModel certificate) {
    showDialog(
      context: context,
      builder: (context) => CargoInsuranceDetailsDialog(certificate: certificate),
    );
  }

  void _showPolicyCardDialog(CargoInsuranceModel certificate) {
    showDialog(
      context: context,
      builder: (dialogCtx) => Dialog(
        backgroundColor: Colors.transparent,
        insetPadding: const EdgeInsets.symmetric(horizontal: 24, vertical: 32),
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 520),
          child: InsurancePolicyCard(
            policy: certificate,
            onViewDetails: () {
              Navigator.of(dialogCtx).pop();
              _showViewCertificateDialog(certificate);
            },
            onPrint: () {
              Navigator.of(dialogCtx).pop();
              _showViewCertificateDialog(certificate);
            },
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final certificatesAsync = ref.watch(cargoInsuranceProvider);

    if (widget.isEmbedded) {
      return _buildMainContent(certificatesAsync);
    }

    final tabs = [
      VerticalNavTabItem(
        icon: Icons.shield_rounded,
        titleEn: 'Certificates Registry',
        titleAr: l.insuranceTabCertificatesRegistry,
      ),
      VerticalNavTabItem(
        icon: Icons.add_moderator_rounded,
        titleEn: 'New Certificate',
        titleAr: l.insuranceTabNewCertificate,
      ),
    ];

    return VerticalStageScaffold(
      stageCode: 'PHASE-3-INS',
      titleEn: 'Marine & Cargo Insurance Engine',
      titleAr: l.insuranceScreenTitle,
      headerIcon: Icons.security_rounded,
      headerColor: AppTheme.cobalt,
      tabs: tabs,
      selectedIndex: 0,
      onTabSelected: (index) {
        if (index == 1) {
          _showAddEditCertificateDialog();
        }
      },
      selectedImportFileId: widget.initialImportFileId,
      onShipmentStatusChanged: _refreshData,
      headerActions: [
        AppButton(
          label: l.insuranceAiExtractorBtn,
          icon: Icons.auto_awesome_rounded,
          variant: AppButtonVariant.success,
          size: AppButtonSize.small,
          onPressed: () => UniversalEntityExtractorDialog.showInsuranceCompanyExtractor(
            context,
            onSaved: () => ref.read(partnersProvider.notifier).fetchPartners(),
          ),
        ),
        const SizedBox(width: 8),
        SmartUploadButton(
          module: SmartUploadModule.cargoShipping,
          label: l.insuranceSmartUploadBtn,
          onDataExtracted: (result) {
            final fields = result.extractedFields;
            ScaffoldMessenger.of(context).showSnackBar(
              AppTheme.snackBar(context, l.insuranceExtractedSnackbar(
                          fields['bl_number'] ?? fields['policy_number'] ?? l.insuranceExtractedDone,
                        ), severity: AppSeverity.success, duration: const Duration(seconds: 4)),
            );
            _showAddEditCertificateDialog();
          },
        ),
        const SizedBox(width: 8),
        IconButton(
          icon: Icon(Icons.refresh, color: AppTheme.white.withValues(alpha: 0.70)),
          tooltip: l.insuranceRefreshTooltip,
          onPressed: _refreshData,
        ),
      ],
      body: _buildMainContent(certificatesAsync),
    );
  }

  Widget _buildMainContent(AsyncValue<List<CargoInsuranceModel>> certificatesAsync) {
    final l = context.l10n;
    final isAr = l.isArabic;
    final importFiles = ref.watch(importFilesProvider).valueOrNull ?? [];

    return certificatesAsync.when(
      loading: () => const AppLoadingState(),
      error: (err, _) => AppErrorState(
        message: l.insuranceFetchError(ApiErrorText.of(l, err)),
        onRetry: _refreshData,
      ),
      data: (certificates) {
        final query = _searchController.text.trim().toLowerCase();
        final filteredCertificates = certificates.where((c) {
          if (!_showInactive && !c.isActive) return false;
          if (_showInactive && c.isActive) return false;
          if (_selectedStatusFilter != 'All' && c.status != _selectedStatusFilter) return false;
          if (query.isNotEmpty) {
            final code = c.certificateCode.toLowerCase();
            final pol = (c.policyNumber ?? '').toLowerCase();
            final entity = c.insuredEntityName.toLowerCase();
            final carrier = (c.carrierName ?? '').toLowerCase();
            final shipmentCode = c.importFileId != null ? 'IMP-${c.importFileId}' : '';
            final shipmentTitle = c.importFileId != null
                ? DisplayNameResolver.resolveShipmentTitleByCode(shipmentCode, shipments: importFiles, isArabic: isAr).toLowerCase()
                : '';
            final file = c.importFileId != null ? 'file #${c.importFileId} $shipmentCode $shipmentTitle' : '';
            final ports = '${c.portOfLoading} ${c.portOfDischarge}'.toLowerCase();
            if (!code.contains(query) &&
                !pol.contains(query) &&
                !entity.contains(query) &&
                !carrier.contains(query) &&
                !file.contains(query) &&
                !ports.contains(query)) {
              return false;
            }
          }
          return true;
        }).toList();

        return SelectionArea(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              CargoInsuranceMetricsStrip(certificates: certificates),
              CargoInsuranceToolbar(
                filteredCertificates: filteredCertificates,
                importFiles: importFiles,
                onAddNew: _showAddEditCertificateDialog,
                onRefresh: _refreshData,
              ),
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 4),
                child: MasterDataToolbarWidget(
                  moduleEndpoint: 'cargo-insurance',
                  title: 'Cargo_Insurance_Certificates',
                  onRefreshNeeded: _refreshData,
                ),
              ),
              CargoInsuranceFilterBar(
                searchController: _searchController,
                selectedStatusFilter: _selectedStatusFilter,
                showInactive: _showInactive,
                count: filteredCertificates.length,
                onStatusFilterChanged: (val) => setState(() => _selectedStatusFilter = val),
                onShowInactiveChanged: (val) => setState(() => _showInactive = val),
                onSearchChanged: () => setState(() {}),
              ),
              Expanded(
                child: filteredCertificates.isEmpty
                    ? AppEmptyState(
                        message: _searchController.text.isNotEmpty || _selectedStatusFilter != 'All'
                            ? l.insuranceNoMatchingFound
                            : l.insuranceNoDataFound,
                        icon: Icons.shield_outlined,
                        actionLabel: l.insuranceNewCertificateBtn,
                        onAction: () => _showAddEditCertificateDialog(),
                      )
                    : SingleChildScrollView(
                        padding: const EdgeInsetsDirectional.fromSTEB(16, 8, 16, 24),
                        child: InsuranceCertificatesTable(
                          certificates: filteredCertificates,
                          importFiles: importFiles,
                          isArabic: isAr,
                          onView: _showViewCertificateDialog,
                          onViewPolicyCard: _showPolicyCardDialog,
                          onEdit: _showAddEditCertificateDialog,
                          onDelete: _confirmDeleteCertificate,
                          onIssue: _confirmIssueCertificate,
                        ),
                      ),
              ),
              _buildLoadMoreFooter(filteredCertificates.length),
            ],
          ),
        );
      },
    );
  }

  Widget _buildLoadMoreFooter(int visibleCount) {
    final notifier = ref.read(cargoInsuranceProvider.notifier);
    if (!notifier.hasMore) return const SizedBox.shrink();
    final l = context.l10n;
    final loaded = ref.read(cargoInsuranceProvider).valueOrNull?.length ?? 0;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Text(l.insuranceLoadedOfTotal(loaded, notifier.total), style: const TextStyle(fontSize: 12)),
          const SizedBox(width: 12),
          AppButton(
            label: l.insuranceLoadMoreBtn,
            icon: Icons.expand_more_rounded,
            variant: AppButtonVariant.secondary,
            size: AppButtonSize.small,
            isLoading: _isLoadingMore,
            onPressed: _isLoadingMore
                ? null
                : () async {
                    setState(() => _isLoadingMore = true);
                    try {
                      await notifier.loadMore();
                    } finally {
                      if (mounted) setState(() => _isLoadingMore = false);
                    }
                  },
          ),
        ],
      ),
    );
  }

  Future<void> _confirmIssueCertificate(CargoInsuranceModel cert) async {
    final l = context.l10n;
    final confirm = await AppConfirmDialog.show(
      context,
      title: l.insuranceConfirmIssueTitle,
      message: l.insuranceConfirmIssueMsg(cert.certificateCode),
      confirmLabel: l.insuranceConfirmIssueBtn,
      cancelLabel: l.cancel,
      confirmVariant: AppButtonVariant.success,
      icon: Icons.verified_rounded,
    );
    if (confirm) {
      try {
        await ref.read(cargoInsuranceProvider.notifier).issueCertificate(cert.certificateId);
        ref.invalidate(importFilesProvider);
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            AppTheme.snackBar(context, l.insuranceIssueSuccessMsg, severity: AppSeverity.success),
          );
        }
      } catch (e) {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            AppTheme.snackBar(context, ApiErrorText.of(l, e), severity: AppSeverity.danger),
          );
        }
      }
    }
  }

  Future<void> _confirmDeleteCertificate(CargoInsuranceModel cert) async {
    final l = context.l10n;
    final confirm = await AppConfirmDialog.show(
      context,
      title: l.insuranceConfirmDeleteTitle,
      message: l.insuranceConfirmDeleteMsg,
      confirmLabel: l.insuranceDeleteBtn,
      cancelLabel: l.cancel,
      confirmVariant: AppButtonVariant.danger,
      icon: Icons.delete_outline_rounded,
    );
    if (confirm) {
      try {
        await ref.read(cargoInsuranceProvider.notifier).deleteCertificate(cert.certificateId);
      } catch (e) {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            AppTheme.snackBar(context, ApiErrorText.of(l, e), severity: AppSeverity.danger),
          );
        }
      }
    }
  }
}
