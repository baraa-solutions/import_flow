import 'package:dio/dio.dart';

import '../network/api_error.dart';
import 'app_localizations.dart';
import 'system_messages/system_message_renderer.dart';

/// Backend error codes the screens react to (the text itself comes from the system-message catalog).
class ApiErrorCode {
  ApiErrorCode._();

  static const customsFxRateMissing = 'CUSTOMS_FX_RATE_MISSING';
  static const irAssessmentExists = 'IR_ASSESSMENT_EXISTS';
  static const scenarioSessionExists = 'SCENARIO_SESSION_EXISTS';
  static const scenarioItemsBooked = 'SCENARIO_ITEMS_BOOKED';
  static const consultationExists = 'CONSULTATION_EXISTS';
  static const ccSettlementLocked = 'CC_SETTLEMENT_LOCKED';
  static const ccBankLinkMockDisabled = 'CC_BANK_LINK_MOCK_DISABLED';
  static const ccActualDutyZeroConflict = 'CC_ACTUAL_DUTY_ZERO_CONFLICT';
  static const ccReconcileLocalEstimateForbidden = 'CC_RECONCILE_LOCAL_ESTIMATE_FORBIDDEN';
  static const ccReconcileNullSourceNeedsReview = 'CC_RECONCILE_NULL_SOURCE_NEEDS_REVIEW';
  static const ccReconcileTotalMismatch = 'CC_RECONCILE_TOTAL_MISMATCH';
  static const ccReconcileDuplicateRequest = 'CC_RECONCILE_DUPLICATE_REQUEST';
  static const wrClaimCurrencyInvalid = 'WR_CLAIM_CURRENCY_INVALID';
  static const listSortFieldInvalid = 'LIST_SORT_FIELD_INVALID';
  static const currencyNotFound = 'CURRENCY_NOT_FOUND';
  static const currencyRateMissing = 'CURRENCY_RATE_MISSING';
  static const ctCustomsRateMissing = 'CT_CUSTOMS_RATE_MISSING';
  static const importFileClosed = 'IMPORT_FILE_CLOSED';
  static const ifPoRequired = 'IF_PO_REQUIRED';
  static const ifStatusTransitionInvalid = 'IF_STATUS_TRANSITION_INVALID';
  static const wrFieldNotEditable = 'WR_FIELD_NOT_EDITABLE';
  static const wrStatusChangeNotAllowed = 'WR_STATUS_CHANGE_NOT_ALLOWED';
  static const wrCustomsNotReleased = 'WR_CUSTOMS_NOT_RELEASED';
  static const wrGrnLocked = 'WR_GRN_LOCKED';
  static const currencyCodeUnknown = 'CURRENCY_CODE_UNKNOWN';
  static const wrDateInFuture = 'WR_DATE_IN_FUTURE';
  static const wrVerdictInconsistentExpected = 'WR_VERDICT_INCONSISTENT_EXPECTED';
  static const fcExportBlocked = 'FC_EXPORT_BLOCKED';
  static const fcClosureBlocked = 'FC_CLOSURE_BLOCKED';
  static const ctSimulationNoLines = 'CT_SIMULATION_NO_LINES';
  static const ctSimulationNoBroker = 'CT_SIMULATION_NO_BROKER';
  static const settlementDuplicateActive = 'SETTLEMENT_DUPLICATE_ACTIVE';
  static const invoicesNotReady = 'INVOICES_NOT_READY';
  static const settlementActualFobMissing = 'SETTLEMENT_ACTUAL_FOB_MISSING';
  static const settlementCustomsComponentsIncomplete = 'SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE';
  static const settlementCustomsLocalEstimateOnly = 'SETTLEMENT_CUSTOMS_LOCAL_ESTIMATE_ONLY';
  static const currencyRateExists = 'CURRENCY_RATE_EXISTS';
  static const currencyBaseExists = 'CURRENCY_BASE_EXISTS';
  static const recordVersionConflict = 'RECORD_VERSION_CONFLICT';
  static const bankPackageIncomplete = 'BANK_PACKAGE_INCOMPLETE';
  static const insDeferredInsurerRequired = 'INS_DEFERRED_INSURER_REQUIRED';
  static const insDeferredPremiumRequired = 'INS_DEFERRED_PREMIUM_REQUIRED';
  static const insDeferredStatusInvalid = 'INS_DEFERRED_STATUS_INVALID';
  static const insTransitionNotAllowed = 'INS_TRANSITION_NOT_ALLOWED';
  static const insCifZeroOrInvalid = 'INS_CIF_ZERO_OR_INVALID';
  static const insFxRateMissing = 'INS_FX_RATE_MISSING';
  static const recordLockedByAnotherUser = 'RECORD_LOCKED_BY_ANOTHER_USER';
  static const recordLockExpired = 'RECORD_LOCK_EXPIRED';
  static const recordLockRequired = 'RECORD_LOCK_REQUIRED';
  static const versionRequired = 'VERSION_REQUIRED';
  static const whtForeignForbidden = 'WHT_FOREIGN_FORBIDDEN';
  static const whtProviderRequired = 'WHT_PROVIDER_REQUIRED';
  static const whtVatInvalid = 'WHT_VAT_INVALID';
  static const whtVatRequired = 'WHT_VAT_REQUIRED';
  static const whtRateNotConfigured = 'WHT_RATE_NOT_CONFIGURED';
  static const authSessionAlreadyActive = 'AUTH_SESSION_ALREADY_ACTIVE';
}

/// User-facing, localized text for a failed API call.
///
/// - 403: "you do not have permission" (no global SnackBar handler exists, so each
///   screen shows this text);
/// - a structured detail `{code, message, ...}`: rendered from the code in the user's
///   language via the system-message catalog, falling back to the backend `message`;
/// - anything else: [ApiError.message].
class ApiErrorText {
  ApiErrorText._();

  /// The `detail` object of a 4xx response, or null.
  static Map<String, dynamic>? detail(Object? error) {
    if (error is! DioException) return null;
    final data = error.response?.data;
    if (data is! Map) return null;
    final d = data['detail'];
    return d is Map ? Map<String, dynamic>.from(d) : null;
  }

  /// `detail.code` (or `detail.error_code`) of a structured error response, or null.
  static String? code(Object? error) {
    final d = detail(error);
    return (d?['code'] ?? d?['error_code'])?.toString();
  }

  /// True when [error] is an HTTP 423 Locked response or carries
  /// [ApiErrorCode.recordLockedByAnotherUser].
  static bool isRecordLocked(Object? error) {
    if (error is DioException && error.response?.statusCode == 423) {
      return true;
    }
    return code(error) == ApiErrorCode.recordLockedByAnotherUser;
  }

  /// True when [error] carries [ApiErrorCode.recordLockExpired].
  static bool isLockExpired(Object? error) =>
      code(error) == ApiErrorCode.recordLockExpired;

  /// True when [error] carries [ApiErrorCode.recordLockRequired].
  static bool isLockRequired(Object? error) =>
      code(error) == ApiErrorCode.recordLockRequired;

  /// True when [error] carries [ApiErrorCode.versionRequired].
  static bool isVersionRequired(Object? error) =>
      code(error) == ApiErrorCode.versionRequired;

  /// True when [error] is any pessimistic edit-lock error (including HTTP 423).
  static bool isLockError(Object? error) =>
      isRecordLocked(error) ||
      isLockExpired(error) ||
      isLockRequired(error) ||
      isVersionRequired(error);

  /// Localized fallback text for edit-lock / version error codes when the
  /// system-message catalog does not yet define a template for [code].
  static String? lockMessageForCode(
    AppLocalizations l10n,
    String code, {
    Map<String, dynamic>? detail,
  }) {
    final isAr = l10n.isArabic;
    switch (code) {
      case ApiErrorCode.recordLockedByAnotherUser:
        final holder = _readLockHolder(detail);
        final lockedAt = _readLockTime(detail);
        if (holder != null && lockedAt != null) {
          return isAr
              ? 'مفتوح للتعديل بواسطة $holder منذ $lockedAt'
              : 'Open for editing by $holder since $lockedAt';
        }
        if (holder != null) {
          return isAr
              ? 'هذا السجل قيد التعديل حالياً بواسطة $holder. تم فتحه بوضع القراءة فقط.'
              : 'This record is currently being edited by $holder. Opened in read-only mode.';
        }
        return isAr
            ? 'هذا السجل قيد التعديل حالياً بواسطة مستخدم آخر. تم فتحه بوضع القراءة فقط.'
            : 'This record is currently being edited by another user. Opened in read-only mode.';
      case ApiErrorCode.recordLockExpired:
        return isAr
            ? 'انتهت صلاحية قفل التعديل بسبب عدم النشاط أو انتهاء المهلة. يرجى إعادة فتح وضع التعديل.'
            : 'Your edit lock has expired due to inactivity or timeout. Please re-acquire edit mode.';
      case ApiErrorCode.recordLockRequired:
        return isAr
            ? 'يجب الحصول على قفل تعديل نشط قبل حفظ التغييرات على هذا السجل.'
            : 'An active edit lock is required before saving changes to this record.';
      case ApiErrorCode.versionRequired:
        return isAr
            ? 'رقم نسخة السجل مطلوب لإتمام عملية الحفظ بأمان. يرجى تحديث البيانات والمحاولة مجدداً.'
            : 'The record version is required to save safely. Please reload and try again.';
      default:
        return null;
    }
  }

  static String? _readLockHolder(Map<String, dynamic>? detail) {
    if (detail == null) return null;
    final name = detail['locked_by_name']?.toString().trim();
    if (name != null && name.isNotEmpty) return name;
    final by = detail['locked_by']?.toString().trim();
    if (by != null && by.isNotEmpty) return by;
    return null;
  }

  static String? _readLockTime(Map<String, dynamic>? detail) {
    if (detail == null) return null;
    final raw = detail['locked_at']?.toString().trim();
    if (raw == null || raw.isEmpty) return null;
    return raw;
  }

  static String of(AppLocalizations l10n, Object? error, {String? fallback}) {
    if (ApiError.isForbidden(error) && !ApiError.isPasswordChangeRequired(error)) {
      return l10n.apiNoPermission;
    }
    final d = detail(error);
    final c = (d?['code'] ?? d?['error_code'])?.toString();
    if (d != null && c != null) {
      // Backend system-message catalog (note / body part); the detail carries the params.
      for (final part in const [SystemMessagePart.note, SystemMessagePart.body]) {
        final rendered = SystemMessageRenderer.tryRender(code: c, params: d, part: part, l10n: l10n);
        if (rendered != null) return rendered;
      }
      // Bilingual errors without a catalog entry (e.g. PAYMENT_MILESTONE_GATE_BLOCKED) carry `message`
      // (Arabic) and `message_en`.
      final messageEn = d['message_en']?.toString();
      if (!l10n.isArabic && messageEn != null && messageEn.isNotEmpty) return messageEn;
      final lockFallback = lockMessageForCode(l10n, c, detail: d);
      if (lockFallback != null) return lockFallback;
      final message = d['message']?.toString();
      if (message != null && message.isNotEmpty) return message;
    }
    if (error is DioException && error.response?.statusCode == 423) {
      return lockMessageForCode(
        l10n,
        ApiErrorCode.recordLockedByAnotherUser,
        detail: d,
      )!;
    }
    return ApiError.message(error, fallback: fallback);
  }
}
