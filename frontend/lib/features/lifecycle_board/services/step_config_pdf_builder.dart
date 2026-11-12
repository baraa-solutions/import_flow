import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';

import '../../../core/localization/app_localizations.dart';
import '../models/step_config_model.dart';

/// PDF builder for Step Configuration Dossier (Screen 67)
class StepConfigPdfBuilder {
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

  /// Prints or saves a vector A4 PDF using Cairo font with official layout
  static Future<void> printOrSavePdf(
      BuildContext context, List<StepConfigModel> configs,
      {required bool isArabic}) async {
    final l = context.l10n;
    final pdf = pw.Document();

    final cairoRegular = await PdfGoogleFonts.cairoRegular();
    final cairoBold = await PdfGoogleFonts.cairoBold();

    final totalCount = configs.length;
    final blockedCount = configs.where((c) => c.isBlocked).length;
    final singleCount = configs.where((c) => c.isSingleApproval).length;
    final dualCount = configs.where((c) => c.isDualApproval).length;
    final pendingCount =
        configs.where((c) => c.supportsPendingReference).length;

    pdf.addPage(
      pw.MultiPage(
        pageFormat: PdfPageFormat.a4.landscape,
        theme: pw.ThemeData.withFont(base: cairoRegular, bold: cairoBold),
        textDirection:
            isArabic ? pw.TextDirection.rtl : pw.TextDirection.ltr,
        margin: const pw.EdgeInsets.all(24),
        build: (pw.Context ctx) => [
          // Header
          pw.Row(
            mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
            children: [
              pw.Column(
                crossAxisAlignment: pw.CrossAxisAlignment.start,
                children: [
                  pw.Text(
                    l.stepConfigPdfTitle,
                    style: pw.TextStyle(
                        fontSize: 16,
                        fontWeight: pw.FontWeight.bold,
                        color: PdfColors.blueGrey900),
                  ),
                  pw.SizedBox(height: 3),
                  pw.Text(
                    l.stepConfigPdfSubtitle,
                    style: const pw.TextStyle(
                        fontSize: 10, color: PdfColors.blueGrey600),
                  ),
                ],
              ),
              pw.Container(
                padding: const pw.EdgeInsets.symmetric(
                    horizontal: 10, vertical: 5),
                decoration: pw.BoxDecoration(
                  color: PdfColors.blueGrey50,
                  borderRadius: pw.BorderRadius.circular(6),
                  border: pw.Border.all(color: PdfColors.blueGrey200),
                ),
                child: pw.Text(
                  'ImportFlow ERP — Section 10',
                  style: pw.TextStyle(
                      fontSize: 10,
                      fontWeight: pw.FontWeight.bold,
                      color: PdfColors.blueGrey800),
                ),
              ),
            ],
          ),
          pw.SizedBox(height: 12),

          // KPI Summary Cards
          pw.Row(
            children: [
              _buildPdfKpiCard(
                label: l.stepConfigPhaseAll,
                value: '$totalCount',
                bgColor: PdfColors.blueGrey50,
                textColor: PdfColors.blueGrey800,
              ),
              pw.SizedBox(width: 8),
              _buildPdfKpiCard(
                label: l.stepConfigPolicyBlocked,
                value: '$blockedCount',
                bgColor: PdfColors.red50,
                textColor: PdfColors.red800,
              ),
              pw.SizedBox(width: 8),
              _buildPdfKpiCard(
                label: l.stepConfigPolicySingleApproval,
                value: '$singleCount',
                bgColor: PdfColors.orange50,
                textColor: PdfColors.orange800,
              ),
              pw.SizedBox(width: 8),
              _buildPdfKpiCard(
                label: l.stepConfigPolicyDualApproval,
                value: '$dualCount',
                bgColor: PdfColors.purple50,
                textColor: PdfColors.purple800,
              ),
              pw.SizedBox(width: 8),
              _buildPdfKpiCard(
                label: l.stepConfigPendingRefAllowed,
                value: '$pendingCount',
                bgColor: PdfColors.green50,
                textColor: PdfColors.green800,
              ),
            ],
          ),
          pw.SizedBox(height: 14),

          // Steps Configuration Table
          pw.TableHelper.fromTextArray(
            headers: [
              '#',
              l.stepConfigColPhaseCode,
              l.stepConfigColStepName,
              l.stepConfigColSkipPolicy,
              l.stepConfigColApproverRoles,
              l.stepConfigColPendingRef,
              l.stepConfigColReasonCategories,
              l.stepConfigColLastModified,
            ],
            data: List<List<dynamic>>.generate(configs.length, (idx) {
              final c = configs[idx];
              return [
                '${idx + 1}',
                'P${c.phaseId}-${c.stepCode}',
                _localizedStepName(c, isArabic),
                _localizedPolicy(c.skipPolicy, l),
                c.approverRoles.join(', '),
                _localizedPendingRef(c.supportsPendingReference, l),
                '${c.reasonCategories.length}',
                c.lastModifiedBy ?? '-',
              ];
            }),
            headerStyle: pw.TextStyle(
                fontSize: 9,
                fontWeight: pw.FontWeight.bold,
                color: PdfColors.white),
            headerDecoration:
                const pw.BoxDecoration(color: PdfColor.fromInt(0xFF2C3E50)),
            cellStyle: const pw.TextStyle(fontSize: 8.5),
            cellAlignment: pw.Alignment.center,
            cellAlignments: {
              0: pw.Alignment.center,
              1: pw.Alignment.center,
              2: isArabic ? pw.Alignment.centerRight : pw.Alignment.centerLeft,
              3: pw.Alignment.center,
              4: pw.Alignment.center,
              5: pw.Alignment.center,
              6: pw.Alignment.center,
              7: pw.Alignment.center,
            },
            oddRowDecoration:
                const pw.BoxDecoration(color: PdfColors.grey50),
            border: pw.TableBorder.all(color: PdfColors.grey300, width: 0.5),
          ),
          pw.SizedBox(height: 14),

          // Footer
          pw.Row(
            mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
            children: [
              pw.Text(
                '${l.stepConfigDossierFooter} — ${DateTime.now().toIso8601String().substring(0, 10)}',
                style: const pw.TextStyle(
                    fontSize: 8, color: PdfColors.blueGrey400),
              ),
              pw.Text(
                'ImportFlow ERP System',
                style: const pw.TextStyle(
                    fontSize: 8, color: PdfColors.blueGrey400),
              ),
            ],
          ),
        ],
      ),
    );

    await Printing.layoutPdf(
      onLayout: (format) async => pdf.save(),
      name:
          'step_configs_${DateTime.now().millisecondsSinceEpoch}.pdf',
    );
  }

  static pw.Widget _buildPdfKpiCard({
    required String label,
    required String value,
    required PdfColor bgColor,
    required PdfColor textColor,
  }) {
    return pw.Expanded(
      child: pw.Container(
        padding: const pw.EdgeInsets.symmetric(horizontal: 10, vertical: 8),
        decoration: pw.BoxDecoration(
          color: bgColor,
          borderRadius: pw.BorderRadius.circular(6),
          border: pw.Border.all(color: textColor.shade(0.3)),
        ),
        child: pw.Column(
          crossAxisAlignment: pw.CrossAxisAlignment.start,
          children: [
            pw.Text(
              label,
              style: pw.TextStyle(
                  fontSize: 8.5,
                  fontWeight: pw.FontWeight.bold,
                  color: textColor),
            ),
            pw.SizedBox(height: 2),
            pw.Text(
              value,
              style: pw.TextStyle(
                  fontSize: 14,
                  fontWeight: pw.FontWeight.bold,
                  color: textColor),
            ),
          ],
        ),
      ),
    );
  }
}
