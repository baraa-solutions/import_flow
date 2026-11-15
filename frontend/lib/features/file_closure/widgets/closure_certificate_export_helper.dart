import 'dart:convert';
import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/services/file_save_helper.dart';
import '../models/file_closure_model.dart';
import 'closure_six_pillars_strip.dart';

/// Helper to generate and save the official textual file closure certificate
class ClosureCertificateExportHelper {
  static Future<void> exportCertificate({
    required BuildContext context,
    required OfficialClosureCertificateResponseModel cert,
    required ClosurePrecheckResponseModel? precheck,
    required ClosurePillars pillars,
    required String defaultFileCode,
  }) async {
    final l10n = context.l10n;
    String yn(bool ok, String yes, String no) => ok ? yes : no;
    const rule = '================================================================================';
    const thin = '--------------------------------------------------------------------------------';

    final notes = cert.archivalNotes?.trim() ?? '';
    final text = StringBuffer()
      ..writeln(rule)
      ..writeln(l10n.closureCertTitle)
      ..writeln(rule)
      ..writeln('${l10n.closureCertNumber}: ${cert.closureCode}')
      ..writeln('${l10n.closureCertIssuedAt}: ${cert.closedAt.isNotEmpty ? cert.closedAt : DateTime.now().toIso8601String()}')
      ..writeln('${l10n.closureCertFileCode}: ${cert.importFileCode}')
      ..writeln('${l10n.closureCertCompany}: ${cert.companyName}')
      ..writeln('${l10n.closureCertSupplier}: ${cert.supplierName}')
      ..writeln('${l10n.closureCertAuditor}: ${cert.auditorName}')
      ..writeln('${l10n.closureCertLocation}: ${cert.archiveLocation}')
      ..writeln(thin)
      ..writeln(l10n.closureCertPillarsHeader)
      ..writeln('1. ${l10n.closurePillarCustoms}: ${yn(pillars.customs, l10n.closureCertOk, l10n.closureCertNotOk)}')
      ..writeln('2. ${l10n.closurePillarWarehouse}: ${yn(pillars.warehouse, l10n.closureCertOk, l10n.closureCertNotOk)}')
      ..writeln('3. ${l10n.closurePillarLandedCost}: ${yn(pillars.landedCost, l10n.closureCertOk, l10n.closureCertNotOk)}');
    if (precheck != null) {
      text
        ..writeln('   - ${l10n.closureCertTotalCost}: ${precheck.actualLandedCostEgp.toStringAsFixed(2)} EGP')
        ..writeln('   - ${l10n.closureCertMarkup}: ${precheck.actualMarkupFactor != null ? "${precheck.actualMarkupFactor!.toStringAsFixed(3)}x" : "—"}');
    }
    text
      ..writeln('4. ${l10n.closurePillarDossier}: ${yn(pillars.dossier, l10n.closureCertOk, l10n.closureCertNotOk)}')
      ..writeln('5. ${l10n.closurePillarContainers}: ${yn(pillars.emptyContainers, l10n.closureCertOk, l10n.closureCertNotOk)}')
      ..writeln('6. ${l10n.closurePillarTasks}: ${yn(pillars.tasks, l10n.closureCertOk, l10n.closureCertNotOk)}')
      ..writeln(thin)
      ..writeln(l10n.closureCertNotesHeader)
      ..writeln(notes.isNotEmpty ? notes : l10n.closureCertNoNotes)
      ..writeln(rule)
      ..writeln('${l10n.closureCertStatusLine}: ${cert.status} (${cert.progressPercent.toStringAsFixed(0)}%)');

    await FileSaveHelper.exportAndSaveFile(
      context: context,
      bytes: utf8.encode(text.toString()),
      stageName: 'Closure Certificate',
      importFileNameOrCode: cert.importFileCode.isNotEmpty ? cert.importFileCode : defaultFileCode,
      extension: 'txt',
      customDialogTitle: l10n.closureCertSaveTitle,
      showNotification: true,
    );
  }
}
