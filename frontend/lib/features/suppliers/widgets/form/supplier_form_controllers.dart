import 'package:frontend/core/widgets/wht_subject_field.dart';
import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/copyable_data_helper.dart';
import '../../../../core/widgets/whitelist_dynamic_fields.dart';
import '../../models/supplier_model.dart';

class SupplierFormControllers {
  final TextEditingController nameCtrl;
  String selectedSupplierType;
  String selectedRegType;
  final TextEditingController expIdCtrl;
  final TextEditingController cargoxPlatformIdCtrl;
  final ValueNotifier<bool> whtSubject;
  final TextEditingController countryCtrl;
  final TextEditingController countryCodeCtrl;
  final TextEditingController addressCtrl;
  final TextEditingController emailCtrl;
  final TextEditingController secondaryEmailCtrl;
  final TextEditingController phoneCtrl;
  final TextEditingController mobileCtrl;
  final TextEditingController faxCtrl;
  final TextEditingController websiteCtrl;
  final TextEditingController bankNameCtrl;
  final TextEditingController swiftCodeCtrl;
  final TextEditingController accountNumberCtrl;
  final TextEditingController ibanCtrl;
  final TextEditingController brandsCtrl;
  final TextEditingController notesCtrl;

  bool hasIso;
  bool registeredDecree43;
  bool whiteListRegistered;

  bool hasWipo;
  final TextEditingController wipoCtrl;
  bool hasEuipo;
  final TextEditingController euipoCtrl;
  bool hasGlobalBrand;
  final TextEditingController globalBrandCtrl;
  bool hasIso9001;
  final TextEditingController iso9001Ctrl;
  DateTime? nafezaTokenExpiry;
  DateTime? wipoExpiry;
  DateTime? euipoExpiry;
  DateTime? globalBrandExpiry;
  DateTime? iso9001Expiry;
  DateTime? isoExpiry;
  DateTime? decree43Expiry;
  DateTime? whiteListExpiry;
  final WhiteListDynamicFieldsController whiteListController;

  SupplierFormControllers._({
    required this.nameCtrl,
    required this.selectedSupplierType,
    required this.selectedRegType,
    required this.expIdCtrl,
    required this.cargoxPlatformIdCtrl,
    required this.whtSubject,
    required this.countryCtrl,
    required this.countryCodeCtrl,
    required this.addressCtrl,
    required this.emailCtrl,
    required this.secondaryEmailCtrl,
    required this.phoneCtrl,
    required this.mobileCtrl,
    required this.faxCtrl,
    required this.websiteCtrl,
    required this.bankNameCtrl,
    required this.swiftCodeCtrl,
    required this.accountNumberCtrl,
    required this.ibanCtrl,
    required this.brandsCtrl,
    required this.notesCtrl,
    required this.hasIso,
    required this.registeredDecree43,
    required this.whiteListRegistered,
    required this.hasWipo,
    required this.wipoCtrl,
    required this.hasEuipo,
    required this.euipoCtrl,
    required this.hasGlobalBrand,
    required this.globalBrandCtrl,
    required this.hasIso9001,
    required this.iso9001Ctrl,
    this.nafezaTokenExpiry,
    this.wipoExpiry,
    this.euipoExpiry,
    this.globalBrandExpiry,
    this.iso9001Expiry,
    this.isoExpiry,
    this.decree43Expiry,
    this.whiteListExpiry,
    required this.whiteListController,
  });

  factory SupplierFormControllers.fromSupplier(SupplierModel? s) {
    return SupplierFormControllers._(
      nameCtrl: TextEditingController(text: s?.companyName ?? ''),
      selectedSupplierType: s?.supplierType ?? 'Manufacturer',
      selectedRegType: s?.registrationType ?? 'Factory Registration',
      expIdCtrl: TextEditingController(text: s?.foreignExporterId ?? ''),
      cargoxPlatformIdCtrl: TextEditingController(text: s?.cargoxPlatformId ?? ''),
      whtSubject: ValueNotifier(s?.whtSubject ?? false),
      countryCtrl: TextEditingController(text: s?.foreignExporterCountry ?? ''),
      countryCodeCtrl: TextEditingController(text: s?.foreignExporterCountryCode ?? ''),
      addressCtrl: TextEditingController(text: s?.address ?? ''),
      emailCtrl: TextEditingController(text: s?.email ?? ''),
      secondaryEmailCtrl: TextEditingController(text: s?.secondaryEmail ?? ''),
      phoneCtrl: TextEditingController(text: s?.phone ?? ''),
      mobileCtrl: TextEditingController(text: s?.mobile ?? ''),
      faxCtrl: TextEditingController(text: s?.fax ?? ''),
      websiteCtrl: TextEditingController(text: s?.website ?? ''),
      bankNameCtrl: TextEditingController(text: s?.bankName ?? ''),
      swiftCodeCtrl: TextEditingController(text: s?.swiftCode ?? ''),
      accountNumberCtrl: TextEditingController(text: s?.accountNumber ?? ''),
      ibanCtrl: TextEditingController(text: s?.iban ?? ''),
      brandsCtrl: TextEditingController(text: s?.brands ?? ''),
      notesCtrl: TextEditingController(text: s?.notes ?? ''),
      hasIso: (s?.hasIso ?? false) || s?.isoExpiry != null,
      registeredDecree43: (s?.registeredDecree43 ?? false) || s?.decree43Expiry != null,
      whiteListRegistered: (s?.whiteListRegistered ?? false) || s?.whiteListExpiry != null,
      hasWipo: (s?.hasWipo ?? false) || s?.wipoExpiry != null || (s?.wipoNumber?.isNotEmpty ?? false),
      wipoCtrl: TextEditingController(text: s?.wipoNumber ?? ''),
      hasEuipo: (s?.hasEuipo ?? false) || s?.euipoExpiry != null || (s?.euipoNumber?.isNotEmpty ?? false),
      euipoCtrl: TextEditingController(text: s?.euipoNumber ?? ''),
      hasGlobalBrand: (s?.hasGlobalBrand ?? false) || s?.globalBrandExpiry != null || (s?.globalBrandNumber?.isNotEmpty ?? false),
      globalBrandCtrl: TextEditingController(text: s?.globalBrandNumber ?? ''),
      hasIso9001: (s?.hasIso9001 ?? false) || s?.iso9001Expiry != null || (s?.iso9001Number?.isNotEmpty ?? false),
      iso9001Ctrl: TextEditingController(text: s?.iso9001Number ?? ''),
      nafezaTokenExpiry: s?.nafezaTokenExpiry,
      wipoExpiry: s?.wipoExpiry,
      euipoExpiry: s?.euipoExpiry,
      globalBrandExpiry: s?.globalBrandExpiry,
      iso9001Expiry: s?.iso9001Expiry,
      isoExpiry: s?.isoExpiry,
      decree43Expiry: s?.decree43Expiry,
      whiteListExpiry: s?.whiteListExpiry,
      whiteListController: WhiteListDynamicFieldsController(
        initialCenters: s?.whiteListDistributionCenters,
        initialIndustries: s?.whiteListRegisteredIndustries,
      ),
    );
  }

  void dispose() {
    nameCtrl.dispose();
    expIdCtrl.dispose();
    cargoxPlatformIdCtrl.dispose();
    whtSubject.dispose();
    countryCtrl.dispose();
    countryCodeCtrl.dispose();
    addressCtrl.dispose();
    emailCtrl.dispose();
    secondaryEmailCtrl.dispose();
    phoneCtrl.dispose();
    mobileCtrl.dispose();
    faxCtrl.dispose();
    websiteCtrl.dispose();
    bankNameCtrl.dispose();
    swiftCodeCtrl.dispose();
    accountNumberCtrl.dispose();
    ibanCtrl.dispose();
    brandsCtrl.dispose();
    notesCtrl.dispose();
    wipoCtrl.dispose();
    euipoCtrl.dispose();
    globalBrandCtrl.dispose();
    iso9001Ctrl.dispose();
    whiteListController.dispose();
  }

  Widget buildCopySuffix(BuildContext context, TextEditingController ctrl) {
    return ValueListenableBuilder<TextEditingValue>(
      valueListenable: ctrl,
      builder: (_, val, __) {
        if (val.text.trim().isEmpty) return const SizedBox.shrink();
        return IconButton(
          icon: const Icon(Icons.copy_rounded, size: 16, color: AppTheme.textSecondary),
          tooltip: context.l10n.suppliersCopyFieldTooltip,
          splashRadius: 16,
          onPressed: () => CopyHelper.copy(context, val.text),
        );
      },
    );
  }

  SupplierModel buildSupplierModel(SupplierModel? supplierToEdit) {
    return SupplierModel(
      supplierId: supplierToEdit?.supplierId,
      supplierCode: supplierToEdit?.supplierCode ?? '',
      companyName: nameCtrl.text.trim(),
      supplierType: selectedSupplierType,
      registrationType: selectedRegType,
      foreignExporterId: expIdCtrl.text.trim(),
      cargoxPlatformId: cargoxPlatformIdCtrl.text.trim().isEmpty ? null : cargoxPlatformIdCtrl.text.trim(),
      isForeign: isForeignDomicile(countryCtrl.text, countryCodeCtrl.text),
      whtSubject: !isForeignDomicile(countryCtrl.text, countryCodeCtrl.text) &&
          whtSubject.value,
      foreignExporterCountry: countryCtrl.text.trim(),
      foreignExporterCountryCode: countryCodeCtrl.text.trim(),
      address: addressCtrl.text.trim(),
      phone: phoneCtrl.text.trim().isEmpty ? null : phoneCtrl.text.trim(),
      mobile: mobileCtrl.text.trim().isEmpty ? null : mobileCtrl.text.trim(),
      fax: faxCtrl.text.trim().isEmpty ? null : faxCtrl.text.trim(),
      email: emailCtrl.text.trim().isEmpty ? null : emailCtrl.text.trim(),
      secondaryEmail: secondaryEmailCtrl.text.trim().isEmpty ? null : secondaryEmailCtrl.text.trim(),
      website: websiteCtrl.text.trim().isEmpty ? null : websiteCtrl.text.trim(),
      bankName: bankNameCtrl.text.trim().isEmpty ? null : bankNameCtrl.text.trim(),
      swiftCode: swiftCodeCtrl.text.trim().isEmpty ? null : swiftCodeCtrl.text.trim(),
      accountNumber: accountNumberCtrl.text.trim().isEmpty ? null : accountNumberCtrl.text.trim(),
      iban: ibanCtrl.text.trim().isEmpty ? null : ibanCtrl.text.trim(),
      hasIso: hasIso,
      registeredDecree43: registeredDecree43,
      whiteListRegistered: whiteListRegistered,
      hasWipo: hasWipo,
      wipoNumber: hasWipo && wipoCtrl.text.trim().isNotEmpty ? wipoCtrl.text.trim() : null,
      hasEuipo: hasEuipo,
      euipoNumber: hasEuipo && euipoCtrl.text.trim().isNotEmpty ? euipoCtrl.text.trim() : null,
      hasGlobalBrand: hasGlobalBrand,
      globalBrandNumber: hasGlobalBrand && globalBrandCtrl.text.trim().isNotEmpty ? globalBrandCtrl.text.trim() : null,
      hasIso9001: hasIso9001,
      iso9001Number: hasIso9001 && iso9001Ctrl.text.trim().isNotEmpty ? iso9001Ctrl.text.trim() : null,
      nafezaTokenExpiry: nafezaTokenExpiry,
      wipoExpiry: hasWipo ? wipoExpiry : null,
      euipoExpiry: hasEuipo ? euipoExpiry : null,
      globalBrandExpiry: hasGlobalBrand ? globalBrandExpiry : null,
      iso9001Expiry: hasIso9001 ? iso9001Expiry : null,
      isoExpiry: hasIso ? isoExpiry : null,
      decree43Expiry: registeredDecree43 ? decree43Expiry : null,
      whiteListExpiry: whiteListRegistered ? whiteListExpiry : null,
      whiteListDistributionCenters: whiteListController.buildDistributionCenters(whiteListRegistered),
      whiteListRegisteredIndustries: whiteListController.buildRegisteredIndustries(whiteListRegistered),
      brands: brandsCtrl.text.trim().isEmpty ? null : brandsCtrl.text.trim(),
      notes: notesCtrl.text.trim().isEmpty ? null : notesCtrl.text.trim(),
      isActive: supplierToEdit?.isActive ?? true,
    );
  }
}
