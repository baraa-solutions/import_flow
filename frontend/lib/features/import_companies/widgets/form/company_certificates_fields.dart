import 'package:flutter/material.dart';

import '../../models/import_company_model.dart';
import 'company_nafeza_token_fields.dart';
import 'company_trademark_fields.dart';

/// Nafeza token and international certificates composite section for ImportCompanyFormDialog
class CompanyCertificatesFields extends StatelessWidget {
  final ImportCompanyModel? companyToEdit;
  final TextEditingController nafezaTokenCtrl;
  final bool obscureToken;
  final VoidCallback onToggleObscure;

  final DateTime? nafezaTokenExpiry;
  final ValueChanged<DateTime?> onNafezaTokenExpiryChanged;

  final bool hasWipo;
  final TextEditingController wipoCtrl;
  final DateTime? wipoExpiry;
  final ValueChanged<bool?> onWipoChanged;
  final ValueChanged<DateTime?> onWipoExpiryChanged;

  final bool hasEuipo;
  final TextEditingController euipoCtrl;
  final DateTime? euipoExpiry;
  final ValueChanged<bool?> onEuipoChanged;
  final ValueChanged<DateTime?> onEuipoExpiryChanged;

  final bool hasGlobalBrand;
  final TextEditingController globalBrandCtrl;
  final DateTime? globalBrandExpiry;
  final ValueChanged<bool?> onGlobalBrandChanged;
  final ValueChanged<DateTime?> onGlobalBrandExpiryChanged;

  final bool hasIso9001;
  final TextEditingController iso9001Ctrl;
  final DateTime? iso9001Expiry;
  final ValueChanged<bool?> onIso9001Changed;
  final ValueChanged<DateTime?> onIso9001ExpiryChanged;

  final Widget? Function(BuildContext, TextEditingController)? copySuffixBuilder;

  const CompanyCertificatesFields({
    super.key,
    this.companyToEdit,
    required this.nafezaTokenCtrl,
    required this.obscureToken,
    required this.onToggleObscure,
    this.nafezaTokenExpiry,
    required this.onNafezaTokenExpiryChanged,
    required this.hasWipo,
    required this.wipoCtrl,
    this.wipoExpiry,
    required this.onWipoChanged,
    required this.onWipoExpiryChanged,
    required this.hasEuipo,
    required this.euipoCtrl,
    this.euipoExpiry,
    required this.onEuipoChanged,
    required this.onEuipoExpiryChanged,
    required this.hasGlobalBrand,
    required this.globalBrandCtrl,
    this.globalBrandExpiry,
    required this.onGlobalBrandChanged,
    required this.onGlobalBrandExpiryChanged,
    required this.hasIso9001,
    required this.iso9001Ctrl,
    this.iso9001Expiry,
    required this.onIso9001Changed,
    required this.onIso9001ExpiryChanged,
    this.copySuffixBuilder,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        CompanyNafezaTokenFields(
          nafezaTokenCtrl: nafezaTokenCtrl,
          obscureToken: obscureToken,
          onToggleObscure: onToggleObscure,
          nafezaTokenExpiry: nafezaTokenExpiry,
          onNafezaTokenExpiryChanged: onNafezaTokenExpiryChanged,
          copySuffix: copySuffixBuilder?.call(context, nafezaTokenCtrl),
        ),
        const SizedBox(height: 16),
        CompanyTrademarkFields(
          hasWipo: hasWipo,
          wipoCtrl: wipoCtrl,
          wipoExpiry: wipoExpiry,
          onWipoChanged: onWipoChanged,
          onWipoExpiryChanged: onWipoExpiryChanged,
          hasEuipo: hasEuipo,
          euipoCtrl: euipoCtrl,
          euipoExpiry: euipoExpiry,
          onEuipoChanged: onEuipoChanged,
          onEuipoExpiryChanged: onEuipoExpiryChanged,
          hasGlobalBrand: hasGlobalBrand,
          globalBrandCtrl: globalBrandCtrl,
          globalBrandExpiry: globalBrandExpiry,
          onGlobalBrandChanged: onGlobalBrandChanged,
          onGlobalBrandExpiryChanged: onGlobalBrandExpiryChanged,
          hasIso9001: hasIso9001,
          iso9001Ctrl: iso9001Ctrl,
          iso9001Expiry: iso9001Expiry,
          onIso9001Changed: onIso9001Changed,
          onIso9001ExpiryChanged: onIso9001ExpiryChanged,
          copySuffixBuilder: copySuffixBuilder,
        ),
      ],
    );
  }
}
