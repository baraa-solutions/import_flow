import 'package:frontend/core/widgets/wht_subject_field.dart';
import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/widgets/widgets.dart';
import 'supplier_form_controllers.dart';

/// Company name, registration, type, country and address fields for SupplierFormDialog
class SupplierGeneralInfoFields extends StatelessWidget {
  final SupplierFormControllers controllers;
  final ValueChanged<VoidCallback> onStateChanged;

  static const List<String> supplierTypeOptions = [
    'Manufacturer',
    'Foreign Supplier / Trader',
    'Authorized Agent / Distributor',
    'Exporter',
  ];

  static const List<String> regTypeOptions = [
    'Factory Registration',
    'Foreign Exporter Number (Nafeza)',
    'Company Registration Number',
    'VAT Number',
    'Tax Number',
    'Commercial Register',
  ];

  const SupplierGeneralInfoFields({
    super.key,
    required this.controllers,
    required this.onStateChanged,
  });

  String _getSupplierTypeLabel(BuildContext context, String type) {
    final l10n = context.l10n;
    switch (type) {
      case 'Manufacturer':
        return l10n.supplierTypeManufacturer;
      case 'Foreign Supplier / Trader':
        return l10n.supplierTypeTrader;
      case 'Authorized Agent / Distributor':
        return l10n.supplierTypeAgent;
      case 'Exporter':
        return l10n.supplierTypeExporter;
      default:
        return type;
    }
  }

  String _getRegTypeLabel(BuildContext context, String type) {
    final l10n = context.l10n;
    switch (type) {
      case 'Factory Registration':
        return l10n.regTypeFactory;
      case 'Foreign Exporter Number (Nafeza)':
        return l10n.regTypeNafezaExporter;
      case 'Company Registration Number':
        return l10n.regTypeCompanyReg;
      case 'VAT Number':
        return l10n.regTypeVat;
      case 'Tax Number':
        return l10n.regTypeTax;
      case 'Commercial Register':
        return l10n.regTypeCommercial;
      default:
        return type;
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        CustomTextField(
          controller: controllers.nameCtrl,
          suffixIcon: controllers.buildCopySuffix(context, controllers.nameCtrl),
          label: l10n.supplierCompanyNameLabel,
          icon: Icons.business,
          isRequired: true,
          hint: l10n.supplierCompanyNameHint,
        ),
        const SizedBox(height: 16),
        Row(
          children: [
            Expanded(
              child: SearchableDropdownField<String>(
                value: supplierTypeOptions.contains(controllers.selectedSupplierType)
                    ? controllers.selectedSupplierType
                    : supplierTypeOptions.first,
                labelText: l10n.supplierTypeLabel,
                items: supplierTypeOptions
                    .map((type) => SearchableDropdownItem<String>(
                          value: type,
                          label: _getSupplierTypeLabel(context, type),
                        ))
                    .toList(),
                onChanged: (val) {
                  if (val != null) {
                    onStateChanged(() => controllers.selectedSupplierType = val);
                  }
                },
              ),
            ),
            const SizedBox(width: 16),
            Expanded(
              child: SearchableDropdownField<String>(
                value: regTypeOptions.contains(controllers.selectedRegType)
                    ? controllers.selectedRegType
                    : regTypeOptions.first,
                labelText: l10n.supplierRegTypeLabel,
                items: regTypeOptions
                    .map((type) => SearchableDropdownItem<String>(
                          value: type,
                          label: _getRegTypeLabel(context, type),
                        ))
                    .toList(),
                onChanged: (val) {
                  if (val != null) {
                    onStateChanged(() => controllers.selectedRegType = val);
                  }
                },
              ),
            ),
          ],
        ),
        const SizedBox(height: 16),
        Row(
          children: [
            Expanded(
              child: CustomTextField(
                controller: controllers.expIdCtrl,
                suffixIcon: controllers.buildCopySuffix(context, controllers.expIdCtrl),
                label: l10n.supplierForeignExporterIdLabel,
                icon: Icons.badge,
                isRequired: true,
                hint: l10n.foreignExporterIdHint,
              ),
            ),
            const SizedBox(width: 16),
            Expanded(
              child: CustomTextField(
                controller: controllers.cargoxPlatformIdCtrl,
                suffixIcon: controllers.buildCopySuffix(context, controllers.cargoxPlatformIdCtrl),
                label: l10n.cargoxIdLabel,
                icon: Icons.verified_user_outlined,
                hint: l10n.cargoxIdHint,
              ),
            ),
          ],
        ),
        const SizedBox(height: 16),
        Row(
          children: [
            Expanded(
              child: CustomTextField(
                controller: controllers.countryCtrl,
                suffixIcon: controllers.buildCopySuffix(context, controllers.countryCtrl),
                label: l10n.supplierCountryLabel,
                icon: Icons.flag,
                isRequired: true,
                hint: l10n.supplierCountryHint,
              ),
            ),
            const SizedBox(width: 16),
            Expanded(
              child: CustomTextField(
                controller: controllers.countryCodeCtrl,
                suffixIcon: controllers.buildCopySuffix(context, controllers.countryCodeCtrl),
                label: l10n.supplierCountryCodeLabel,
                icon: Icons.code,
                isRequired: true,
                hint: l10n.supplierCountryCodeHint,
              ),
            ),
          ],
        ),
        const SizedBox(height: 16),
        WhtProfileField(
          subject: controllers.whtSubject,
          country: controllers.countryCtrl,
          code: controllers.countryCodeCtrl,
        ),
        CustomTextField(
          controller: controllers.addressCtrl,
          suffixIcon: controllers.buildCopySuffix(context, controllers.addressCtrl),
          label: l10n.supplierAddressLabel,
          icon: Icons.location_on,
          isRequired: true,
          hint: l10n.supplierAddressHint,
        ),
      ],
    );
  }
}
