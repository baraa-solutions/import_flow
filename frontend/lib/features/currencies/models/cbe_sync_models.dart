/// Expands a plain or scientific-notation decimal string using pure digit
/// shifting (no floating-point conversion or precision loss).
String? _expandDecimalString(String input) {
  final match = RegExp(
    r'^(-?)(\d+)(?:\.(\d+))?(?:[eE]([+-]?\d+))?$',
  ).firstMatch(input);
  if (match == null) return null;

  final sign = match.group(1)!;
  final rawInt = match.group(2)!;
  final rawFrac = match.group(3) ?? '';
  final expStr = match.group(4);

  if (expStr == null) {
    return '$sign$rawInt${rawFrac.isEmpty ? '' : '.$rawFrac'}';
  }

  final exp = int.tryParse(expStr);
  if (exp == null || exp.abs() > 100) return null;

  final digits = '$rawInt$rawFrac';
  if (RegExp(r'^0+$').hasMatch(digits)) {
    return '${sign}0';
  }

  final decimalPos = rawInt.length + exp;
  if (decimalPos <= 0) {
    return '${sign}0.${'0' * (-decimalPos)}$digits';
  }
  if (decimalPos >= digits.length) {
    return '$sign$digits${'0' * (decimalPos - digits.length)}';
  }
  return '$sign${digits.substring(0, decimalPos)}.${digits.substring(decimalPos)}';
}

/// Formats a CBE exchange rate string without truncating 5-8 decimal precision.
///
/// Mirrors the backend `_format_fx_rate` behavior:
/// - `null`, empty, or non-numeric (`"abc"`, `"NaN"`, `"Infinity"`) -> [fallback]
/// - scientific notation (e.g. `"1E-7"`, `"1.23E-5"`, `"5E+1"`) expanded exactly
/// - exact values with <= 4 decimal places are padded to 4 decimals (`50.5` -> `50.5000`)
/// - values with 5-8+ significant decimal places keep all non-zero trailing digits
///   (`50.123456` -> `50.123456`, `0.32145678` -> `0.32145678`, `50.12345000` -> `50.12345`)
String formatCbeRate(String? raw, {String fallback = '-'}) {
  if (raw == null) return fallback;
  final trimmed = raw.trim();
  if (trimmed.isEmpty || trimmed == 'null' || trimmed == fallback) {
    return fallback;
  }

  final expanded = _expandDecimalString(trimmed);
  if (expanded == null) return fallback;

  final negative = expanded.startsWith('-');
  final unsigned = negative ? expanded.substring(1) : expanded;
  final parts = unsigned.split('.');
  var intPart = parts[0].replaceFirst(RegExp(r'^0+(?=\d)'), '');
  var fracPart = parts.length > 1 ? parts[1] : '';
  fracPart = fracPart.replaceFirst(RegExp(r'0+$'), '');
  if (fracPart.length < 4) {
    fracPart = fracPart.padRight(4, '0');
  }
  final isZero = intPart == '0' && RegExp(r'^0+$').hasMatch(fracPart);
  final sign = (negative && !isZero) ? '-' : '';
  return '$sign$intPart.$fracPart';
}

String? _rawDecimalString(dynamic value) {
  if (value == null) return null;
  final text = value.toString().trim();
  if (text.isEmpty || text == 'null') return null;
  return text;
}

/// Single row returned in `CbeSyncResponse.preview` from `dry_run=true` or commit responses.
class CbePreviewRateItem {
  final String currencyCode;
  final String currencyName;
  final String effectiveDate;
  final String? oldCommercialRate;
  final String newCommercialRate;
  final String? oldCustomsRate;
  final String? newCustomsRate;
  final String? buyRate;
  final int unitDivisor;
  final String? existingCreatedBy;
  final bool isManualOverrideRequired;
  final String action; // 'insert' | 'update' | 'skip' | 'conflict' | 'error'

  const CbePreviewRateItem({
    required this.currencyCode,
    required this.currencyName,
    required this.effectiveDate,
    this.oldCommercialRate,
    required this.newCommercialRate,
    this.oldCustomsRate,
    this.newCustomsRate,
    this.buyRate,
    this.unitDivisor = 1,
    this.existingCreatedBy,
    this.isManualOverrideRequired = false,
    required this.action,
  });

  bool get isUnchangedSkip => action == 'skip' && oldCommercialRate != null;

  bool get isActionable =>
      action == 'insert' || action == 'update' || action == 'conflict';

  bool get isConflict => action == 'conflict' || isManualOverrideRequired;

  factory CbePreviewRateItem.fromJson(Map<String, dynamic> json) {
    return CbePreviewRateItem(
      currencyCode: json['currency_code']?.toString() ?? '',
      currencyName: json['currency_name']?.toString() ?? '',
      effectiveDate: json['effective_date']?.toString() ?? '',
      oldCommercialRate: _rawDecimalString(json['old_commercial_rate']),
      newCommercialRate: _rawDecimalString(json['new_commercial_rate']) ?? '',
      oldCustomsRate: _rawDecimalString(json['old_customs_rate']),
      newCustomsRate: _rawDecimalString(json['new_customs_rate']),
      buyRate: _rawDecimalString(json['buy_rate']),
      unitDivisor: (json['unit_divisor'] as num?)?.toInt() ?? 1,
      existingCreatedBy: json['existing_created_by']?.toString(),
      isManualOverrideRequired:
          json['is_manual_override_required'] as bool? ?? false,
      action: json['action']?.toString() ?? 'skip',
    );
  }
}

/// Response model for `POST /currencies/sync-cbe` and `POST /currencies/import-cbe-excel`.
class CbeSyncResult {
  final String status; // 'PREVIEW' | 'SUCCESS'
  final String source; // 'CBE_LIVE' | 'CBE_EXCEL'
  final String rateBasis;
  final String effectiveDate;
  final int syncedCount;
  final bool dryRun;
  final bool hasManualConflicts;
  final List<String> skippedCodes;
  final List<String> manualConflictCodes;
  final List<CbePreviewRateItem> preview;
  final String message;

  const CbeSyncResult({
    required this.status,
    required this.source,
    required this.rateBasis,
    required this.effectiveDate,
    required this.syncedCount,
    this.dryRun = false,
    this.hasManualConflicts = false,
    required this.skippedCodes,
    this.manualConflictCodes = const [],
    this.preview = const [],
    required this.message,
  });

  bool get isPreview => dryRun || status.toUpperCase() == 'PREVIEW';

  bool get requiresManualConfirmation =>
      hasManualConflicts ||
      manualConflictCodes.isNotEmpty ||
      preview.any((item) => item.isConflict);

  int get insertCount => preview.where((i) => i.action == 'insert').length;

  int get updateCount => preview.where((i) => i.action == 'update').length;

  int get conflictCount => preview.where((i) => i.action == 'conflict').length;

  int get skipCount => preview.where((i) => i.action == 'skip').length;

  int get actionableCount => preview.where((i) => i.isActionable).length;

  factory CbeSyncResult.fromJson(Map<String, dynamic> json) {
    final rawPreview = json['preview'];
    final previewList = rawPreview is List
        ? rawPreview
            .whereType<Map>()
            .map((e) => CbePreviewRateItem.fromJson(Map<String, dynamic>.from(e)))
            .toList()
        : const <CbePreviewRateItem>[];

    return CbeSyncResult(
      status: json['status']?.toString() ?? 'SUCCESS',
      source: json['source']?.toString() ?? 'CBE_LIVE',
      rateBasis: json['rate_basis']?.toString() ?? 'SELL',
      effectiveDate: json['effective_date']?.toString() ?? '',
      syncedCount: (json['synced_count'] as num?)?.toInt() ?? 0,
      dryRun: json['dry_run'] as bool? ?? false,
      hasManualConflicts: json['has_manual_conflicts'] as bool? ?? false,
      skippedCodes: (json['skipped_codes'] as List?)
              ?.map((e) => e.toString())
              .toList() ??
          const [],
      manualConflictCodes: (json['manual_conflict_codes'] as List?)
              ?.map((e) => e.toString())
              .toList() ??
          const [],
      preview: previewList,
      message: json['message']?.toString() ?? '',
    );
  }
}
