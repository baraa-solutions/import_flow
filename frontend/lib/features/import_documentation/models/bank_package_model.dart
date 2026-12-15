import 'package:dio/dio.dart';

import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';

String localizeBankPackageItemCode(AppLocalizations l, String code) {
  switch (code.trim().toUpperCase()) {
    case 'COMMERCIAL_INVOICE':
      return l.bankPackageItemCommercialInvoice;
    case 'BILL_OF_LADING':
      return l.bankPackageItemBillOfLading;
    case 'CERTIFICATE_OF_ORIGIN':
    case 'COO_EUR1':
      return l.bankPackageItemCooEur1;
    case 'PACKING_LIST':
      return l.bankPackageItemPackingList;
    case 'SWIFT_COMPLIANCE':
      return l.bankPackageItemSwiftCompliance;
    default:
      final cleaned = code.trim().replaceAll('_', ' ');
      if (cleaned.isEmpty) return '-';
      return cleaned
          .toLowerCase()
          .split(RegExp(r'\s+'))
          .map((w) => w.isEmpty ? '' : '${w[0].toUpperCase()}${w.substring(1)}')
          .join(' ');
  }
}

class BankPackageChecklistItemModel {
  final String itemCode;
  final String labelEn;
  final String status;
  final int? documentId;
  final int? currentVersionId;
  final int? currentVersionNumber;
  final String? sha256Hash;
  final String? blockingReason;
  final String? w23OverallStatus;

  const BankPackageChecklistItemModel({
    required this.itemCode,
    required this.labelEn,
    required this.status,
    this.documentId,
    this.currentVersionId,
    this.currentVersionNumber,
    this.sha256Hash,
    this.blockingReason,
    this.w23OverallStatus,
  });

  bool get isPassed => status.toUpperCase() == 'PASSED';
  bool get isMissing => status.toUpperCase() == 'MISSING';
  bool get isFailed => status.toUpperCase() == 'FAILED';
  bool get isStale => status.toUpperCase() == 'VERSION_STALE';

  String localizedTitle(AppLocalizations l) => localizeBankPackageItemCode(l, itemCode);

  factory BankPackageChecklistItemModel.fromJson(Map<String, dynamic> json) {
    return BankPackageChecklistItemModel(
      itemCode: json['item_code']?.toString() ?? '',
      labelEn: json['label_en']?.toString() ?? '',
      status: json['status']?.toString() ?? 'MISSING',
      documentId: (json['document_id'] as num?)?.toInt(),
      currentVersionId: (json['current_version_id'] as num?)?.toInt(),
      currentVersionNumber: (json['current_version_number'] as num?)?.toInt(),
      sha256Hash: json['sha256_hash']?.toString(),
      blockingReason: json['blocking_reason']?.toString(),
      w23OverallStatus: json['w23_overall_status']?.toString(),
    );
  }
}

class BankPackageChecklistModel {
  final int importFileId;
  final String importFileCode;
  final String status;
  final bool isComplete;
  final bool canAdvanceForm4;
  final bool swiftCompliant;
  final List<String> missingItems;
  final List<String> failedItems;
  final List<String> blockingReasons;
  final String packageFingerprint;
  final Map<String, dynamic>? overrideInfo;
  final List<BankPackageChecklistItemModel> items;

  const BankPackageChecklistModel({
    required this.importFileId,
    required this.importFileCode,
    required this.status,
    required this.isComplete,
    required this.canAdvanceForm4,
    required this.swiftCompliant,
    this.missingItems = const [],
    this.failedItems = const [],
    this.blockingReasons = const [],
    this.packageFingerprint = '',
    this.overrideInfo,
    this.items = const [],
  });

  bool get isOverridden => status.toUpperCase() == 'OVERRIDDEN';
  String? get overrideApprovedBy => overrideInfo?['approved_by']?.toString();
  String? get overrideReason => overrideInfo?['reason']?.toString();

  factory BankPackageChecklistModel.fromJson(Map<String, dynamic> json) {
    return BankPackageChecklistModel(
      importFileId: (json['import_file_id'] as num?)?.toInt() ?? 0,
      importFileCode: json['import_file_code']?.toString() ?? '',
      status: json['status']?.toString() ?? 'INCOMPLETE',
      isComplete: json['is_complete'] == true,
      canAdvanceForm4: json['can_advance_form4'] == true,
      swiftCompliant: json['swift_compliant'] == true,
      missingItems: (json['missing_items'] as List<dynamic>?)?.map((e) => e.toString()).toList() ?? const [],
      failedItems: (json['failed_items'] as List<dynamic>?)?.map((e) => e.toString()).toList() ?? const [],
      blockingReasons: (json['blocking_reasons'] as List<dynamic>?)?.map((e) => e.toString()).toList() ?? const [],
      packageFingerprint: json['package_fingerprint']?.toString() ?? '',
      overrideInfo: json['override_info'] is Map
          ? Map<String, dynamic>.from(json['override_info'] as Map)
          : null,
      items: (json['items'] as List<dynamic>?)
              ?.whereType<Map>()
              .map((e) => BankPackageChecklistItemModel.fromJson(Map<String, dynamic>.from(e)))
              .toList() ??
          const [],
    );
  }
}

class BankPackageIncompleteDetail {
  final Object rawError;
  final List<String> missingItems;
  final List<String> failedItems;
  final List<String> blockingReasons;

  const BankPackageIncompleteDetail({
    required this.rawError,
    this.missingItems = const [],
    this.failedItems = const [],
    this.blockingReasons = const [],
  });

  static BankPackageIncompleteDetail? tryParse(Object? error) {
    if (error == null) return null;
    if (ApiErrorText.code(error) != ApiErrorCode.bankPackageIncomplete) return null;
    Map<String, dynamic>? detail;
    if (error is DioException && error.response?.data is Map) {
      final data = Map<String, dynamic>.from(error.response!.data as Map);
      if (data['detail'] is Map) {
        detail = Map<String, dynamic>.from(data['detail'] as Map);
      } else {
        detail = data;
      }
    }
    return BankPackageIncompleteDetail(
      rawError: error,
      missingItems: (detail?['missing_items'] as List<dynamic>?)?.map((e) => e.toString()).toList() ?? const [],
      failedItems: (detail?['failed_items'] as List<dynamic>?)?.map((e) => e.toString()).toList() ?? const [],
      blockingReasons: (detail?['blocking_reasons'] as List<dynamic>?)?.map((e) => e.toString()).toList() ?? const [],
    );
  }
}
