import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/export/widgets/export_language_dialog.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/services/master_data_export_service.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../../audit_logs/widgets/row_history_dialog.dart';
import '../../auth/providers/current_permissions_provider.dart';
import '../models/supplier_model.dart';
import '../providers/suppliers_provider.dart';
import '../widgets/goeic_verification_dialog.dart';
import '../widgets/route_intelligence_dialog.dart';
import '../widgets/supplier_details_dialog.dart';
import '../widgets/supplier_form_dialog.dart';
import '../widgets/supplier_scorecard_dialog.dart';
import '../widgets/supplier_ledger_dialog.dart';
import '../widgets/suppliers_data_table.dart';
import '../widgets/suppliers_filter_toolbar.dart';

/// الشاشة الرئيسية المنسقة للموردين الأجانب (Type B Master Data Screen)
class SuppliersScreen extends ConsumerStatefulWidget {
  const SuppliersScreen({super.key});

  @override
  ConsumerState<SuppliersScreen> createState() => _SuppliersScreenState();
}

class _SuppliersScreenState extends ConsumerState<SuppliersScreen> {
  final TextEditingController _searchController = TextEditingController();
  String _searchQuery = '';

  @override
  void initState() {
    super.initState();
    Future.microtask(() {
      ref.read(suppliersProvider.notifier).fetchSuppliers();
    });
  }

  @override
  void dispose() {
    _searchController.dispose();
    super.dispose();
  }

  Future<void> _handleToggleActive(SupplierModel supplier) async {
    final l10n = context.l10n;
    final isActive = supplier.isActive;
    final confirm = await AppConfirmDialog.showToggleActive(
      context,
      isCurrentlyActive: isActive,
      entityName: supplier.companyName,
      message: isActive
          ? l10n.confirmDeactivateSupplier(supplier.companyName)
          : l10n.confirmActivateSupplier(supplier.companyName),
    );
    if (confirm && supplier.supplierId != null) {
      await ref.read(suppliersProvider.notifier).toggleActiveStatus(supplier.supplierId!, isActive);
    }
  }

  Future<void> _handlePrint(SupplierModel supplier) async {
    final lang = await ExportLanguageDialog.show(context);
    if (lang != null) {
      await MasterDataExportService.printOrSaveSupplierPdf(supplier, lang: lang);
    }
  }

  List<MetricCardData> _buildMetrics(BuildContext context, List<SupplierModel> suppliers) {
    final l10n = context.l10n;
    final total = suppliers.length;
    final active = suppliers.where((s) => s.isActive).length;
    final decree43 = suppliers.where((s) => s.registeredDecree43).length;

    final expiringCount = suppliers.where((s) {
      final List<int?> days = [
        s.daysUntilIsoExpiry,
        s.daysUntilDecree43Expiry,
        s.daysUntilWhiteListExpiry,
        s.daysUntilWipoExpiry,
        s.daysUntilEuipoExpiry,
        s.daysUntilGlobalBrandExpiry,
        s.daysUntilIso9001Expiry,
      ];
      return days.any((d) => d != null && d <= 30);
    }).length;

    return [
      MetricCardData(
        title: l10n.suppliersScreenTitle,
        shortTitle: 'Suppliers',
        value: '$total',
        icon: Icons.local_shipping_outlined,
        color: AppTheme.cobalt,
      ),
      MetricCardData(
        title: l10n.statusActive,
        shortTitle: 'Active',
        value: '$active',
        icon: Icons.check_circle_outline,
        color: AppTheme.emerald,
      ),
      MetricCardData(
        title: l10n.decree43Check,
        shortTitle: 'GOEIC 43',
        value: '$decree43',
        icon: Icons.verified_outlined,
        color: AppTheme.cobalt,
      ),
      MetricCardData(
        title: l10n.expiryDaysLeft(30),
        shortTitle: 'Cert Expiry',
        value: '$expiringCount',
        icon: Icons.timer_outlined,
        color: expiringCount > 0 ? AppTheme.orange : AppTheme.emerald,
      ),
    ];
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final suppliersAsync = ref.watch(suppliersProvider);
    final perms = ref.watch(currentPermissionsProvider).valueOrNull;
    final canCreate = perms?.can('master_data.create') ?? false;
    final canEdit = perms?.can('master_data.edit') ?? false;
    final canDelete = perms?.can('master_data.delete') ?? false;
    final isDark = Theme.of(context).brightness == Brightness.dark;

    return Scaffold(
      backgroundColor: isDark ? AppTheme.darkScaffoldBackground : AppTheme.cloudWhite,
      appBar: PageHeader(
        icon: Icons.local_shipping_outlined,
        title: l10n.suppliersScreenTitle,
        subtitle: l10n.suppliersScreenSubtitle,
        actions: const [
          BackToDashboardButton(),
          SizedBox(width: 8),
        ],
      ),
      body: SelectionArea(
        child: Padding(
          padding: const EdgeInsetsDirectional.symmetric(horizontal: 16.0, vertical: 8.0),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              SuppliersFilterToolbar(
                searchController: _searchController,
                onSearchChanged: (val) {
                  setState(() {
                    _searchQuery = val.toLowerCase();
                  });
                },
                onAddSupplier: canCreate ? () => SupplierFormDialog.show(context) : null,
                onExtractAi: (canCreate || canEdit)
                    ? () => UniversalEntityExtractorDialog.showSupplierExtractor(
                          context,
                          onSaved: () => ref.read(suppliersProvider.notifier).fetchSuppliers(),
                        )
                    : null,
                canImport: canEdit,
                onCopyTsv: () {
                  final list = suppliersAsync.valueOrNull;
                  if (list != null && list.isNotEmpty) {
                    SuppliersFilterToolbar.copySuppliersTsv(context, list);
                  }
                },
                onRefresh: () => ref.read(suppliersProvider.notifier).fetchSuppliers(),
              ),
              const SizedBox(height: 8),

              // Metric Card Strip
              suppliersAsync.maybeWhen(
                data: (suppliers) => Padding(
                  padding: const EdgeInsetsDirectional.only(bottom: 8.0),
                  child: MetricCardStrip(metrics: _buildMetrics(context, suppliers)),
                ),
                orElse: () => const SizedBox.shrink(),
              ),

              Expanded(
                child: suppliersAsync.when(
                  loading: () => const AppLoadingState(),
                  error: (err, stack) => AppErrorState(
                    message: l10n.suppliersFetchError(err.toString()),
                    onRetry: () => ref.read(suppliersProvider.notifier).fetchSuppliers(),
                  ),
                  data: (suppliers) {
                    final filtered = suppliers.where((s) {
                      final q = _searchQuery;
                      return q.isEmpty ||
                          s.companyName.toLowerCase().contains(q) ||
                          s.supplierCode.toLowerCase().contains(q) ||
                          s.foreignExporterId.toLowerCase().contains(q) ||
                          s.foreignExporterCountry.toLowerCase().contains(q) ||
                          (s.brands?.toLowerCase().contains(q) ?? false);
                    }).toList();

                    if (filtered.isEmpty) {
                      return AppEmptyState(
                        message: l10n.noSuppliersFound,
                        subtitle: _searchQuery.isNotEmpty ? '${l10n.noResultsFound}: $_searchQuery' : null,
                      );
                    }

                    return SuppliersDataTable(
                      suppliers: filtered,
                      onView: (s) => SupplierDetailsDialog.show(
                        context,
                        s,
                        onEdit: canEdit ? () => SupplierFormDialog.show(context, supplierToEdit: s) : null,
                      ),
                      onEdit: canEdit ? (s) => SupplierFormDialog.show(context, supplierToEdit: s) : null,
                      onPrint: _handlePrint,
                      onToggleActive: canDelete ? _handleToggleActive : null,
                      onRouteIntelligence: (s) {
                        showRouteIntelligenceDialog(
                          context,
                          ref,
                          supplierId: s.supplierId!,
                          supplierName: s.companyName,
                        );
                      },
                      onScorecard: (s) {
                        showSupplierScorecardDialog(
                          context,
                          ref,
                          supplierId: s.supplierId!,
                          supplierName: s.companyName,
                          country: s.foreignExporterCountry,
                        );
                      },
                      onLedger: (s) {
                        showSupplierLedgerDialog(
                          context,
                          supplierId: s.supplierId!,
                          supplierName: s.companyName,
                        );
                      },
                      onGoeicVerification: (s) {
                        showGOEICVerificationDialog(
                          context,
                          ref,
                          supplierId: s.supplierId!,
                          supplierName: s.companyName,
                        );
                      },
                      onHistory: (s) {
                        RowHistoryDialog.show(
                          context,
                          entityType: 'Supplier',
                          entityId: s.supplierId!,
                          entityTitle: s.companyName,
                        );
                      },
                    );
                  },
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
