import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;

/// Shared strict formatting and PDF/CSV helpers for export delegates.
///
/// Unknown or unparseable numeric values MUST stay unknown (`'—'` / `null`),
/// never fabricated as `0`, `1.0`, or `'100'`.
class ExportDelegateHelpers {
  static const String unknownValue = '—';

  /// Escapes a single CSV cell according to RFC 4180 without adding any BOM.
  static String csvCell(dynamic value) {
    final text = (value ?? '').toString().replaceAll('"', '""');
    return '"$text"';
  }

  /// Formats a list of values as a single RFC 4180 CSV line.
  static String csvRow(List<dynamic> values) => values.map(csvCell).join(',');

  /// Parses a nullable ratio (e.g. `0.5`) or returns `null` when missing/invalid.
  static double? tryParseNumber(dynamic raw) {
    if (raw == null) return null;
    if (raw is num) return raw.isFinite ? raw.toDouble() : null;
    final text = raw.toString().trim();
    if (text.isEmpty || text == '-' || text == unknownValue) return null;
    final parsed = double.tryParse(text);
    return (parsed != null && parsed.isFinite) ? parsed : null;
  }

  /// Formats a fractional percentage (`0.5` -> `'50%'`), or `'—'` when unknown.
  static String formatReductionPercent(dynamic raw) {
    final parsed = tryParseNumber(raw);
    if (parsed == null) return unknownValue;
    return '${(parsed * 100).toStringAsFixed(0)}%';
  }

  /// Formats a numeric value with [decimals] places, or `'—'` when missing.
  static String formatNumberOrDash(
    dynamic raw, {
    int decimals = 0,
    String? unit,
  }) {
    final parsed = tryParseNumber(raw);
    if (parsed == null) return unknownValue;
    final formatted = parsed.toStringAsFixed(decimals);
    return unit == null ? formatted : '$formatted $unit';
  }

  static pw.Widget pdfHeaderCell(String text, bool isAr, {double fontSize = 8}) {
    return pw.Container(
      padding: const pw.EdgeInsets.symmetric(horizontal: 5, vertical: 4),
      alignment: isAr ? pw.Alignment.centerRight : pw.Alignment.centerLeft,
      child: pw.Text(
        text,
        style: pw.TextStyle(
          color: PdfColors.white,
          fontWeight: pw.FontWeight.bold,
          fontSize: fontSize,
        ),
      ),
    );
  }

  static pw.Widget pdfDataCell(
    String text,
    bool isAr, {
    PdfColor? color,
    double fontSize = 7.5,
  }) {
    return pw.Container(
      padding: const pw.EdgeInsets.symmetric(horizontal: 5, vertical: 4),
      alignment: isAr ? pw.Alignment.centerRight : pw.Alignment.centerLeft,
      child: pw.Text(
        text,
        style: pw.TextStyle(fontSize: fontSize, color: color ?? PdfColors.black),
      ),
    );
  }
}
