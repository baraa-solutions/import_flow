import '../../../core/utils/certificate_expiry.dart';
import '../../../../core/models/whitelist_models.dart';

String? _fmt(DateTime? dt) => dt?.toIso8601String().split('T')[0];

class GoeicTrackerStepModel {
  final int stepNumber;
  final String titleAr, titleEn, status;
  final DateTime? completedAt;
  final String? employeeName, notes, documentName, documentPath;

  const GoeicTrackerStepModel({
    required this.stepNumber,
    required this.titleAr,
    required this.titleEn,
    this.status = 'PENDING',
    this.completedAt,
    this.employeeName,
    this.notes,
    this.documentName,
    this.documentPath,
  });

  bool get isCompleted => status == 'COMPLETED';
  bool get isInProgress => status == 'IN_PROGRESS';
  bool get isPending => status == 'PENDING';

  factory GoeicTrackerStepModel.fromJson(Map<String, dynamic> json) => GoeicTrackerStepModel(
    stepNumber: json['step_number'] as int? ?? 1,
    titleAr: json['title_ar']?.toString() ?? '',
    titleEn: json['title_en']?.toString() ?? '',
    status: json['status']?.toString().toUpperCase() ?? 'PENDING',
    completedAt: json['completed_at'] != null ? DateTime.tryParse(json['completed_at'].toString()) : null,
    employeeName: json['employee_name']?.toString(),
    notes: json['notes']?.toString(),
    documentName: json['document_name']?.toString(),
    documentPath: json['document_path']?.toString(),
  );

  Map<String, dynamic> toJson() => {
    'step_number': stepNumber, 'title_ar': titleAr, 'title_en': titleEn, 'status': status,
    if (completedAt != null) 'completed_at': _fmt(completedAt),
    if (employeeName != null) 'employee_name': employeeName,
    if (notes != null) 'notes': notes,
    if (documentName != null) 'document_name': documentName,
    if (documentPath != null) 'document_path': documentPath,
  };
}

class CompanyCertificationsModel {
  final bool hasIso, hasWipo, hasEuipo, hasGlobalBrand, registeredDecree43, whiteListRegistered;
  final String? isoNumber, isoStandard, wipoNumber, euipoNumber, globalBrandNumber, decree43Number, whiteListNumber;
  final DateTime? isoExpiry, wipoExpiry, euipoExpiry, globalBrandExpiry, decree43Expiry, whiteListExpiry;
  final int? isoDaysToRenew, wipoDaysToRenew, euipoDaysToRenew, globalBrandDaysToRenew, decree43DaysToRenew, whiteListDaysToRenew;
  final String decree43Status, whiteListStatus;
  final List<GoeicTrackerStepModel> decree43Steps, whiteListSteps;
  final List<WhiteListDistributionCenter> whiteListDistributionCenters;
  final List<WhiteListRegisteredIndustry> whiteListRegisteredIndustries;

  const CompanyCertificationsModel({
    this.hasIso = false, this.isoNumber, this.isoExpiry, this.isoDaysToRenew, this.isoStandard,
    this.hasWipo = false, this.wipoNumber, this.wipoExpiry, this.wipoDaysToRenew,
    this.hasEuipo = false, this.euipoNumber, this.euipoExpiry, this.euipoDaysToRenew,
    this.hasGlobalBrand = false, this.globalBrandNumber, this.globalBrandExpiry, this.globalBrandDaysToRenew,
    this.registeredDecree43 = false, this.decree43Number, this.decree43Expiry, this.decree43DaysToRenew, this.decree43Status = 'NOT_REQUIRED',
    this.whiteListRegistered = false, this.whiteListNumber, this.whiteListExpiry, this.whiteListDaysToRenew, this.whiteListStatus = 'NOT_REQUIRED',
    this.decree43Steps = const [], this.whiteListSteps = const [],
    this.whiteListDistributionCenters = const [],
    this.whiteListRegisteredIndustries = const [],
  });

  int? get daysUntilIsoExpiry => isoDaysToRenew ?? isoExpiry?.difference(DateTime.now()).inDays;
  int? get daysUntilWipoExpiry => wipoDaysToRenew ?? wipoExpiry?.difference(DateTime.now()).inDays;
  int? get daysUntilEuipoExpiry => euipoDaysToRenew ?? euipoExpiry?.difference(DateTime.now()).inDays;
  int? get daysUntilGlobalBrandExpiry => globalBrandDaysToRenew ?? globalBrandExpiry?.difference(DateTime.now()).inDays;
  int? get daysUntilDecree43Expiry => decree43DaysToRenew ?? decree43Expiry?.difference(DateTime.now()).inDays;
  int? get daysUntilWhiteListExpiry => whiteListDaysToRenew ?? whiteListExpiry?.difference(DateTime.now()).inDays;

  DateTime? get effectiveDecree43Expiry {
    if (!registeredDecree43 && decree43Status != 'IN_PROGRESS') return null;
    final candidates = [decree43Expiry, isoExpiry, wipoExpiry, euipoExpiry].whereType<DateTime>().toList();
    if (candidates.isEmpty) return null;
    candidates.sort();
    return candidates.first;
  }

  String get effectiveDecree43ControllingCertificate {
    final effective = effectiveDecree43Expiry;
    if (effective == null) return 'غير محدد';
    if (effective == isoExpiry) return 'شهادة الجودة (ISO 9001)';
    if (effective == wipoExpiry) return 'العلامة التجارية (WIPO)';
    if (effective == euipoExpiry) return 'العلامة التجارية (EUIPO)';
    if (effective == decree43Expiry) return 'قرار القيد الوزاري (القرار 43)';
    return 'القرار الوزاري 43';
  }

  int? get effectiveDecree43DaysRemaining => effectiveDecree43Expiry?.difference(DateTime.now()).inDays;

  factory CompanyCertificationsModel.fromJson(Map<String, dynamic> json) {
    bool parseBool(dynamic val) {
      if (val == null) return false;
      if (val is bool) return val;
      if (val is num) return val != 0;
      final s = val.toString().toLowerCase().trim();
      return s == 'true' || s == '1' || s == 'yes' || s == 't';
    }

    final isoActive = parseBool(json['has_iso']) || parseBool(json['has_iso_9001']);
    final dec43Reg = parseBool(json['registered_decree_43']);
    final wlReg = parseBool(json['white_list_registered']);
    List<GoeicTrackerStepModel> parseSteps(dynamic raw) => (raw is List)
        ? raw.whereType<Map<String, dynamic>>().map(GoeicTrackerStepModel.fromJson).toList() : const [];

    return CompanyCertificationsModel(
      hasIso: isoActive,
      isoNumber: json['iso_number']?.toString() ?? json['iso_9001_number']?.toString(),
      isoExpiry: json['iso_expiry'] != null ? DateTime.tryParse(json['iso_expiry'].toString())
          : (json['iso_9001_expiry'] != null ? DateTime.tryParse(json['iso_9001_expiry'].toString()) : null),
      isoDaysToRenew: (json['iso_days_to_renew'] ?? json['iso_9001_days_to_renew']) as int?,
      isoStandard: json['iso_standard']?.toString() ?? 'ISO 9001:2015',
      hasWipo: parseBool(json['has_wipo']), wipoNumber: json['wipo_number']?.toString(),
      wipoExpiry: json['wipo_expiry'] != null ? DateTime.tryParse(json['wipo_expiry'].toString()) : null,
      wipoDaysToRenew: json['wipo_days_to_renew'] as int?,
      hasEuipo: parseBool(json['has_euipo']), euipoNumber: json['euipo_number']?.toString(),
      euipoExpiry: json['euipo_expiry'] != null ? DateTime.tryParse(json['euipo_expiry'].toString()) : null,
      euipoDaysToRenew: json['euipo_days_to_renew'] as int?,
      hasGlobalBrand: parseBool(json['has_global_brand']), globalBrandNumber: json['global_brand_number']?.toString(),
      globalBrandExpiry: json['global_brand_expiry'] != null ? DateTime.tryParse(json['global_brand_expiry'].toString()) : null,
      globalBrandDaysToRenew: json['global_brand_days_to_renew'] as int?,
      registeredDecree43: dec43Reg, decree43Number: json['decree_43_number']?.toString(),
      decree43Expiry: json['decree_43_expiry'] != null ? DateTime.tryParse(json['decree_43_expiry'].toString()) : null,
      decree43DaysToRenew: json['decree_43_days_to_renew'] as int?,
      decree43Status: json['decree_43_status']?.toString().toUpperCase() ?? (dec43Reg ? 'VALID' : 'NOT_REQUIRED'),
      whiteListRegistered: wlReg, whiteListNumber: json['white_list_number']?.toString(),
      whiteListExpiry: json['white_list_expiry'] != null ? DateTime.tryParse(json['white_list_expiry'].toString()) : null,
      whiteListDaysToRenew: json['white_list_days_to_renew'] as int?,
      whiteListStatus: json['white_list_status']?.toString().toUpperCase() ?? (wlReg ? 'VALID' : 'NOT_REQUIRED'),
      decree43Steps: parseSteps(json['decree_43_steps']),
      whiteListSteps: parseSteps(json['white_list_steps']),
      whiteListDistributionCenters: WhiteListDistributionCenter.parseList(json['white_list_distribution_centers']),
      whiteListRegisteredIndustries: WhiteListRegisteredIndustry.parseList(json['white_list_registered_industries']),
    );
  }

  Map<String, dynamic> toJson() => {
    'has_iso': hasIso, if (isoNumber != null) 'iso_number': isoNumber,
    'iso_expiry': _fmt(isoExpiry),
    if (isoDaysToRenew != null) 'iso_days_to_renew': isoDaysToRenew,
    if (isoStandard != null) 'iso_standard': isoStandard,
    'has_wipo': hasWipo, if (wipoNumber != null) 'wipo_number': wipoNumber,
    'wipo_expiry': _fmt(wipoExpiry),
    if (wipoDaysToRenew != null) 'wipo_days_to_renew': wipoDaysToRenew,
    'has_euipo': hasEuipo, if (euipoNumber != null) 'euipo_number': euipoNumber,
    'euipo_expiry': _fmt(euipoExpiry),
    if (euipoDaysToRenew != null) 'euipo_days_to_renew': euipoDaysToRenew,
    'has_global_brand': hasGlobalBrand, if (globalBrandNumber != null) 'global_brand_number': globalBrandNumber,
    'global_brand_expiry': _fmt(globalBrandExpiry),
    if (globalBrandDaysToRenew != null) 'global_brand_days_to_renew': globalBrandDaysToRenew,
    'registered_decree_43': registeredDecree43, if (decree43Number != null) 'decree_43_number': decree43Number,
    'decree_43_expiry': _fmt(decree43Expiry),
    if (decree43DaysToRenew != null) 'decree_43_days_to_renew': decree43DaysToRenew,
    'decree_43_status': decree43Status,
    'white_list_registered': whiteListRegistered, if (whiteListNumber != null) 'white_list_number': whiteListNumber,
    'white_list_expiry': _fmt(whiteListExpiry),
    if (whiteListDaysToRenew != null) 'white_list_days_to_renew': whiteListDaysToRenew,
    'white_list_status': whiteListStatus,
    if (decree43Steps.isNotEmpty) 'decree_43_steps': decree43Steps.map((s) => s.toJson()).toList(),
    if (whiteListSteps.isNotEmpty) 'white_list_steps': whiteListSteps.map((s) => s.toJson()).toList(),
    'white_list_distribution_centers': whiteListRegistered
        ? whiteListDistributionCenters.map((c) => c.toJson()).toList()
        : null,
    'white_list_registered_industries': whiteListRegistered
        ? whiteListRegisteredIndustries.map((i) => i.toJson()).toList()
        : null,
  };

  Map<String, dynamic> toLegacyJson() => {
    'has_iso': hasIso, 'has_iso_9001': hasIso, 'iso_9001_number': isoNumber,
    'iso_expiry': _fmt(isoExpiry),
    'iso_9001_expiry': _fmt(isoExpiry),
    'has_wipo': hasWipo, 'wipo_number': wipoNumber,
    'wipo_expiry': _fmt(wipoExpiry),
    'has_euipo': hasEuipo, 'euipo_number': euipoNumber,
    'euipo_expiry': _fmt(euipoExpiry),
    'has_global_brand': hasGlobalBrand, 'global_brand_number': globalBrandNumber,
    'global_brand_expiry': _fmt(globalBrandExpiry),
    'registered_decree_43': registeredDecree43,
    'decree_43_expiry': _fmt(decree43Expiry),
    'white_list_registered': whiteListRegistered,
    'white_list_expiry': _fmt(whiteListExpiry),
    'white_list_distribution_centers': whiteListRegistered
        ? whiteListDistributionCenters.map((c) => c.toJson()).toList()
        : null,
    'white_list_registered_industries': whiteListRegistered
        ? whiteListRegisteredIndustries.map((i) => i.toJson()).toList()
        : null,
  };
}

class ImportCompanyModel {
  final int? companyId;
  final String importerName, address, country, entityType;
  final String? foreignExporterRegistrationType, importerId, vatId, registrationNumber;
  final DateTime? importerIdExpiry, vatIdExpiry, registrationExpiry;
  final String? phone, mobile, fax, email, secondaryEmail, website, nafezaToken, maskedNafezaToken, notes;
  final bool hasNafezaToken, isActive;
  final DateTime? nafezaTokenExpiry;
  final int? nafezaTokenDaysToRenew;
  final CompanyCertificationsModel certifications;

  bool get isLocalImporter => entityType == 'LOCAL_IMPORTER';
  bool get isForeignExporter => entityType == 'FOREIGN_EXPORTER';

  int get daysUntilImporterIdExpiry => importerIdExpiry != null ? importerIdExpiry!.difference(DateTime.now()).inDays : 0;
  int get daysUntilVatExpiry => vatIdExpiry != null ? vatIdExpiry!.difference(DateTime.now()).inDays : 0;
  int get daysUntilRegExpiry => registrationExpiry != null ? registrationExpiry!.difference(DateTime.now()).inDays : 0;

  int? get daysUntilNafezaTokenExpiry => nafezaTokenDaysToRenew ?? nafezaTokenExpiry?.difference(DateTime.now()).inDays;
  int? get daysUntilWipoExpiry => certifications.daysUntilWipoExpiry;
  int? get daysUntilEuipoExpiry => certifications.daysUntilEuipoExpiry;
  int? get daysUntilGlobalBrandExpiry => certifications.daysUntilGlobalBrandExpiry;
  int? get daysUntilIso9001Expiry => certifications.daysUntilIsoExpiry;
  int? get daysUntilIsoExpiry => certifications.daysUntilIsoExpiry;
  int? get daysUntilDecree43Expiry => certifications.daysUntilDecree43Expiry;
  int? get daysUntilWhiteListExpiry => certifications.daysUntilWhiteListExpiry;

  bool get hasWipo => certifications.hasWipo;
  String? get wipoNumber => certifications.wipoNumber;
  DateTime? get wipoExpiry => certifications.wipoExpiry;
  int? get wipoDaysToRenew => certifications.wipoDaysToRenew;

  bool get hasEuipo => certifications.hasEuipo;
  String? get euipoNumber => certifications.euipoNumber;
  DateTime? get euipoExpiry => certifications.euipoExpiry;
  int? get euipoDaysToRenew => certifications.euipoDaysToRenew;

  bool get hasGlobalBrand => certifications.hasGlobalBrand;
  String? get globalBrandNumber => certifications.globalBrandNumber;
  DateTime? get globalBrandExpiry => certifications.globalBrandExpiry;
  int? get globalBrandDaysToRenew => certifications.globalBrandDaysToRenew;

  bool get hasIso9001 => certifications.hasIso;
  String? get iso9001Number => certifications.isoNumber;
  DateTime? get iso9001Expiry => certifications.isoExpiry;
  int? get iso9001DaysToRenew => certifications.isoDaysToRenew;

  bool get hasIso => certifications.hasIso;
  DateTime? get isoExpiry => certifications.isoExpiry;
  int? get isoDaysToRenew => certifications.isoDaysToRenew;

  bool get registeredDecree43 => certifications.registeredDecree43;
  String? get decree43Number => certifications.decree43Number;
  DateTime? get decree43Expiry => certifications.decree43Expiry;
  int? get decree43DaysToRenew => certifications.decree43DaysToRenew;
  String get decree43Status => certifications.decree43Status;

  bool get whiteListRegistered => certifications.whiteListRegistered;
  String? get whiteListNumber => certifications.whiteListNumber;
  DateTime? get whiteListExpiry => certifications.whiteListExpiry;
  int? get whiteListDaysToRenew => certifications.whiteListDaysToRenew;
  String get whiteListStatus => certifications.whiteListStatus;
  List<WhiteListDistributionCenter> get whiteListDistributionCenters => certifications.whiteListDistributionCenters;
  List<WhiteListRegisteredIndustry> get whiteListRegisteredIndustries => certifications.whiteListRegisteredIndustries;

  DateTime? get effectiveDecree43Expiry => certifications.effectiveDecree43Expiry;
  String get effectiveDecree43ControllingCertificate => certifications.effectiveDecree43ControllingCertificate;
  int? get effectiveDecree43DaysRemaining => certifications.effectiveDecree43DaysRemaining;

  String? get primaryEmail => email;
  String? get mobileNumber => mobile;
  String? get faxNumber => fax;

  ImportCompanyModel({
    this.companyId,
    required this.importerName,
    required this.address,
    required this.country,
    this.entityType = 'LOCAL_IMPORTER',
    this.foreignExporterRegistrationType,
    this.importerId,
    this.importerIdExpiry,
    this.vatId,
    this.vatIdExpiry,
    this.registrationNumber,
    this.registrationExpiry,
    this.phone,
    String? mobile, String? mobileNumber,
    String? fax, String? faxNumber,
    String? email, String? primaryEmail,
    this.secondaryEmail,
    this.website,
    this.nafezaToken,
    this.hasNafezaToken = false,
    this.maskedNafezaToken,
    this.nafezaTokenExpiry,
    this.nafezaTokenDaysToRenew,
    CompanyCertificationsModel? certifications,
    bool hasWipo = false, String? wipoNumber, DateTime? wipoExpiry, int? wipoDaysToRenew,
    bool hasEuipo = false, String? euipoNumber, DateTime? euipoExpiry, int? euipoDaysToRenew,
    bool hasGlobalBrand = false, String? globalBrandNumber, DateTime? globalBrandExpiry, int? globalBrandDaysToRenew,
    bool hasIso9001 = false, String? iso9001Number, DateTime? iso9001Expiry, int? iso9001DaysToRenew,
    bool hasIso = false, DateTime? isoExpiry, int? isoDaysToRenew,
    bool registeredDecree43 = false, String? decree43Number, DateTime? decree43Expiry, int? decree43DaysToRenew, String decree43Status = 'NOT_REQUIRED',
    bool whiteListRegistered = false, String? whiteListNumber, DateTime? whiteListExpiry, int? whiteListDaysToRenew, String whiteListStatus = 'NOT_REQUIRED',
    List<WhiteListDistributionCenter> whiteListDistributionCenters = const [],
    List<WhiteListRegisteredIndustry> whiteListRegisteredIndustries = const [],
    this.isActive = true,
    this.notes,
  }) : mobile = mobile ?? mobileNumber,
       fax = fax ?? faxNumber,
       email = email ?? primaryEmail,
       certifications = certifications ?? CompanyCertificationsModel(
         hasIso: hasIso || hasIso9001, isoNumber: iso9001Number, isoExpiry: isoExpiry ?? iso9001Expiry, isoDaysToRenew: isoDaysToRenew ?? iso9001DaysToRenew,
         hasWipo: hasWipo, wipoNumber: wipoNumber, wipoExpiry: wipoExpiry, wipoDaysToRenew: wipoDaysToRenew,
         hasEuipo: hasEuipo, euipoNumber: euipoNumber, euipoExpiry: euipoExpiry, euipoDaysToRenew: euipoDaysToRenew,
         hasGlobalBrand: hasGlobalBrand, globalBrandNumber: globalBrandNumber, globalBrandExpiry: globalBrandExpiry, globalBrandDaysToRenew: globalBrandDaysToRenew,
         registeredDecree43: registeredDecree43, decree43Number: decree43Number, decree43Expiry: decree43Expiry, decree43DaysToRenew: decree43DaysToRenew, decree43Status: decree43Status,
         whiteListRegistered: whiteListRegistered, whiteListNumber: whiteListNumber, whiteListExpiry: whiteListExpiry, whiteListDaysToRenew: whiteListDaysToRenew, whiteListStatus: whiteListStatus,
         whiteListDistributionCenters: whiteListDistributionCenters,
         whiteListRegisteredIndustries: whiteListRegisteredIndustries,
       );

  factory ImportCompanyModel.fromJson(Map<String, dynamic> json) {
    bool parseBool(dynamic val) {
      if (val == null) return false;
      if (val is bool) return val;
      if (val is num) return val != 0;
      final s = val.toString().toLowerCase().trim();
      return s == 'true' || s == '1' || s == 'yes' || s == 't';
    }

    final maskedToken = json['masked_nafeza_token']?.toString();
    final hasToken = parseBool(json['has_nafeza_token']) || (maskedToken != null && maskedToken.isNotEmpty);
    final certsJson = json['certifications'] is Map<String, dynamic>
        ? json['certifications'] as Map<String, dynamic> : json;

    return ImportCompanyModel(
      companyId: json['company_id'] as int?,
      importerName: json['importer_name']?.toString() ?? '',
      address: json['address']?.toString() ?? '',
      country: json['country']?.toString() ?? '',
      entityType: json['entity_type']?.toString().toUpperCase() == 'FOREIGN_EXPORTER' ? 'FOREIGN_EXPORTER' : 'LOCAL_IMPORTER',
      foreignExporterRegistrationType: json['foreign_exporter_registration_type']?.toString(),
      importerId: json['importer_id']?.toString(),
      importerIdExpiry: json['importer_id_expiry'] != null ? DateTime.tryParse(json['importer_id_expiry'].toString()) : null,
      vatId: json['vat_id']?.toString(),
      vatIdExpiry: json['vat_id_expiry'] != null ? DateTime.tryParse(json['vat_id_expiry'].toString()) : null,
      registrationNumber: json['registration_number']?.toString(),
      registrationExpiry: json['registration_expiry'] != null ? DateTime.tryParse(json['registration_expiry'].toString()) : null,
      phone: json['phone']?.toString(), mobile: json['mobile']?.toString(), fax: json['fax']?.toString(),
      email: json['email']?.toString(), secondaryEmail: json['secondary_email']?.toString(), website: json['website']?.toString(),
      hasNafezaToken: hasToken, maskedNafezaToken: maskedToken, nafezaToken: maskedToken ?? json['nafeza_token']?.toString(),
      nafezaTokenExpiry: json['nafeza_token_expiry'] != null ? DateTime.tryParse(json['nafeza_token_expiry'].toString()) : null,
      nafezaTokenDaysToRenew: json['nafeza_token_days_to_renew'] as int?,
      certifications: CompanyCertificationsModel.fromJson(certsJson),
      isActive: json.containsKey('is_active') ? parseBool(json['is_active']) : true,
      notes: json['notes']?.toString(),
    );
  }

  Map<String, dynamic> toJson() => {
    if (companyId != null) 'company_id': companyId,
    'importer_name': importerName, 'address': address, 'country': country, 'entity_type': entityType,
    if (foreignExporterRegistrationType != null) 'foreign_exporter_registration_type': foreignExporterRegistrationType,
    if (importerId != null) 'importer_id': importerId,
    if (importerIdExpiry != null) 'importer_id_expiry': _fmt(importerIdExpiry),
    if (vatId != null) 'vat_id': vatId,
    if (vatIdExpiry != null) 'vat_id_expiry': _fmt(vatIdExpiry),
    if (registrationNumber != null) 'registration_number': registrationNumber,
    if (registrationExpiry != null) 'registration_expiry': _fmt(registrationExpiry),
    'phone': phone, 'mobile': mobile, 'fax': fax, 'email': email,
    'secondary_email': secondaryEmail, 'website': website,
    if (nafezaToken != null && nafezaToken!.trim().isNotEmpty && !nafezaToken!.trim().startsWith('****')) 'nafeza_token': nafezaToken!.trim(),
    'nafeza_token_expiry': _fmt(nafezaTokenExpiry),
    'is_active': isActive, 'notes': notes,
    'certifications': certifications.toJson(),
    ...certifications.toLegacyJson(),
  };
  DateTime? get soonestCertificateExpiry => CertificateExpiry.soonest([
        nafezaTokenExpiry, if (hasWipo) wipoExpiry,
        if (hasEuipo) euipoExpiry,
        if (hasGlobalBrand) globalBrandExpiry,
        if (hasIso9001) iso9001Expiry,
      ]);
}
