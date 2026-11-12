import 'package:flutter/material.dart';
import 'step_config_pdf_builder.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/services/file_save_helper.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../models/step_config_model.dart';

/// Dedicated Export & Dossier Service for Screen 67:
/// Lifecycle Steps Risk Classification & Skip Policy Governance Hub.
class StepConfigExportService {
  static String _cleanTsv(String val) {
    return val
        .replaceAll('\t', ' ')
        .replaceAll('\r', '')
        .replaceAll('\n', ' ')
        .trim();
  }

  static String _csvQuote(String val) {
    final cleaned = val.replaceAll('\r', '').trim();
    if (cleaned.contains(',') ||
        cleaned.contains('"') ||
        cleaned.contains('\n')) {
      return '"${cleaned.replaceAll('"', '""')}"';
    }
    return cleaned;
  }

  static String _localizedPolicy(String policy, AppLocalizations l) {
    switch (policy.toLowerCase()) {
      case 'blocked':
        return l.stepConfigPolicyBlocked;
      case 'single_approval':
        return l.stepConfigPolicySingleApproval;
      case 'dual_approval':
        return l.stepConfigPolicyDualApproval;
      default:
        return policy;
    }
  }

  static String _localizedStepName(StepConfigModel cfg, bool isArabic) {
    return isArabic ? cfg.stepNameAr : cfg.stepNameEn;
  }

  static String _localizedPendingRef(bool supported, AppLocalizations l) {
    return supported
        ? l.stepConfigPendingRefAllowed
        : l.stepConfigPendingRefBlocked;
  }

  /// Converts single step configuration to a single-line summary string for clipboard copy
  static String toRowSummary(StepConfigModel cfg, AppLocalizations l,
      {required bool isArabic}) {
    final name = _localizedStepName(cfg, isArabic);
    final policy = _localizedPolicy(cfg.skipPolicy, l);
    final pending = _localizedPendingRef(cfg.supportsPendingReference, l);
    final roles = cfg.approverRoles.join(', ');
    final modified = cfg.lastModifiedBy ?? '-';

    return [
      '${l.stepConfigColPhaseCode}: P${cfg.phaseId}-${cfg.stepCode}',
      '${l.stepConfigColStepName}: $name',
      '${l.stepConfigColSkipPolicy}: $policy',
      '${l.stepConfigColApproverRoles}: $roles',
      '${l.stepConfigColPendingRef}: $pending',
      '${l.stepConfigColReasonCategories}: ${cfg.reasonCategories.length}',
      '${l.stepConfigColLastModified}: $modified',
    ].join(' | ');
  }

  /// Exports step configurations to TSV format with UTF-8 BOM
  static String exportToTsv(List<StepConfigModel> configs, AppLocalizations l,
      {required bool isArabic}) {
    final buffer = StringBuffer();
    // UTF-8 BOM
    buffer.write('\uFEFF');

    // Headers
    final headers = [
      '#',
      _cleanTsv(l.stepConfigColPhaseCode),
      _cleanTsv(l.stepConfigColStepName),
      _cleanTsv(l.stepConfigColSkipPolicy),
      _cleanTsv(l.stepConfigColApproverRoles),
      _cleanTsv(l.stepConfigColPendingRef),
      _cleanTsv(l.stepConfigColReasonCategories),
      _cleanTsv(l.stepConfigColLastModified),
    ];
    buffer.writeln(headers.join('\t'));

    // Rows
    for (int i = 0; i < configs.length; i++) {
      final c = configs[i];
      final row = [
        '${i + 1}',
        _cleanTsv('P${c.phaseId}-${c.stepCode}'),
        _cleanTsv(_localizedStepName(c, isArabic)),
        _cleanTsv(_localizedPolicy(c.skipPolicy, l)),
        _cleanTsv(c.approverRoles.join(', ')),
        _cleanTsv(_localizedPendingRef(c.supportsPendingReference, l)),
        '${c.reasonCategories.length}',
        _cleanTsv(c.lastModifiedBy ?? '-'),
      ];
      buffer.writeln(row.join('\t'));
    }

    return buffer.toString();
  }

  /// Exports step configurations to CSV format with UTF-8 BOM and RFC 4180 escaping
  static String exportToCsv(List<StepConfigModel> configs, AppLocalizations l,
      {required bool isArabic}) {
    final buffer = StringBuffer();
    // UTF-8 BOM
    buffer.write('\uFEFF');

    // Headers
    final headers = [
      '#',
      _csvQuote(l.stepConfigColPhaseCode),
      _csvQuote(l.stepConfigColStepName),
      _csvQuote(l.stepConfigColSkipPolicy),
      _csvQuote(l.stepConfigColApproverRoles),
      _csvQuote(l.stepConfigColPendingRef),
      _csvQuote(l.stepConfigColReasonCategories),
      _csvQuote(l.stepConfigColLastModified),
    ];
    buffer.writeln(headers.join(','));

    // Rows
    for (int i = 0; i < configs.length; i++) {
      final c = configs[i];
      final row = [
        '${i + 1}',
        _csvQuote('P${c.phaseId}-${c.stepCode}'),
        _csvQuote(_localizedStepName(c, isArabic)),
        _csvQuote(_localizedPolicy(c.skipPolicy, l)),
        _csvQuote(c.approverRoles.join('; ')),
        _csvQuote(_localizedPendingRef(c.supportsPendingReference, l)),
        '${c.reasonCategories.length}',
        _csvQuote(c.lastModifiedBy ?? '-'),
      ];
      buffer.writeln(row.join(','));
    }

    return buffer.toString();
  }

  /// Saves TSV file and copies TSV to clipboard
  static Future<void> saveTsvToFile(
      BuildContext context, List<StepConfigModel> configs,
      {required bool isArabic}) async {
    final l = context.l10n;
    final tsvData = exportToTsv(configs, l, isArabic: isArabic);
    await CopyHelper.copy(context, tsvData,
        customMessage: l.stepConfigCopiedTsvSuccess);
    if (!context.mounted) return;

    final timestamp = DateTime.now()
        .toIso8601String()
        .replaceAll(':', '-')
        .substring(0, 19);
    final filename = 'step_configs_export_$timestamp.tsv';

    await FileSaveHelper.saveText(
      context: context,
      textContent: tsvData,
      defaultFileName: filename,
      dialogTitle: l.stepConfigExportTsvBtn,
      allowedExtensions: ['tsv'],
      addUtf8Bom: false,
    );
  }

  /// Saves CSV file and copies CSV to clipboard
  static Future<void> saveCsvToFile(
      BuildContext context, List<StepConfigModel> configs,
      {required bool isArabic}) async {
    final l = context.l10n;
    final csvData = exportToCsv(configs, l, isArabic: isArabic);
    await CopyHelper.copy(context, csvData,
        customMessage: l.stepConfigCopiedExcelSuccess);
    if (!context.mounted) return;

    final timestamp = DateTime.now()
        .toIso8601String()
        .replaceAll(':', '-')
        .substring(0, 19);
    final filename = 'step_configs_export_$timestamp.csv';

    await FileSaveHelper.saveText(
      context: context,
      textContent: csvData,
      defaultFileName: filename,
      dialogTitle: l.stepConfigExportExcelBtn,
      allowedExtensions: ['csv'],
      addUtf8Bom: false,
    );
  }

  /// Generates a structured multi-line operational dossier text
  static String buildDossier(List<StepConfigModel> configs, AppLocalizations l,
      {required bool isArabic}) {
    final buffer = StringBuffer();
    final totalCount = configs.length;
    final blockedCount = configs.where((c) => c.isBlocked).length;
    final singleCount = configs.where((c) => c.isSingleApproval).length;
    final dualCount = configs.where((c) => c.isDualApproval).length;
    final pendingCount =
        configs.where((c) => c.supportsPendingReference).length;

    buffer.writeln(l.stepConfigDossierHeader);
    buffer.writeln(
        'Generated: ${DateTime.now().toIso8601String().substring(0, 19).replaceAll("T", " ")}');
    buffer.writeln();

    buffer.writeln(l.stepConfigDossierKpiSummary);
    buffer.writeln('• ${l.stepConfigPhaseAll}: $totalCount');
    buffer.writeln('• ${l.stepConfigPolicyBlocked}: $blockedCount');
    buffer.writeln('• ${l.stepConfigPolicySingleApproval}: $singleCount');
    buffer.writeln('• ${l.stepConfigPolicyDualApproval}: $dualCount');
    buffer.writeln('• ${l.stepConfigPendingRefAllowed}: $pendingCount');
    buffer.writeln();

    buffer.writeln(l.stepConfigDossierRecordsDetails);
    for (int i = 0; i < configs.length; i++) {
      final c = configs[i];
      final summary = toRowSummary(c, l, isArabic: isArabic);
      buffer.writeln('${i + 1}. $summary');
    }
    buffer.writeln();
    buffer.writeln(l.stepConfigDossierFooter);

    return buffer.toString();
  }

  /// Copies formatted dossier directly to system clipboard
  static Future<void> copyDossierToClipboard(
      BuildContext context, List<StepConfigModel> configs,
      {required bool isArabic}) async {
    final l = context.l10n;
    final dossier = buildDossier(configs, l, isArabic: isArabic);
    await CopyHelper.copy(context, dossier,
        customMessage: l.stepConfigCopiedDossierSuccess);
  }

  /// Prints or saves a vector A4 PDF using Cairo font with official layout
  /// Prints or saves a vector A4 PDF using Cairo font with official layout
  static Future<void> printOrSavePdf(
      BuildContext context, List<StepConfigModel> configs,
      {required bool isArabic}) async {
    await StepConfigPdfBuilder.printOrSavePdf(context, configs, isArabic: isArabic);
  }
}
