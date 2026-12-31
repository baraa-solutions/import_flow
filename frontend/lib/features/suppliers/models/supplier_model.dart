import '../../../core/utils/certificate_expiry.dart';
import '../../../../core/models/whitelist_models.dart';

class SupplierModel {
  final int? supplierId;
  final String supplierCode;
  final String companyName;
  final String supplierType;
  final String registrationType;
  final String foreignExporterId;
  final String? cargoxPlatformId;
  final String? taxId;
  final String currency;
  final String foreignExporterCountry;
  final String foreignExporterCountryCode;
  final String? city;
  final String? postalCode;
  final String address;
  final String? contactPerson;
  final String? phone;
  final String? mobile;
  final String? fax;
  final String? email;
  final String? secondaryEmail;
  final String? website;
  final String? bankName;
  final String? swiftCode;
  final String? accountNumber;
  final String? iban;
  final bool hasIso;
  final bool registeredDecree43;
  final bool whiteListRegistered;
  final String? brands;
  final String? paymentTerms;
  final double creditLimit;
  final double rating;
  final String? notes;
  final bool isForeign;
  final bool whtSubject;
  final bool isActive;
  final bool hasWipo;
  final String? wipoNumber;
  final bool hasEuipo;
  final String? euipoNumber;
  final bool hasGlobalBrand;
  final String? globalBrandNumber;
  final bool hasIso9001;
  final String? iso9001Number;
  final DateTime? nafezaTokenExpiry;
  final DateTime? wipoExpiry;
  final DateTime? euipoExpiry;
  final DateTime? globalBrandExpiry;
  final DateTime? iso9001Expiry;
  final DateTime? isoExpiry;
  final DateTime? decree43Expiry;
  final DateTime? whiteListExpiry;
  final List<WhiteListDistributionCenter> whiteListDistributionCenters;
  final List<WhiteListRegisteredIndustry> whiteListRegisteredIndustries;
  final int? nafezaTokenDaysToRenew;
  final int? wipoDaysToRenew;
  final int? euipoDaysToRenew;
  final int? globalBrandDaysToRenew;
  final int? iso9001DaysToRenew;
  final int? isoDaysToRenew;
  final int? decree43DaysToRenew;
  final int? whiteListDaysToRenew;

  int? get daysUntilIsoExpiry => isoDaysToRenew ?? isoExpiry?.difference(DateTime.now()).inDays;
  int? get daysUntilDecree43Expiry => decree43DaysToRenew ?? decree43Expiry?.difference(DateTime.now()).inDays;
  int? get daysUntilWhiteListExpiry => whiteListDaysToRenew ?? whiteListExpiry?.difference(DateTime.now()).inDays;
  int? get daysUntilNafezaTokenExpiry => nafezaTokenDaysToRenew ?? nafezaTokenExpiry?.difference(DateTime.now()).inDays;
  int? get daysUntilWipoExpiry => wipoDaysToRenew ?? wipoExpiry?.difference(DateTime.now()).inDays;
  int? get daysUntilEuipoExpiry => euipoDaysToRenew ?? euipoExpiry?.difference(DateTime.now()).inDays;
  int? get daysUntilGlobalBrandExpiry => globalBrandDaysToRenew ?? globalBrandExpiry?.difference(DateTime.now()).inDays;
  int? get daysUntilIso9001Expiry => iso9001DaysToRenew ?? iso9001Expiry?.difference(DateTime.now()).inDays;

  String get country => foreignExporterCountry;

  SupplierModel({
    this.supplierId,
    required this.supplierCode,
    required this.companyName,
    required this.supplierType,
    required this.registrationType,
    required this.foreignExporterId,
    this.cargoxPlatformId,
    this.taxId,
    this.currency = 'USD',
    required this.foreignExporterCountry,
    required this.foreignExporterCountryCode,
    this.city,
    this.postalCode,
    required this.address,
    this.contactPerson,
    this.phone,
    this.mobile,
    this.fax,
    this.email,
    this.secondaryEmail,
    this.website,
    this.bankName,
    this.swiftCode,
    this.accountNumber,
    this.iban,
    this.hasIso = false,
    this.registeredDecree43 = false,
    this.whiteListRegistered = false,
    this.brands,
    this.paymentTerms,
    this.creditLimit = 0.0,
    this.rating = 5.0,
    this.notes,
    this.isForeign = false,
    this.whtSubject = false,
    this.isActive = true,
    this.hasWipo = false,
    this.wipoNumber,
    this.hasEuipo = false,
    this.euipoNumber,
    this.hasGlobalBrand = false,
    this.globalBrandNumber,
    this.hasIso9001 = false,
    this.iso9001Number,
    this.nafezaTokenExpiry,
    this.wipoExpiry,
    this.euipoExpiry,
    this.globalBrandExpiry,
    this.iso9001Expiry,
    this.nafezaTokenDaysToRenew,
    this.wipoDaysToRenew,
    this.euipoDaysToRenew,
    this.globalBrandDaysToRenew,
    this.iso9001DaysToRenew,
    this.isoExpiry,
    this.decree43Expiry,
    this.whiteListExpiry,
    this.whiteListDistributionCenters = const [],
    this.whiteListRegisteredIndustries = const [],
    this.isoDaysToRenew,
    this.decree43DaysToRenew,
    this.whiteListDaysToRenew,
  });

  factory SupplierModel.fromJson(Map<String, dynamic> json) {
    bool parseBool(dynamic val, {bool defaultValue = false}) {
      if (val == null) return defaultValue;
      if (val is bool) return val;
      if (val is num) return val != 0;
      if (val is String) {
        final s = val.toLowerCase().trim();
        return s == 'true' || s == '1' || s == 'yes' || s == 't';
      }
      return defaultValue;
    }

    return SupplierModel(
      supplierId: json['supplier_id'],
      supplierCode: json['supplier_code']?.toString() ?? '',
      companyName: json['company_name']?.toString() ?? '',
      supplierType: json['supplier_type']?.toString() ?? 'Manufacturer',
      registrationType: json['registration_type']?.toString() ?? 'Factory Registration',
      foreignExporterId: json['foreign_exporter_id']?.toString() ?? '',
      cargoxPlatformId: json['cargox_platform_id']?.toString(),
      taxId: json['tax_id']?.toString(),
      currency: json['currency']?.toString() ?? 'USD',
      foreignExporterCountry: json['foreign_exporter_country']?.toString() ?? '',
      foreignExporterCountryCode: json['foreign_exporter_country_code']?.toString() ?? '',
      city: json['city']?.toString(),
      postalCode: json['postal_code']?.toString(),
      address: json['address']?.toString() ?? '',
      contactPerson: json['contact_person']?.toString(),
      phone: json['phone']?.toString(),
      mobile: json['mobile']?.toString(),
      fax: json['fax']?.toString(),
      email: json['email']?.toString(),
      secondaryEmail: json['secondary_email']?.toString(),
      website: json['website']?.toString(),
      bankName: json['bank_name']?.toString(),
      swiftCode: json['swift_code']?.toString(),
      accountNumber: json['account_number']?.toString(),
      iban: json['iban']?.toString(),
      hasIso: parseBool(json['has_iso']),
      registeredDecree43: parseBool(json['registered_decree_43']),
      whiteListRegistered: parseBool(json['white_list_registered']),
      brands: json['brands']?.toString(),
      paymentTerms: json['payment_terms']?.toString(),
      creditLimit: (json['credit_limit'] as num?)?.toDouble() ?? 0.0,
      rating: (json['rating'] as num?)?.toDouble() ?? 5.0,
      notes: json['notes']?.toString(),
      isForeign: parseBool(json['is_foreign'], defaultValue: false),
      whtSubject: !parseBool(json['is_foreign'], defaultValue: false) &&
          parseBool(json['wht_subject'], defaultValue: false),
      isActive: parseBool(json['is_active'], defaultValue: true),
      hasWipo: parseBool(json['has_wipo']),
      wipoNumber: json['wipo_number']?.toString(),
      hasEuipo: parseBool(json['has_euipo']),
      euipoNumber: json['euipo_number']?.toString(),
      hasGlobalBrand: parseBool(json['has_global_brand']),
      globalBrandNumber: json['global_brand_number']?.toString(),
      hasIso9001: parseBool(json['has_iso_9001']),
      iso9001Number: json['iso_9001_number']?.toString(),
      nafezaTokenExpiry: json['nafeza_token_expiry'] != null ? DateTime.tryParse(json['nafeza_token_expiry'].toString()) : null,
      wipoExpiry: json['wipo_expiry'] != null ? DateTime.tryParse(json['wipo_expiry'].toString()) : null,
      euipoExpiry: json['euipo_expiry'] != null ? DateTime.tryParse(json['euipo_expiry'].toString()) : null,
      globalBrandExpiry: json['global_brand_expiry'] != null ? DateTime.tryParse(json['global_brand_expiry'].toString()) : null,
      iso9001Expiry: json['iso_9001_expiry'] != null ? DateTime.tryParse(json['iso_9001_expiry'].toString()) : null,
      nafezaTokenDaysToRenew: json['nafeza_token_days_to_renew'] as int?,
      wipoDaysToRenew: json['wipo_days_to_renew'] as int?,
      euipoDaysToRenew: json['euipo_days_to_renew'] as int?,
      globalBrandDaysToRenew: json['global_brand_days_to_renew'] as int?,
      iso9001DaysToRenew: json['iso_9001_days_to_renew'] as int?,
      isoExpiry: json['iso_expiry'] != null ? DateTime.tryParse(json['iso_expiry'].toString()) : null,
      decree43Expiry: json['decree_43_expiry'] != null ? DateTime.tryParse(json['decree_43_expiry'].toString()) : null,
      whiteListExpiry: json['white_list_expiry'] != null ? DateTime.tryParse(json['white_list_expiry'].toString()) : null,
      whiteListDistributionCenters: WhiteListDistributionCenter.parseList(json['white_list_distribution_centers']),
      whiteListRegisteredIndustries: WhiteListRegisteredIndustry.parseList(json['white_list_registered_industries']),
      isoDaysToRenew: json['iso_days_to_renew'] as int?,
      decree43DaysToRenew: json['decree_43_days_to_renew'] as int?,
      whiteListDaysToRenew: json['white_list_days_to_renew'] as int?,
    );
  }

  Map<String, dynamic> toJson() {
    return {
      if (supplierId != null) 'supplier_id': supplierId,
      'supplier_code': supplierCode,
      'company_name': companyName,
      'supplier_type': supplierType,
      'registration_type': registrationType,
      'foreign_exporter_id': foreignExporterId,
      if (cargoxPlatformId != null) 'cargox_platform_id': cargoxPlatformId,
      if (taxId != null) 'tax_id': taxId,
      'currency': currency,
      'foreign_exporter_country': foreignExporterCountry,
      'foreign_exporter_country_code': foreignExporterCountryCode,
      if (city != null) 'city': city,
      if (postalCode != null) 'postal_code': postalCode,
      'address': address,
      if (contactPerson != null) 'contact_person': contactPerson,
      'phone': phone,
      'mobile': mobile,
      'fax': fax,
      'email': email,
      'secondary_email': secondaryEmail,
      'website': website,
      'bank_name': bankName,
      'swift_code': swiftCode,
      'account_number': accountNumber,
      'iban': iban,
      'has_iso': hasIso,
      'registered_decree_43': registeredDecree43,
      'white_list_registered': whiteListRegistered,
      'brands': brands,
      if (paymentTerms != null) 'payment_terms': paymentTerms,
      'rating': rating,
      'notes': notes,
      'wht_subject': !isForeign && whtSubject,
      'is_active': isActive,
      'has_wipo': hasWipo,
      'wipo_number': wipoNumber,
      'has_euipo': hasEuipo,
      'euipo_number': euipoNumber,
      'has_global_brand': hasGlobalBrand,
      'global_brand_number': globalBrandNumber,
      'has_iso_9001': hasIso9001,
      'iso_9001_number': iso9001Number,
      'nafeza_token_expiry': nafezaTokenExpiry?.toIso8601String().split('T')[0],
      'wipo_expiry': wipoExpiry?.toIso8601String().split('T')[0],
      'euipo_expiry': euipoExpiry?.toIso8601String().split('T')[0],
      'global_brand_expiry': globalBrandExpiry?.toIso8601String().split('T')[0],
      'iso_9001_expiry': iso9001Expiry?.toIso8601String().split('T')[0],
      'iso_expiry': isoExpiry?.toIso8601String().split('T')[0],
      'decree_43_expiry': decree43Expiry?.toIso8601String().split('T')[0],
      'white_list_expiry': whiteListExpiry?.toIso8601String().split('T')[0],
      'white_list_distribution_centers': whiteListRegistered
          ? whiteListDistributionCenters.map((c) => c.toJson()).toList()
          : null,
      'white_list_registered_industries': whiteListRegistered
          ? whiteListRegisteredIndustries.map((i) => i.toJson()).toList()
          : null,
    };
  }
  DateTime? get soonestCertificateExpiry => CertificateExpiry.soonest([
        if (hasWipo) wipoExpiry,
        if (hasEuipo) euipoExpiry,
        if (hasGlobalBrand) globalBrandExpiry,
        if (hasIso9001) iso9001Expiry,
      ]);
}
