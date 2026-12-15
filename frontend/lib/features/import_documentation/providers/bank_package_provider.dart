import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/constants/api_constants.dart';
import '../../../core/network/api_client.dart';
import '../models/bank_package_model.dart';
import 'import_documentation_provider.dart';

final bankPackageChecklistProvider =
    FutureProvider.autoDispose.family<BankPackageChecklistModel?, int>((ref, importFileId) async {
  return ref.read(bankPackageServiceProvider).fetchChecklist(importFileId);
});

final bankPackageServiceProvider = Provider<BankPackageService>((ref) {
  return BankPackageService(ref.read(dioProvider), ref);
});

class BankPackageService {
  final Dio _dio;
  final Ref _ref;

  BankPackageService(this._dio, this._ref);

  Future<BankPackageChecklistModel> fetchChecklist(int importFileId) async {
    final res = await _dio.get('${ApiConstants.baseUrl}/bank-form4/bank-package/$importFileId');
    return BankPackageChecklistModel.fromJson(Map<String, dynamic>.from(res.data as Map));
  }

  Future<BankPackageChecklistModel> approveOverride(
    int importFileId, {
    required String reason,
    String? notes,
  }) async {
    final res = await _dio.post(
      '${ApiConstants.baseUrl}/bank-form4/bank-package/$importFileId/override',
      data: {
        'reason': reason.trim(),
        if (notes != null && notes.trim().isNotEmpty) 'notes': notes.trim(),
      },
    );
    final updated = BankPackageChecklistModel.fromJson(Map<String, dynamic>.from(res.data as Map));
    _ref.invalidate(bankPackageChecklistProvider(importFileId));
    invalidateImportDocDependents(_ref);
    await _ref.read(bankingDocumentsProvider.notifier).fetchBankingDocuments();
    return updated;
  }
}
