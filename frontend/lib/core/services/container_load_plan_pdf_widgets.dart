import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;

/// PDF layout components for Container Load Plan documents.
class ContainerLoadPlanPdfWidgets {
  static pw.Widget buildHeader({
    required String displayName,
    required bool isArabic,
  }) {
    return pw.Column(
      crossAxisAlignment: pw.CrossAxisAlignment.stretch,
      children: [
        pw.Container(
          padding: const pw.EdgeInsets.symmetric(horizontal: 14, vertical: 8),
          decoration: pw.BoxDecoration(
            color: PdfColor.fromHex('#1E293B'),
            borderRadius: const pw.BorderRadius.all(pw.Radius.circular(6)),
          ),
          child: pw.Row(
            mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
            children: [
              pw.Column(
                crossAxisAlignment: pw.CrossAxisAlignment.start,
                children: [
                  pw.Text(
                    isArabic
                        ? 'تقرير ومخطط رص الحاويات وتوزيع الشحنة (Container Loading Plan)'
                        : 'Container Load Planner & Stacking Plan Report',
                    style: pw.TextStyle(color: PdfColors.white, fontSize: 13, fontWeight: pw.FontWeight.bold),
                  ),
                  pw.SizedBox(height: 2),
                  pw.Text(
                    'Sorour Logistics ERP — 3D Container Load Simulation',
                    style: const pw.TextStyle(color: PdfColors.grey400, fontSize: 8.5),
                  ),
                ],
              ),
              pw.Text(
                displayName,
                style: pw.TextStyle(color: PdfColor.fromHex('#38BDF8'), fontSize: 11, fontWeight: pw.FontWeight.bold),
              ),
            ],
          ),
        ),
        pw.SizedBox(height: 8),
      ],
    );
  }

  static pw.Widget buildFooter(pw.Context ctx, bool isArabic) {
    return pw.Container(
      padding: const pw.EdgeInsets.only(top: 6),
      decoration: const pw.BoxDecoration(
        border: pw.Border(top: pw.BorderSide(color: PdfColors.grey300, width: 0.5)),
      ),
      child: pw.Row(
        mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
        children: [
          pw.Text(
            '${isArabic ? "تاريخ الإصدار: " : "Generated: "}${DateTime.now().toString().substring(0, 19)}',
            style: const pw.TextStyle(fontSize: 8, color: PdfColors.grey600),
          ),
          pw.Text(
            '${isArabic ? "صفحة " : "Page "}${ctx.pageNumber} ${isArabic ? "من " : "of "}${ctx.pagesCount}',
            style: const pw.TextStyle(fontSize: 8, color: PdfColors.grey600),
          ),
        ],
      ),
    );
  }

  static pw.Widget buildPdfCell(String text, {bool isHeader = false}) {
    return pw.Container(
      padding: const pw.EdgeInsets.symmetric(horizontal: 6, vertical: 4),
      color: isHeader ? PdfColor.fromHex('#F1F5F9') : PdfColors.white,
      child: pw.Text(
        text,
        style: pw.TextStyle(
          fontSize: 8.5,
          fontWeight: isHeader ? pw.FontWeight.bold : pw.FontWeight.normal,
          color: isHeader ? PdfColor.fromHex('#1E293B') : PdfColors.grey800,
        ),
      ),
    );
  }
}
