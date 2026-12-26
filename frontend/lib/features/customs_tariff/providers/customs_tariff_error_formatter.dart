import 'package:dio/dio.dart';

import '../../../core/constants/api_constants.dart';

/// Structured error message codes for Customs Tariff API operations.
enum CustomsTariffErrorOp {
  createTariff,
  updateTariff,
  estimateDuty,
  estimateMultiItem,
  simulateImportFile,
  uploadExcel,
  parseAndSyncNafeza,
  verifyTariff,
  createAgreement,
  parseSmartText,
  saveWithAgreements,
}

String _defaultMessageForOp(CustomsTariffErrorOp op, {required bool isArabic}) {
  if (isArabic) {
    return switch (op) {
      CustomsTariffErrorOp.createTariff => 'فشل في إضافة البند الجمركي.',
      CustomsTariffErrorOp.updateTariff => 'فشل في تحديث البند الجمركي.',
      CustomsTariffErrorOp.estimateDuty => 'فشل في احتساب الضريبة الجمركية.',
      CustomsTariffErrorOp.estimateMultiItem =>
        'فشل في احتساب الرسوم للأصناف المتعددة.',
      CustomsTariffErrorOp.simulateImportFile =>
        'فشل في محاكاة واحتساب الرسوم الجمركية لملف الاستيراد.',
      CustomsTariffErrorOp.uploadExcel => 'فشل في رفع ملف الإكسيل.',
      CustomsTariffErrorOp.parseAndSyncNafeza =>
        'فشل في استخراج البيانات ومزامنة جدول التعريفة والاتفاقيات.',
      CustomsTariffErrorOp.verifyTariff =>
        'فشل في التحقق/تحديث البند الجمركي.',
      CustomsTariffErrorOp.createAgreement =>
        'فشل في إضافة الاتفاقية التفضيلية.',
      CustomsTariffErrorOp.parseSmartText => 'فشل في تحليل نص البند الجمركي.',
      CustomsTariffErrorOp.saveWithAgreements =>
        'فشل في حفظ البند الجمركي بالاتفاقيات.',
    };
  }
  return switch (op) {
    CustomsTariffErrorOp.createTariff => 'Failed to add customs tariff item.',
    CustomsTariffErrorOp.updateTariff => 'Failed to update customs tariff item.',
    CustomsTariffErrorOp.estimateDuty => 'Failed to calculate customs duty.',
    CustomsTariffErrorOp.estimateMultiItem =>
      'Failed to calculate multi-item duties.',
    CustomsTariffErrorOp.simulateImportFile =>
      'Failed to simulate customs duties for the import file.',
    CustomsTariffErrorOp.uploadExcel => 'Failed to upload Excel file.',
    CustomsTariffErrorOp.parseAndSyncNafeza =>
      'Failed to parse data and sync tariff schedule and agreements.',
    CustomsTariffErrorOp.verifyTariff => 'Failed to verify/update tariff item.',
    CustomsTariffErrorOp.createAgreement =>
      'Failed to add preferential agreement.',
    CustomsTariffErrorOp.parseSmartText => 'Failed to parse tariff block text.',
    CustomsTariffErrorOp.saveWithAgreements =>
      'Failed to save tariff item with agreements.',
  };
}

/// Formats a [DioException] or unexpected error for Customs Tariff operations
/// in the active locale without leaking Arabic into English mode.
String formatCustomsTariffDioError(
  dynamic error,
  CustomsTariffErrorOp op, {
  required bool isArabic,
}) {
  final defaultMsg = _defaultMessageForOp(op, isArabic: isArabic);
  if (error is DioException) {
    final data = error.response?.data;
    if (data is Map) {
      final detail = data['detail'];
      if (detail is String) return detail;
      if (detail is Map) {
        final msgEn = detail['message_en']?.toString();
        if (!isArabic && msgEn != null && msgEn.isNotEmpty) return msgEn;
        if (detail['message'] != null) return detail['message'].toString();
      }
      if (detail is List) {
        final lines = <String>[];
        for (final item in detail) {
          if (item is Map) {
            final loc = (item['loc'] as List?)
                    ?.where((p) => p.toString() != 'body')
                    .join(' -> ') ??
                '';
            final msg = item['msg']?.toString() ?? item.toString();
            lines.add(loc.isNotEmpty ? '- $loc: $msg' : '- $msg');
          } else {
            lines.add('- $item');
          }
        }
        final header = isArabic
            ? 'أخطاء في التحقق من البيانات:'
            : 'Validation errors:';
        return '$header\n${lines.join('\n')}';
      }
      if (data['message'] != null) return data['message'].toString();
      return data.toString();
    }
    if (error.type == DioExceptionType.connectionTimeout ||
        error.type == DioExceptionType.receiveTimeout) {
      return isArabic
          ? 'انتهت مهلة الاتصال بالخادم. يرجى التأكد من تشغيل السيرفر.'
          : 'Server connection timed out. Please verify the server is running.';
    }
    if (error.type == DioExceptionType.connectionError) {
      return isArabic
          ? 'تعذر الاتصال بخادم الباك إند (${ApiConstants.serverUrl}). يرجى التأكد من تشغيل السيرفر.'
          : 'Unable to reach backend server (${ApiConstants.serverUrl}). Please verify the server is running.';
    }
    return error.message ?? defaultMsg;
  }
  final detailsLabel = isArabic ? 'التفاصيل' : 'Details';
  return '$defaultMsg\n$detailsLabel: $error';
}

/// Formats a non-Dio unexpected error for Customs Tariff operations.
String formatCustomsTariffUnexpectedError(
  CustomsTariffErrorOp op,
  Object error, {
  required bool isArabic,
}) {
  return '${_defaultMessageForOp(op, isArabic: isArabic)}\n$error';
}
