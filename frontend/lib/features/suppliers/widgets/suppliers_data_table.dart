import '../../../core/widgets/certificate_expiry.dart' as company;
import 'package:flutter/material.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../models/supplier_model.dart';
import 'suppliers_filter_toolbar.dart';

/// جدول وقائمة الموردين الموحدة
class SuppliersDataTable extends StatelessWidget {
  final List<SupplierModel> suppliers;
  final void Function(SupplierModel supplier) onView;
  final void Function(SupplierModel supplier)? onEdit;
  final void Function(SupplierModel supplier) onPrint;
  final void Function(SupplierModel supplier)? onToggleActive;
  final void Function(SupplierModel supplier) onHistory;
  final void Function(SupplierModel supplier)? onRouteIntelligence;
  final void Function(SupplierModel supplier)? onScorecard;
  final void Function(SupplierModel supplier)? onLedger;
  final void Function(SupplierModel supplier)? onGoeicVerification;

  const SuppliersDataTable({
    super.key,
    required this.suppliers,
    required this.onView,
    this.onEdit,
    required this.onPrint,
    this.onToggleActive,
    required this.onHistory,
    this.onRouteIntelligence,
    this.onScorecard,
    this.onLedger,
    this.onGoeicVerification,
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

  Widget _buildSupplierRow(BuildContext context, SupplierModel supplier) {
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    final l10n = context.l10n;
    final isActive = supplier.isActive;

    return GestureDetector(
      onSecondaryTapDown: (details) {
        RowContextMenuHelper.showContextMenu(
          context: context,
          globalPosition: details.globalPosition,
          codeToCopy: supplier.supplierCode,
          onView: () => onView(supplier),
          onEdit: onEdit != null ? () => onEdit!(supplier) : null,
          onHistory: () => onHistory(supplier),
          isActive: isActive,
          onToggleActive: onToggleActive != null ? () => onToggleActive!(supplier) : null,
        );
      },
      child: Opacity(
        opacity: isActive ? 1.0 : 0.6,
        child: Padding(
          padding: const EdgeInsetsDirectional.symmetric(vertical: 12.0),
          child: Row(
            children: [
              // Standard 4-Action Row Pill: View, Edit, Print, Delete
              RowActionsPill(
                onView: () => onView(supplier),
                onEdit: onEdit != null ? () => onEdit!(supplier) : null,
                onPrint: () => onPrint(supplier),
                onDelete: onToggleActive != null ? () => onToggleActive!(supplier) : null,
                deleteTooltip: isActive ? l10n.deactivateSupplierTooltip : l10n.activateSupplierTooltip,
              ),
              const SizedBox(width: 4),
              // Quick Copy Supplier Summary Button
              IconButton(
                icon: const Icon(Icons.copy_all_rounded, color: AppTheme.cobalt, size: 20),
                tooltip: l10n.supplierCopySummaryBtn,
                onPressed: () => CopyHelper.copy(
                  context,
                  SuppliersFilterToolbar.buildSupplierSummary(context, supplier),
                  customMessage: l10n.supplierCopySummarySuccess,
                ),
              ),
              // AI Route Intelligence & GOEIC Compliance Buttons
              if (supplier.supplierId != null) ...[
                if (onRouteIntelligence != null)
                  IconButton(
                    icon: const Icon(Icons.auto_awesome, color: AppTheme.cobalt, size: 20),
                    tooltip: l10n.routeIntelligenceBtnTooltip,
                    onPressed: () => onRouteIntelligence!(supplier),
                  ),
                if (onScorecard != null)
                  IconButton(
                    icon: const Icon(Icons.workspace_premium_outlined, color: AppTheme.orange, size: 20),
                    tooltip: l10n.supplierScorecardBtnTooltip,
                    onPressed: () => onScorecard!(supplier),
                  ),
                if (onLedger != null)
                  IconButton(
                    icon: const Icon(Icons.account_balance_wallet_outlined, color: AppTheme.charcoal, size: 20),
                    tooltip: l10n.supplierLedgerBtnTooltip,
                    onPressed: () => onLedger!(supplier),
                  ),
                if (onGoeicVerification != null)
                  IconButton(
                    icon: const Icon(Icons.verified_user_outlined, color: AppTheme.emerald, size: 20),
                    tooltip: l10n.goeicVerificationBtnTooltip,
                    onPressed: () => onGoeicVerification!(supplier),
                  ),
                const SizedBox(width: 4),
              ],
              const SizedBox(width: 8),
              // Icon Avatar
              Container(
                width: 48,
                height: 48,
                decoration: BoxDecoration(
                  color: (isActive ? AppTheme.cobalt : AppTheme.textSecondary).withValues(alpha: 0.1),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Icon(Icons.factory, color: isActive ? AppTheme.cobalt : AppTheme.textSecondary),
              ),
              const SizedBox(width: 16),

              // Supplier Code & Name
              Expanded(
                flex: 3,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Tooltip(
                          message: l10n.supplierCodeBadgeLabel,
                          child: InkWell(
                            borderRadius: BorderRadius.circular(4),
                            onTap: () => CopyHelper.copy(context, supplier.supplierCode),
                            child: Container(
                              padding: const EdgeInsetsDirectional.symmetric(horizontal: 6, vertical: 2),
                              decoration: BoxDecoration(
                                color: AppTheme.charcoal.withValues(alpha: 0.1),
                                borderRadius: BorderRadius.circular(4),
                              ),
                              child: Row(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  Text(
                                    supplier.supplierCode,
                                    style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12, color: AppTheme.charcoal),
                                  ),
                                  const SizedBox(width: 4),
                                  const Icon(Icons.copy_rounded, size: 11, color: AppTheme.charcoal),
                                ],
                              ),
                            ),
                          ),
                        ),
                        const SizedBox(width: 8),
                        Flexible(
                          child: Text(
                            supplier.companyName,
                            style: TextStyle(
                              fontWeight: FontWeight.bold,
                              fontSize: 16,
                              color: isActive ? AppTheme.charcoal : AppTheme.textStrong,
                              decoration: isActive ? TextDecoration.none : TextDecoration.lineThrough,
                            ),
                          ),
                        ),
                        const SizedBox(width: 4),
                        IconButton(
                          icon: const Icon(Icons.copy_rounded, size: 14, color: AppTheme.textSecondary),
                          tooltip: l10n.suppliersCopyFieldTooltip,
                          splashRadius: 16,
                          padding: EdgeInsetsDirectional.zero,
                          constraints: const BoxConstraints(),
                          onPressed: () => CopyHelper.copy(context, supplier.companyName),
                        ),
                        const SizedBox(width: 8),
                        AppStatusBadge(
                          label: isActive ? l10n.statusActive : l10n.statusInactive,
                          severity: isActive ? AppSeverity.success : AppSeverity.danger,
                          size: AppStatusBadgeSize.small,
                        ),
                      ],
                    ),
                    const SizedBox(height: 4),
                    Text(
                      l10n.supplierRowMeta(supplier.foreignExporterId, supplier.cargoxPlatformId, supplier.address, supplier.brands),
                      style: TextStyle(fontSize: 13, color: AppTheme.textMutedOf(context)),
                    ),
                    if (supplier.soonestCertificateExpiry != null) ...[
                      const SizedBox(height: 4),
                      company.CertificateExpiryBadge(
                        key: ValueKey('supplierCertExpiry_${supplier.supplierId}'),
                        expiry: supplier.soonestCertificateExpiry,
                        isArabic: Localizations.localeOf(context).languageCode == 'ar',
                        prefix: Localizations.localeOf(context).languageCode == 'ar' ? 'الشهادات' : 'Certificates',
                      ),
                    ],
                  ],
                ),
              ),

              // Country & Code Badge
              Expanded(
                flex: 2,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Container(
                          padding: const EdgeInsetsDirectional.symmetric(horizontal: 6, vertical: 2),
                          decoration: BoxDecoration(
                            color: AppTheme.orange.withValues(alpha: 0.15),
                            borderRadius: BorderRadius.circular(4),
                          ),
                          child: Text(
                            supplier.foreignExporterCountryCode.toUpperCase(),
                            style: const TextStyle(color: AppTheme.orange, fontSize: 11, fontWeight: FontWeight.bold),
                          ),
                        ),
                        const SizedBox(width: 6),
                        Text(supplier.foreignExporterCountry, style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w500)),
                      ],
                    ),
                    const SizedBox(height: 4),
                    Text(
                      l10n.supplierTypeAndReg(
                        SuppliersFilterToolbar.getSupplierTypeLabel(context, supplier.supplierType),
                        SuppliersFilterToolbar.getRegTypeLabel(context, supplier.registrationType),
                      ),
                      style: const TextStyle(fontSize: 11, color: AppTheme.textSecondary),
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
                    if (supplier.daysUntilIsoExpiry != null) ...[
                      _buildExpiryBadge(context, supplier.daysUntilIsoExpiry!, isAr ? 'آيزو' : 'ISO'),
                      const SizedBox(height: 4),
                    ] else if (supplier.hasIso) ...[
                      _buildActiveNoDateBadge(context, isAr ? 'آيزو' : 'ISO'),
                      const SizedBox(height: 4),
                    ],
                    if (supplier.daysUntilDecree43Expiry != null) ...[
                      _buildExpiryBadge(context, supplier.daysUntilDecree43Expiry!, isAr ? 'قرار 43' : 'Decree 43'),
                      const SizedBox(height: 4),
                    ] else if (supplier.registeredDecree43) ...[
                      _buildActiveNoDateBadge(context, isAr ? 'قرار 43' : 'Decree 43'),
                      const SizedBox(height: 4),
                    ],
                    if (supplier.daysUntilWhiteListExpiry != null) ...[
                      _buildExpiryBadge(context, supplier.daysUntilWhiteListExpiry!, isAr ? 'القائمة البيضاء' : 'White List'),
                      const SizedBox(height: 4),
                    ] else if (supplier.whiteListRegistered) ...[
                      _buildActiveNoDateBadge(context, isAr ? 'القائمة البيضاء' : 'White List'),
                      const SizedBox(height: 4),
                    ],
                    if (supplier.daysUntilWipoExpiry != null) ...[
                      _buildExpiryBadge(context, supplier.daysUntilWipoExpiry!, 'WIPO'),
                      const SizedBox(height: 4),
                    ] else if (supplier.hasWipo) ...[
                      _buildActiveNoDateBadge(context, 'WIPO'),
                      const SizedBox(height: 4),
                    ],
                    if (supplier.daysUntilEuipoExpiry != null) ...[
                      _buildExpiryBadge(context, supplier.daysUntilEuipoExpiry!, 'EUIPO'),
                      const SizedBox(height: 4),
                    ] else if (supplier.hasEuipo) ...[
                      _buildActiveNoDateBadge(context, 'EUIPO'),
                      const SizedBox(height: 4),
                    ],
                    if (supplier.daysUntilGlobalBrandExpiry != null) ...[
                      _buildExpiryBadge(context, supplier.daysUntilGlobalBrandExpiry!, isAr ? 'علامة عالمية' : 'Global Brand'),
                      const SizedBox(height: 4),
                    ] else if (supplier.hasGlobalBrand) ...[
                      _buildActiveNoDateBadge(context, isAr ? 'علامة عالمية' : 'Global Brand'),
                      const SizedBox(height: 4),
                    ],
                    if (supplier.daysUntilIso9001Expiry != null) ...[
                      _buildExpiryBadge(context, supplier.daysUntilIso9001Expiry!, 'ISO 9001'),
                      const SizedBox(height: 4),
                    ] else if (supplier.hasIso9001) ...[
                      _buildActiveNoDateBadge(context, 'ISO 9001'),
                      const SizedBox(height: 4),
                    ],
                    if (supplier.daysUntilNafezaTokenExpiry != null) ...[
                      _buildExpiryBadge(context, supplier.daysUntilNafezaTokenExpiry!, isAr ? 'نافذة' : 'Nafeza'),
                      const SizedBox(height: 4),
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
          border: Border.all(color: AppTheme.borderOf(context)),
          boxShadow: [
            BoxShadow(
              color: AppTheme.isDark(context) ? AppTheme.black.withValues(alpha: 0.26) : AppTheme.black.withValues(alpha: 0.04),
              blurRadius: 10,
              offset: const Offset(0, 4),
            ),
          ],
        ),
        child: ListView.separated(
          padding: const EdgeInsetsDirectional.all(16),
          itemCount: suppliers.length,
          separatorBuilder: (_, __) => const Divider(height: 1),
          itemBuilder: (context, index) {
            return _buildSupplierRow(context, suppliers[index]);
          },
        ),
      ),
    );
  }
}
