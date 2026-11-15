class ImportCompanyModel {
  final int? companyId;
  final String importerName;
  final String address;
  final String country;
  final String importerId;
  final DateTime importerIdExpiry;
  final String vatId;
  final DateTime vatIdExpiry;
  final String registrationNumber;
  final DateTime registrationExpiry;
  final String? phone;
  final String? mobile;
  final String? fax;
  final String? email;
  final String? secondaryEmail;
  final String? website;
  final String? nafezaToken;
  final bool hasNafezaToken;
  final String? maskedNafezaToken;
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
  final bool hasIso;
  final DateTime? isoExpiry;
  final bool registeredDecree43;
  final DateTime? decree43Expiry;
  final bool whiteListRegistered;
  final DateTime? whiteListExpiry;
  final int? nafezaTokenDaysToRenew;
  final int? wipoDaysToRenew;
  final int? euipoDaysToRenew;
  final int? globalBrandDaysToRenew;
  final int? iso9001DaysToRenew;
  final int? isoDaysToRenew;
  final int? decree43DaysToRenew;
  final int? whiteListDaysToRenew;
  final bool isActive;
  final String? notes;

  int get daysUntilImporterIdExpiry => importerIdExpiry.difference(DateTime.now()).inDays;
  int get daysUntilVatExpiry => vatIdExpiry.difference(DateTime.now()).inDays;
  int get daysUntilRegExpiry => registrationExpiry.difference(DateTime.now()).inDays;

  int? get daysUntilNafezaTokenExpiry => nafezaTokenDaysToRenew ?? nafezaTokenExpiry?.difference(DateTime.now()).inDays;
  int? get daysUntilWipoExpiry => wipoDaysToRenew ?? wipoExpiry?.difference(DateTime.now()).inDays;
  int? get daysUntilEuipoExpiry => euipoDaysToRenew ?? euipoExpiry?.difference(DateTime.now()).inDays;
  int? get daysUntilGlobalBrandExpiry => globalBrandDaysToRenew ?? globalBrandExpiry?.difference(DateTime.now()).inDays;
  int? get daysUntilIso9001Expiry => iso9001DaysToRenew ?? iso9001Expiry?.difference(DateTime.now()).inDays;
  int? get daysUntilIsoExpiry => isoDaysToRenew ?? isoExpiry?.difference(DateTime.now()).inDays;
  int? get daysUntilDecree43Expiry => decree43DaysToRenew ?? decree43Expiry?.difference(DateTime.now()).inDays;
  int? get daysUntilWhiteListExpiry => whiteListDaysToRenew ?? whiteListExpiry?.difference(DateTime.now()).inDays;

  String? get primaryEmail => email;
  String? get mobileNumber => mobile;
  String? get faxNumber => fax;

  ImportCompanyModel({
    this.companyId,
    required this.importerName,
    required this.address,
    required this.country,
    required this.importerId,
    required this.importerIdExpiry,
    required this.vatId,
    required this.vatIdExpiry,
    required this.registrationNumber,
    required this.registrationExpiry,
    this.phone,
    String? mobile,
    String? mobileNumber,
    String? fax,
    String? faxNumber,
    String? email,
    String? primaryEmail,
    this.secondaryEmail,
    this.website,
    this.nafezaToken,
    this.hasNafezaToken = false,
    this.maskedNafezaToken,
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
    this.hasIso = false,
    this.isoExpiry,
    this.registeredDecree43 = false,
    this.decree43Expiry,
    this.whiteListRegistered = false,
    this.whiteListExpiry,
    this.isoDaysToRenew,
    this.decree43DaysToRenew,
    this.whiteListDaysToRenew,
    this.isActive = true,
    this.notes,
  }) : mobile = mobile ?? mobileNumber,
       fax = fax ?? faxNumber,
       email = email ?? primaryEmail;

  factory ImportCompanyModel.fromJson(Map<String, dynamic> json) {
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

    final maskedToken = json['masked_nafeza_token']?.toString();
    final hasToken = parseBool(json['has_nafeza_token']) || (maskedToken != null && maskedToken.isNotEmpty);

    return ImportCompanyModel(
      companyId: json['company_id'] as int?,
      importerName: json['importer_name']?.toString() ?? '',
      address: json['address']?.toString() ?? '',
      country: json['country']?.toString() ?? '',
      importerId: json['importer_id']?.toString() ?? '',
      importerIdExpiry: json['importer_id_expiry'] != null
          ? DateTime.tryParse(json['importer_id_expiry'].toString()) ?? DateTime.now()
          : DateTime.now(),
      vatId: json['vat_id']?.toString() ?? '',
      vatIdExpiry: json['vat_id_expiry'] != null
          ? DateTime.tryParse(json['vat_id_expiry'].toString()) ?? DateTime.now()
          : DateTime.now(),
      registrationNumber: json['registration_number']?.toString() ?? '',
      registrationExpiry: json['registration_expiry'] != null
          ? DateTime.tryParse(json['registration_expiry'].toString()) ?? DateTime.now()
          : DateTime.now(),
      phone: json['phone']?.toString(),
      mobile: json['mobile']?.toString(),
      fax: json['fax']?.toString(),
      email: json['email']?.toString(),
      secondaryEmail: json['secondary_email']?.toString(),
      website: json['website']?.toString(),
      hasNafezaToken: hasToken,
      maskedNafezaToken: maskedToken,
      nafezaToken: maskedToken ?? json['nafeza_token']?.toString(),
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
      hasIso: parseBool(json['has_iso']),
      isoExpiry: json['iso_expiry'] != null ? DateTime.tryParse(json['iso_expiry'].toString()) : null,
      registeredDecree43: parseBool(json['registered_decree_43']),
      decree43Expiry: json['decree_43_expiry'] != null ? DateTime.tryParse(json['decree_43_expiry'].toString()) : null,
      whiteListRegistered: parseBool(json['white_list_registered']),
      whiteListExpiry: json['white_list_expiry'] != null ? DateTime.tryParse(json['white_list_expiry'].toString()) : null,
      isoDaysToRenew: json['iso_days_to_renew'] as int?,
      decree43DaysToRenew: json['decree_43_days_to_renew'] as int?,
      whiteListDaysToRenew: json['white_list_days_to_renew'] as int?,
      isActive: parseBool(json['is_active'], defaultValue: true),
      notes: json['notes']?.toString(),
    );
  }

  Map<String, dynamic> toJson() {
    return {
      if (companyId != null) 'company_id': companyId,
      'importer_name': importerName,
      'address': address,
      'country': country,
      'importer_id': importerId,
      'importer_id_expiry': importerIdExpiry.toIso8601String().split('T')[0],
      'vat_id': vatId,
      'vat_id_expiry': vatIdExpiry.toIso8601String().split('T')[0],
      'registration_number': registrationNumber,
      'registration_expiry': registrationExpiry.toIso8601String().split('T')[0],
      'phone': phone,
      'mobile': mobile,
      'fax': fax,
      'email': email,
      'secondary_email': secondaryEmail,
      'website': website,
      if (nafezaToken != null && nafezaToken!.trim().isNotEmpty && !nafezaToken!.trim().startsWith('****'))
        'nafeza_token': nafezaToken!.trim(),
      'has_wipo': hasWipo,
      'wipo_number': wipoNumber,
      'has_euipo': hasEuipo,
      'euipo_number': euipoNumber,
      'has_global_brand': hasGlobalBrand,
      'global_brand_number': globalBrandNumber,
      'has_iso_9001': hasIso9001,
      'iso_9001_number': iso9001Number,
      if (nafezaTokenExpiry != null) 'nafeza_token_expiry': nafezaTokenExpiry!.toIso8601String().split('T')[0],
      if (wipoExpiry != null) 'wipo_expiry': wipoExpiry!.toIso8601String().split('T')[0],
      if (euipoExpiry != null) 'euipo_expiry': euipoExpiry!.toIso8601String().split('T')[0],
      if (globalBrandExpiry != null) 'global_brand_expiry': globalBrandExpiry!.toIso8601String().split('T')[0],
      if (iso9001Expiry != null) 'iso_9001_expiry': iso9001Expiry!.toIso8601String().split('T')[0],
      'has_iso': hasIso,
      if (isoExpiry != null) 'iso_expiry': isoExpiry!.toIso8601String().split('T')[0],
      'registered_decree_43': registeredDecree43,
      if (decree43Expiry != null) 'decree_43_expiry': decree43Expiry!.toIso8601String().split('T')[0],
      'white_list_registered': whiteListRegistered,
      if (whiteListExpiry != null) 'white_list_expiry': whiteListExpiry!.toIso8601String().split('T')[0],
      'is_active': isActive,
      'notes': notes,
    };
  }
}
