import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/searchable_dropdown_field.dart';
import '../../../../core/widgets/universal_entity_extractor_dialog.dart';
import '../../../import_companies/models/import_company_model.dart';
import '../../../import_companies/providers/import_companies_provider.dart';
import '../../../suppliers/models/supplier_model.dart';
import '../../../suppliers/providers/suppliers_provider.dart';

/// Company and Supplier selector with quick AI coding actions for the PO form.
class POFormPartiesSection extends ConsumerWidget {
  final List<ImportCompanyModel> companies;
  final List<SupplierModel> suppliers;
  final int? selectedCompanyId;
  final ValueChanged<int?> onCompanyChanged;
  final int? selectedSupplierId;
  final ValueChanged<int?> onSupplierChanged;

  const POFormPartiesSection({
    super.key,
    required this.companies,
    required this.suppliers,
    required this.selectedCompanyId,
    required this.onCompanyChanged,
    required this.selectedSupplierId,
    required this.onSupplierChanged,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final isArabic = l.isArabic;

    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              SearchableDropdownField<int?>(
                value: selectedCompanyId,
                labelText: isArabic ? 'الشركة المستوردة' : 'Importing Company',
                validator: (_) => selectedCompanyId == null ? l.requiredField : null,
                items: companies
                    .map((c) => SearchableDropdownItem<int?>(
                          value: c.companyId,
                          label: c.importerName,
                        ))
                    .toList(),
                onChanged: onCompanyChanged,
              ),
              const SizedBox(height: 3),
              InkWell(
                onTap: () => UniversalEntityExtractorDialog.show(
                  context,
                  initialTarget: EntityTarget.company,
                  onSaved: () => ref.read(importCompaniesProvider.notifier).fetchCompanies(),
                ),
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 2),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Icon(Icons.domain_add, size: 13, color: AppTheme.cobalt),
                      const SizedBox(width: 4),
                      Flexible(
                        child: Text(
                          isArabic ? '+ تكويد شركة مستوردة ذكياً' : '+ AI Import Company Coding',
                          style: const TextStyle(fontSize: 10.5, color: AppTheme.cobalt, fontWeight: FontWeight.bold),
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              SearchableDropdownField<int?>(
                value: selectedSupplierId,
                labelText: isArabic ? 'المورد الأجنبي' : 'Supplier',
                validator: (_) => selectedSupplierId == null ? l.requiredField : null,
                items: suppliers
                    .map((s) => SearchableDropdownItem<int?>(
                          value: s.supplierId,
                          label: s.companyName,
                        ))
                    .toList(),
                onChanged: onSupplierChanged,
              ),
              const SizedBox(height: 3),
              InkWell(
                onTap: () => UniversalEntityExtractorDialog.show(
                  context,
                  initialTarget: EntityTarget.supplier,
                  onSaved: () => ref.read(suppliersProvider.notifier).fetchSuppliers(),
                ),
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 2),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Icon(Icons.auto_awesome, size: 13, color: AppTheme.cobalt),
                      const SizedBox(width: 4),
                      Flexible(
                        child: Text(
                          isArabic ? '+ تكويد مورد جديد ذكياً' : '+ AI Supplier Coding',
                          style: const TextStyle(fontSize: 10.5, color: AppTheme.cobalt, fontWeight: FontWeight.bold),
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }
}
