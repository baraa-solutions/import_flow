# 1. Update lifecycle_board_pdf_builder.dart
with open('frontend/lib/features/lifecycle_board/services/lifecycle_board_pdf_builder.dart', 'r', encoding='utf-8') as f:
    content = f.read()

# remove unused bidi import
content = content.replace("import '../../../core/utils/bidi_text.dart';\n", "")

cell_helpers = """
  static pw.Widget _pdfHeaderCell(String text) {
    return pw.Padding(
      padding: const pw.EdgeInsets.symmetric(horizontal: 4, vertical: 5),
      child: pw.Text(
        text,
        style: pw.TextStyle(fontSize: 8, fontWeight: pw.FontWeight.bold, color: PdfColor.fromHex('#2C3E50')),
        textAlign: pw.TextAlign.center,
      ),
    );
  }

  static pw.Widget _pdfDataCell(String text, {bool isBold = false, bool isAlert = false}) {
    return pw.Padding(
      padding: const pw.EdgeInsets.symmetric(horizontal: 4, vertical: 4),
      child: pw.Text(
        text,
        style: pw.TextStyle(
          fontSize: 7.5,
          fontWeight: isBold ? pw.FontWeight.bold : pw.FontWeight.normal,
          color: isAlert ? PdfColor.fromHex('#C0392B') : PdfColor.fromHex('#2C3E50'),
        ),
      ),
    );
  }
}
"""
content = content.rstrip()
if content.endswith('}'):
    content = content[:-1] + cell_helpers

with open('frontend/lib/features/lifecycle_board/services/lifecycle_board_pdf_builder.dart', 'w', encoding='utf-8') as f:
    f.write(content)

# 2. Update lifecycle_radar_pdf_builder.dart: remove unused bidi import
with open('frontend/lib/features/lifecycle_board/services/lifecycle_radar_pdf_builder.dart', 'r', encoding='utf-8') as f:
    radar_content = f.read()
radar_content = radar_content.replace("import '../../../core/utils/bidi_text.dart';\n", "")
with open('frontend/lib/features/lifecycle_board/services/lifecycle_radar_pdf_builder.dart', 'w', encoding='utf-8') as f:
    f.write(radar_content)

# 3. Update lifecycle_board_export_service.dart: add bidi import
with open('frontend/lib/features/lifecycle_board/services/lifecycle_board_export_service.dart', 'r', encoding='utf-8') as f:
    export_content = f.read()
if 'bidi_text.dart' not in export_content:
    export_content = "import '../../../core/utils/bidi_text.dart';\n" + export_content
with open('frontend/lib/features/lifecycle_board/services/lifecycle_board_export_service.dart', 'w', encoding='utf-8') as f:
    f.write(export_content)

print("Applied fixes!")
