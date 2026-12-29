import 'package:flutter/material.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../models/import_company_model.dart';
import 'import_companies_filter_toolbar.dart';

/// جدول وقائمة الشركات المستوردة الموحدة
class ImportCompaniesDataTable extends StatelessWidget {
  final List<ImportCompanyModel> companies;
  final void Function(ImportCompanyModel company) onView;
  final void Function(ImportCompanyModel company)? onEdit;
  final void Function(ImportCompanyModel company) onPrint;
  final void Function(ImportCompanyModel company)? onToggleActive;
  final void Function(ImportCompanyModel company) onHistory;

  const ImportCompaniesDataTable({
    super.key,
    required this.companies,
    required this.onView,
    this.onEdit,
    required this.onPrint,
    this.onToggleActive,
    required this.onHistory,
  });

  Widget _buildExpiryBadge(BuildContext context, int daysLeft, String label) {
    final l10n = context.l10n;
    Color bg;
    Color fg;
    String statusText;

    if (daysLeft < 0) {
      bg = AppTheme.crimson.withValues(alpha: 0.15);
      fg = AppTheme.crimson;
      statusText = l10n.expiryExpired;
    } else if (daysLeft <= 30) {
      bg = AppTheme.orange.withValues(alpha: 0.15);
      fg = AppTheme.orange;
      statusText = l10n.expiryDaysLeft(daysLeft);
    } else {
      bg = AppTheme.emerald.withValues(alpha: 0.15);
      fg = AppTheme.emerald;
      statusText = l10n.expiryValidDays(daysLeft);
    }

    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(4)),
      child: Text(
        '$label: $statusText',
        style: TextStyle(color: fg, fontSize: 11, fontWeight: FontWeight.bold),
      ),
    );
  }

  Widget _buildActiveNoDateBadge(BuildContext context, String label) {
    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: AppTheme.cobalt.withValues(alpha: 0.1),
        borderRadius: BorderRadius.circular(4),
      ),
      child: Text(
        '$label: ${context.l10n.statusActive}',
        style: const TextStyle(color: AppTheme.cobalt, fontSize: 11, fontWeight: FontWeight.bold),
      ),
    );
  }

  Widget _buildCopyableIdBadge({
    required BuildContext context,
    required String label,
    required String value,
    required IconData icon,
  }) {
    final l10n = context.l10n;
    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 4),
      decoration: BoxDecoration(
        color: AppTheme.cloudWhite,
        borderRadius: BorderRadius.circular(6),
        border: Border.all(color: AppTheme.border),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 14, color: AppTheme.cobalt),
          const SizedBox(width: 4),
          Text('$label: ', style: const TextStyle(fontSize: 11, color: AppTheme.textSecondary, fontWeight: FontWeight.w500)),
          SelectableText(
            value.isEmpty ? '-' : value,
            style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: AppTheme.charcoal),
          ),
          if (value.isNotEmpty && value != '-' && value != '—') ...[
            const SizedBox(width: 4),
            Tooltip(
              message: '${l10n.importCompaniesCopyFieldTooltip}: $label',
              child: InkWell(
                onTap: () => CopyHelper.copy(context, value),
                borderRadius: BorderRadius.circular(4),
                child: const Padding(
                  padding: EdgeInsetsDirectional.all(2.0),
                  child: Icon(Icons.copy_rounded, size: 12, color: AppTheme.textSecondary),
                ),
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildCompanyRow(BuildContext context, ImportCompanyModel company) {
    final l10n = context.l10n;
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    final isActive = company.isActive;

    return GestureDetector(
      onSecondaryTapDown: (details) {
        RowContextMenuHelper.showContextMenu(
          context: context,
          globalPosition: details.globalPosition,
          codeToCopy: company.importerId ?? company.importerName,
          onView: () => onView(company),
          onEdit: onEdit != null ? () => onEdit!(company) : null,
          onHistory: () => onHistory(company),
          isActive: isActive,
          onToggleActive: onToggleActive != null ? () => onToggleActive!(company) : null,
        );
      },
      child: Opacity(
        opacity: isActive ? 1.0 : 0.6,
        child: Padding(
          padding: const EdgeInsetsDirectional.symmetric(vertical: 12.0),
          child: Row(
            children: [
              // Quick Copy Summary Button
              Tooltip(
                message: l10n.importCompanyCopySummaryBtn,
                child: IconButton(
                  icon: const Icon(Icons.copy_all_rounded, size: 18, color: AppTheme.cobalt),
                  onPressed: () {
                    final summary = ImportCompaniesFilterToolbar.buildCompanySummary(context, company);
                    CopyHelper.copy(context, summary, customMessage: l10n.importCompanyCopySummarySuccess);
                  },
                ),
              ),
              const SizedBox(width: 4),

              // Standard 4-Action Row Pill: View, Edit, Print, Delete
              RowActionsPill(
                onView: () => onView(company),
                onEdit: onEdit != null ? () => onEdit!(company) : null,
                onPrint: () => onPrint(company),
                onDelete: onToggleActive != null ? () => onToggleActive!(company) : null,
                deleteTooltip: isActive ? l10n.deactivateCompanyTooltip : l10n.activateCompanyTooltip,
              ),
              const SizedBox(width: 8),
              // Icon Avatar
              Container(
                width: 48,
                height: 48,
                decoration: BoxDecoration(
                  color: (isActive ? AppTheme.cobalt : AppTheme.textSecondary).withValues(alpha: 0.1),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Icon(Icons.business, color: isActive ? AppTheme.cobalt : AppTheme.textSecondary),
              ),
              const SizedBox(width: 16),

              // Name & Status Badge
              Expanded(
                flex: 3,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Flexible(
                          child: SelectableText(
                            company.importerName,
                            style: TextStyle(
                              fontWeight: FontWeight.bold,
                              fontSize: 16,
                              color: isActive ? AppTheme.charcoal : AppTheme.textStrong,
                              decoration: isActive ? TextDecoration.none : TextDecoration.lineThrough,
                            ),
                          ),
                        ),
                        const SizedBox(width: 6),
                        Tooltip(
                          message: l10n.importCompaniesCopyFieldTooltip,
                          child: InkWell(
                            onTap: () => CopyHelper.copy(context, company.importerName),
                            borderRadius: BorderRadius.circular(4),
                            child: const Padding(
                              padding: EdgeInsetsDirectional.all(2.0),
                              child: Icon(Icons.copy_rounded, size: 14, color: AppTheme.textSecondary),
                            ),
                          ),
                        ),
                        const SizedBox(width: 8),
                        // Active/Deactive Badge
                        AppStatusBadge(
                          label: isActive ? l10n.statusActive : l10n.statusInactive,
                          severity: isActive ? AppSeverity.success : AppSeverity.danger,
                          size: AppStatusBadgeSize.small,
                        ),
                      ],
                    ),
                    const SizedBox(height: 6),
                    Wrap(
                      spacing: 8,
                      runSpacing: 4,
                      crossAxisAlignment: WrapCrossAlignment.center,
                      children: [
                        _buildCopyableIdBadge(
                          context: context,
                          label: l10n.importerCardIdLabelShort,
                          value: company.importerId ?? '—',
                          icon: Icons.badge_outlined,
                        ),
                        _buildCopyableIdBadge(
                          context: context,
                          label: l10n.vatTaxIdLabelShort,
                          value: company.vatId ?? '-',
                          icon: Icons.receipt_long_outlined,
                        ),
                        _buildCopyableIdBadge(
                          context: context,
                          label: l10n.commercialRegLabelShort,
                          value: company.registrationNumber ?? '-',
                          icon: Icons.app_registration_outlined,
                        ),
                      ],
                    ),
                  ],
                ),
              ),

              // Expiry Cards
              Expanded(
                flex: 2,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    _buildExpiryBadge(context, company.daysUntilImporterIdExpiry, l10n.badgeImportId),
                    const SizedBox(height: 4),
                    _buildExpiryBadge(context, company.daysUntilVatExpiry, l10n.badgeVatExpiry),
                    const SizedBox(height: 4),
                    _buildExpiryBadge(context, company.daysUntilRegExpiry, l10n.badgeComReg),
                    if (company.daysUntilIsoExpiry != null) ...[
                      const SizedBox(height: 4),
                      _buildExpiryBadge(context, company.daysUntilIsoExpiry!, isAr ? 'آيزو' : 'ISO'),
                    ] else if (company.hasIso) ...[
                      const SizedBox(height: 4),
                      _buildActiveNoDateBadge(context, isAr ? 'آيزو' : 'ISO'),
                    ],
                    if (company.daysUntilDecree43Expiry != null) ...[
                      const SizedBox(height: 4),
                      _buildExpiryBadge(context, company.daysUntilDecree43Expiry!, isAr ? 'قرار 43' : 'Decree 43'),
                    ] else if (company.registeredDecree43) ...[
                      const SizedBox(height: 4),
                      _buildActiveNoDateBadge(context, isAr ? 'قرار 43' : 'Decree 43'),
                    ],
                    if (company.daysUntilWhiteListExpiry != null) ...[
                      const SizedBox(height: 4),
                      _buildExpiryBadge(context, company.daysUntilWhiteListExpiry!, isAr ? 'القائمة البيضاء' : 'White List'),
                    ] else if (company.whiteListRegistered) ...[
                      const SizedBox(height: 4),
                      _buildActiveNoDateBadge(context, isAr ? 'القائمة البيضاء' : 'White List'),
                    ],
                    if (company.daysUntilWipoExpiry != null) ...[
                      const SizedBox(height: 4),
                      _buildExpiryBadge(context, company.daysUntilWipoExpiry!, 'WIPO'),
                    ] else if (company.hasWipo) ...[
                      const SizedBox(height: 4),
                      _buildActiveNoDateBadge(context, 'WIPO'),
                    ],
                    if (company.daysUntilEuipoExpiry != null) ...[
                      const SizedBox(height: 4),
                      _buildExpiryBadge(context, company.daysUntilEuipoExpiry!, 'EUIPO'),
                    ] else if (company.hasEuipo) ...[
                      const SizedBox(height: 4),
                      _buildActiveNoDateBadge(context, 'EUIPO'),
                    ],
                    if (company.daysUntilGlobalBrandExpiry != null) ...[
                      const SizedBox(height: 4),
                      _buildExpiryBadge(context, company.daysUntilGlobalBrandExpiry!, isAr ? 'علامة عالمية' : 'Global Brand'),
                    ] else if (company.hasGlobalBrand) ...[
                      const SizedBox(height: 4),
                      _buildActiveNoDateBadge(context, isAr ? 'علامة عالمية' : 'Global Brand'),
                    ],
                    if (company.daysUntilIso9001Expiry != null) ...[
                      const SizedBox(height: 4),
                      _buildExpiryBadge(context, company.daysUntilIso9001Expiry!, 'ISO 9001'),
                    ] else if (company.hasIso9001) ...[
                      const SizedBox(height: 4),
                      _buildActiveNoDateBadge(context, 'ISO 9001'),
                    ],
                    if (company.daysUntilNafezaTokenExpiry != null) ...[
                      const SizedBox(height: 4),
                      _buildExpiryBadge(context, company.daysUntilNafezaTokenExpiry!, isAr ? 'نافذة' : 'Nafeza'),
                    ],
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return SelectionArea(
      child: Container(
        decoration: BoxDecoration(
          color: AppTheme.surfaceOf(context),
          borderRadius: BorderRadius.circular(12),
          boxShadow: [
            BoxShadow(
              color: AppTheme.black.withValues(alpha: 0.04),
              blurRadius: 10,
              offset: const Offset(0, 4),
            ),
          ],
        ),
        child: ListView.separated(
          padding: const EdgeInsetsDirectional.all(16),
          itemCount: companies.length,
          separatorBuilder: (_, __) => const Divider(height: 1),
          itemBuilder: (context, index) {
            return _buildCompanyRow(context, companies[index]);
          },
        ),
      ),
    );
  }
}
