import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/copyable_data_helper.dart';
import '../../../../core/widgets/whitelist_dynamic_fields.dart';
import '../../models/import_company_model.dart';

/// Controllers and mutable form state for ImportCompanyFormDialog
class CompanyFormControllers {
  final TextEditingController nameCtrl;
  final TextEditingController addressCtrl;
  final TextEditingController countryCtrl;
  final TextEditingController impIdCtrl;
  final TextEditingController vatIdCtrl;
  final TextEditingController regNumCtrl;

  DateTime impExpiry;
  DateTime vatExpiry;
  DateTime regExpiry;

  final TextEditingController phoneCtrl;
  final TextEditingController mobileCtrl;
  final TextEditingController faxCtrl;
  final TextEditingController emailCtrl;
  final TextEditingController secondaryEmailCtrl;
  final TextEditingController websiteCtrl;

  final TextEditingController nafezaTokenCtrl;
  bool obscureToken;
  DateTime? nafezaTokenExpiry;

  // Compliance Flags & Expiry
  bool hasIso;
  DateTime? isoExpiry;
  bool registeredDecree43;
  DateTime? decree43Expiry;
  bool whiteListRegistered;
  DateTime? whiteListExpiry;
  final WhiteListDynamicFieldsController whiteListController;

  // Trademark & Quality Flags & Expiry
  bool hasWipo;
  final TextEditingController wipoCtrl;
  DateTime? wipoExpiry;

  bool hasEuipo;
  final TextEditingController euipoCtrl;
  DateTime? euipoExpiry;

  bool hasGlobalBrand;
  final TextEditingController globalBrandCtrl;
  DateTime? globalBrandExpiry;

  bool hasIso9001;
  final TextEditingController iso9001Ctrl;
  DateTime? iso9001Expiry;

  CompanyFormControllers._({
    required this.nameCtrl,
    required this.addressCtrl,
    required this.countryCtrl,
    required this.impIdCtrl,
    required this.vatIdCtrl,
    required this.regNumCtrl,
    required this.impExpiry,
    required this.vatExpiry,
    required this.regExpiry,
    required this.phoneCtrl,
    required this.mobileCtrl,
    required this.faxCtrl,
    required this.emailCtrl,
    required this.secondaryEmailCtrl,
    required this.websiteCtrl,
    required this.nafezaTokenCtrl,
    required this.obscureToken,
    required this.nafezaTokenExpiry,
    required this.hasIso,
    required this.isoExpiry,
    required this.registeredDecree43,
    required this.decree43Expiry,
    required this.whiteListRegistered,
    required this.whiteListExpiry,
    required this.whiteListController,
    required this.hasWipo,
    required this.wipoCtrl,
    required this.wipoExpiry,
    required this.hasEuipo,
    required this.euipoCtrl,
    required this.euipoExpiry,
    required this.hasGlobalBrand,
    required this.globalBrandCtrl,
    required this.globalBrandExpiry,
    required this.hasIso9001,
    required this.iso9001Ctrl,
    required this.iso9001Expiry,
  });

  factory CompanyFormControllers.fromCompany(ImportCompanyModel? company) {
    final defaultExpiry = DateTime.now().add(const Duration(days: 365));
    return CompanyFormControllers._(
      nameCtrl: TextEditingController(text: company?.importerName ?? ''),
      addressCtrl: TextEditingController(text: company?.address ?? ''),
      countryCtrl: TextEditingController(text: company?.country ?? 'Egypt'),
      impIdCtrl: TextEditingController(text: company?.importerId ?? ''),
      vatIdCtrl: TextEditingController(text: company?.vatId ?? ''),
      regNumCtrl: TextEditingController(text: company?.registrationNumber ?? ''),
      impExpiry: company?.importerIdExpiry ?? defaultExpiry,
      vatExpiry: company?.vatIdExpiry ?? defaultExpiry,
      regExpiry: company?.registrationExpiry ?? defaultExpiry,
      phoneCtrl: TextEditingController(text: company?.phone ?? ''),
      mobileCtrl: TextEditingController(text: company?.mobile ?? ''),
      faxCtrl: TextEditingController(text: company?.fax ?? ''),
      emailCtrl: TextEditingController(text: company?.email ?? ''),
      secondaryEmailCtrl: TextEditingController(text: company?.secondaryEmail ?? ''),
      websiteCtrl: TextEditingController(text: company?.website ?? ''),
      nafezaTokenCtrl: TextEditingController(),
      obscureToken: true,
      nafezaTokenExpiry: company?.nafezaTokenExpiry,
      hasIso: (company?.hasIso ?? false) || company?.isoExpiry != null,
      isoExpiry: company?.isoExpiry,
      registeredDecree43: (company?.registeredDecree43 ?? false) || company?.decree43Expiry != null,
      decree43Expiry: company?.decree43Expiry,
      whiteListRegistered: (company?.whiteListRegistered ?? false) || company?.whiteListExpiry != null,
      whiteListExpiry: company?.whiteListExpiry,
      whiteListController: WhiteListDynamicFieldsController(
        initialCenters: company?.whiteListDistributionCenters,
        initialIndustries: company?.whiteListRegisteredIndustries,
      ),
      hasWipo: (company?.hasWipo ?? false) || company?.wipoExpiry != null || (company?.wipoNumber?.isNotEmpty ?? false),
      wipoCtrl: TextEditingController(text: company?.wipoNumber ?? ''),
      wipoExpiry: company?.wipoExpiry,
      hasEuipo: (company?.hasEuipo ?? false) || company?.euipoExpiry != null || (company?.euipoNumber?.isNotEmpty ?? false),
      euipoCtrl: TextEditingController(text: company?.euipoNumber ?? ''),
      euipoExpiry: company?.euipoExpiry,
      hasGlobalBrand: (company?.hasGlobalBrand ?? false) || company?.globalBrandExpiry != null || (company?.globalBrandNumber?.isNotEmpty ?? false),
      globalBrandCtrl: TextEditingController(text: company?.globalBrandNumber ?? ''),
      globalBrandExpiry: company?.globalBrandExpiry,
      hasIso9001: (company?.hasIso9001 ?? false) || company?.iso9001Expiry != null || (company?.iso9001Number?.isNotEmpty ?? false),
      iso9001Ctrl: TextEditingController(text: company?.iso9001Number ?? ''),
      iso9001Expiry: company?.iso9001Expiry,
    );
  }

  void dispose() {
    nameCtrl.dispose();
    addressCtrl.dispose();
    countryCtrl.dispose();
    impIdCtrl.dispose();
    vatIdCtrl.dispose();
    regNumCtrl.dispose();
    phoneCtrl.dispose();
    mobileCtrl.dispose();
    faxCtrl.dispose();
    emailCtrl.dispose();
    secondaryEmailCtrl.dispose();
    websiteCtrl.dispose();
    nafezaTokenCtrl.dispose();
    wipoCtrl.dispose();
    euipoCtrl.dispose();
    globalBrandCtrl.dispose();
    iso9001Ctrl.dispose();
    whiteListController.dispose();
  }

  Widget? buildCopySuffix(BuildContext context, TextEditingController controller) {
    if (controller.text.isEmpty) return null;
    return IconButton(
      icon: const Icon(Icons.copy_rounded, size: 16, color: AppTheme.textSecondary),
      tooltip: context.l10n.importCompaniesCopyFieldTooltip,
      onPressed: () => CopyHelper.copy(context, controller.text),
    );
  }

  ImportCompanyModel buildCompanyModel(ImportCompanyModel? base) {
    return ImportCompanyModel(
      companyId: base?.companyId,
      importerName: nameCtrl.text.trim(),
      address: addressCtrl.text.trim(),
      country: countryCtrl.text.trim(),
      importerId: impIdCtrl.text.trim(),
      vatId: vatIdCtrl.text.trim(),
      registrationNumber: regNumCtrl.text.trim(),
      importerIdExpiry: impExpiry,
      vatIdExpiry: vatExpiry,
      registrationExpiry: regExpiry,
      phone: phoneCtrl.text.trim().isEmpty ? null : phoneCtrl.text.trim(),
      mobile: mobileCtrl.text.trim().isEmpty ? null : mobileCtrl.text.trim(),
      fax: faxCtrl.text.trim().isEmpty ? null : faxCtrl.text.trim(),
      email: emailCtrl.text.trim().isEmpty ? null : emailCtrl.text.trim(),
      secondaryEmail: secondaryEmailCtrl.text.trim().isEmpty ? null : secondaryEmailCtrl.text.trim(),
      website: websiteCtrl.text.trim().isEmpty ? null : websiteCtrl.text.trim(),
      nafezaToken: nafezaTokenCtrl.text.trim().isEmpty ? null : nafezaTokenCtrl.text.trim(),
      hasNafezaToken: nafezaTokenCtrl.text.trim().isNotEmpty,
      nafezaTokenExpiry: nafezaTokenExpiry,
      hasIso: hasIso,
      isoExpiry: hasIso ? isoExpiry : null,
      registeredDecree43: registeredDecree43,
      decree43Expiry: registeredDecree43 ? decree43Expiry : null,
      whiteListRegistered: whiteListRegistered,
      whiteListExpiry: whiteListRegistered ? whiteListExpiry : null,
      whiteListDistributionCenters: whiteListController.buildDistributionCenters(whiteListRegistered),
      whiteListRegisteredIndustries: whiteListController.buildRegisteredIndustries(whiteListRegistered),
      hasWipo: hasWipo,
      wipoNumber: hasWipo ? wipoCtrl.text.trim() : null,
      wipoExpiry: hasWipo ? wipoExpiry : null,
      hasEuipo: hasEuipo,
      euipoNumber: hasEuipo ? euipoCtrl.text.trim() : null,
      euipoExpiry: hasEuipo ? euipoExpiry : null,
      hasGlobalBrand: hasGlobalBrand,
      globalBrandNumber: hasGlobalBrand ? globalBrandCtrl.text.trim() : null,
      globalBrandExpiry: hasGlobalBrand ? globalBrandExpiry : null,
      hasIso9001: hasIso9001,
      iso9001Number: hasIso9001 ? iso9001Ctrl.text.trim() : null,
      iso9001Expiry: hasIso9001 ? iso9001Expiry : null,
      isActive: base?.isActive ?? true,
    );
  }
}
