import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/export/widgets/export_language_dialog.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/services/master_data_export_service.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../../audit_logs/widgets/row_history_dialog.dart';
import '../../auth/providers/current_permissions_provider.dart';
import '../models/import_company_model.dart';
import '../providers/import_companies_provider.dart';
import '../widgets/import_companies_data_table.dart';
import '../widgets/import_companies_filter_toolbar.dart';
import '../widgets/import_company_details_dialog.dart';
import '../widgets/import_company_form_dialog.dart';

/// الشاشة الرئيسية المنسقة للشركات المستوردة المصرية (Type B Master Data Screen)
class ImportCompaniesScreen extends ConsumerStatefulWidget {
  const ImportCompaniesScreen({super.key});

  @override
  ConsumerState<ImportCompaniesScreen> createState() => _ImportCompaniesScreenState();
}

class _ImportCompaniesScreenState extends ConsumerState<ImportCompaniesScreen> {
  final TextEditingController _searchController = TextEditingController();
  String _searchQuery = '';

  @override
  void initState() {
    super.initState();
    Future.microtask(() {
      final companiesState = ref.read(importCompaniesProvider);
      if (!companiesState.isLoading) {
        ref.read(importCompaniesProvider.notifier).fetchCompanies();
      }
    });
  }

  @override
  void dispose() {
    _searchController.dispose();
    super.dispose();
  }

  Future<void> _handleToggleActive(ImportCompanyModel company) async {
    final l10n = context.l10n;
    final isActive = company.isActive;
    final confirm = await AppConfirmDialog.showToggleActive(
      context,
      isCurrentlyActive: isActive,
      entityName: company.importerName,
      message: isActive
          ? l10n.confirmDeactivateCompany(company.importerName)
          : l10n.confirmActivateCompany(company.importerName),
    );
    if (confirm == true && company.companyId != null) {
      await ref.read(importCompaniesProvider.notifier).toggleActiveStatus(company.companyId!, isActive);
    }
  }

  Future<void> _handlePrint(ImportCompanyModel company) async {
    final lang = await ExportLanguageDialog.show(context);
    if (lang != null) {
      await MasterDataExportService.printOrSaveImporterPdf(company, lang: lang);
    }
  }

  List<MetricCardData> _buildMetrics(BuildContext context, List<ImportCompanyModel> companies) {
    final l10n = context.l10n;
    final total = companies.length;
    final active = companies.where((c) => c.isActive).length;
    final compliant = companies.where((c) => c.hasIso || c.registeredDecree43 || c.whiteListRegistered).length;

    final expiringCount = companies.where((c) {
      final List<int?> days = [
        c.daysUntilImporterIdExpiry,
        c.daysUntilVatExpiry,
        c.daysUntilRegExpiry,
        c.daysUntilNafezaTokenExpiry,
        c.daysUntilIsoExpiry,
        c.daysUntilDecree43Expiry,
        c.daysUntilWhiteListExpiry,
        c.daysUntilWipoExpiry,
        c.daysUntilEuipoExpiry,
        c.daysUntilGlobalBrandExpiry,
        c.daysUntilIso9001Expiry,
      ];
      return days.any((d) => d != null && d <= 30);
    }).length;

    return [
      MetricCardData(
        title: l10n.importCompaniesScreenTitle,
        shortTitle: 'Importers',
        value: '$total',
        icon: Icons.business,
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
        title: l10n.complianceAndCertsHeader,
        shortTitle: 'Compliant',
        value: '$compliant',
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
    final companiesAsync = ref.watch(importCompaniesProvider);
    final perms = ref.watch(currentPermissionsProvider).valueOrNull;
    final canCreate = perms?.can('master_data.create') ?? false;
    final canEdit = perms?.can('master_data.edit') ?? false;
    final canDelete = perms?.can('master_data.delete') ?? false;
    final isDark = Theme.of(context).brightness == Brightness.dark;

    return Scaffold(
      backgroundColor: isDark ? AppTheme.darkScaffoldBackground : AppTheme.cloudWhite,
      appBar: PageHeader(
        icon: Icons.business,
        title: l10n.importCompaniesScreenTitle,
        subtitle: l10n.importCompaniesScreenSubtitle,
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
              ImportCompaniesFilterToolbar(
                searchController: _searchController,
                onSearchChanged: (val) {
                  setState(() {
                    _searchQuery = val.toLowerCase();
                  });
                },
                onAddCompany: canCreate ? () => ImportCompanyFormDialog.show(context) : null,
                onExtractAi: (canCreate || canEdit)
                    ? () => UniversalEntityExtractorDialog.showImporterExtractor(
                          context,
                          onSaved: () => ref.read(importCompaniesProvider.notifier).fetchCompanies(),
                        )
                    : null,
                canImport: canEdit,
                onCopyTsv: () {
                  final list = companiesAsync.valueOrNull;
                  if (list != null && list.isNotEmpty) {
                    ImportCompaniesFilterToolbar.copyCompaniesTsv(context, list);
                  }
                },
                onRefresh: () => ref.read(importCompaniesProvider.notifier).fetchCompanies(),
              ),
              const SizedBox(height: 8),

              // Metric Card Strip
              companiesAsync.maybeWhen(
                data: (companies) => Padding(
                  padding: const EdgeInsetsDirectional.only(bottom: 8.0),
                  child: MetricCardStrip(metrics: _buildMetrics(context, companies)),
                ),
                orElse: () => const SizedBox.shrink(),
              ),

              Expanded(
                child: companiesAsync.when(
                  loading: () => const AppLoadingState(),
                  error: (err, stack) => AppErrorState(
                    message: l10n.importersFetchError(err.toString()),
                    onRetry: () => ref.read(importCompaniesProvider.notifier).fetchCompanies(),
                  ),
                  data: (companies) {
                    final filtered = companies.where((c) {
                      return c.importerName.toLowerCase().contains(_searchQuery) ||
                          (c.importerId != null && c.importerId!.toLowerCase().contains(_searchQuery)) ||
                          (c.registrationNumber != null && c.registrationNumber!.toLowerCase().contains(_searchQuery)) ||
                          (c.primaryEmail != null && c.primaryEmail!.toLowerCase().contains(_searchQuery)) ||
                          (c.secondaryEmail != null && c.secondaryEmail!.toLowerCase().contains(_searchQuery)) ||
                          (c.phone != null && c.phone!.toLowerCase().contains(_searchQuery)) ||
                          (c.mobileNumber != null && c.mobileNumber!.toLowerCase().contains(_searchQuery)) ||
                          (c.website != null && c.website!.toLowerCase().contains(_searchQuery));
                    }).toList();

                    if (filtered.isEmpty) {
                      return AppEmptyState(
                        message: l10n.noImportCompaniesFound,
                        icon: Icons.business_outlined,
                      );
                    }

                    return ImportCompaniesDataTable(
                      companies: filtered,
                      onView: (c) => ImportCompanyDetailsDialog.show(
                        context,
                        c,
                        onEdit: canEdit ? () => ImportCompanyFormDialog.show(context, c) : null,
                      ),
                      onEdit: canEdit ? (c) => ImportCompanyFormDialog.show(context, c) : null,
                      onPrint: _handlePrint,
                      onToggleActive: canDelete ? _handleToggleActive : null,
                      onHistory: (c) {
                        RowHistoryDialog.show(
                          context,
                          entityType: 'ImportCompany',
                          entityId: c.companyId!,
                          entityTitle: c.importerName,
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
