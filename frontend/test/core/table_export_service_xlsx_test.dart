import 'dart:convert';

import 'package:archive/archive.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/services/table_export_service.dart';
import 'package:frontend/core/services/xlsx_workbook_builder.dart';

void main() {
  group('TableExportService.buildXlsxBytes (G-37 Native XLSX)', () {
    test('produces valid OpenXML ZIP archive with required OOXML parts', () {
      final bytes = TableExportService.buildXlsxBytes(
        ['كود الصنف', 'الوصف', 'الكمية', 'السعر'],
        [
          ['ITM-001', 'سبائك ألومنيوم 6063', 100, 2350.5],
          ['ITM-002', 'صمام أمان & ضغط <عالي>', 5, 19.25],
        ],
        sheetName: 'كتالوج الأصناف',
        rightToLeft: true,
      );

      // Valid ZIP header "PK"
      expect(bytes.length, greaterThan(100));
      expect(bytes[0], 0x50);
      expect(bytes[1], 0x4B);

      final archive = ZipDecoder().decodeBytes(bytes);
      final fileNames = archive.files.map((f) => f.name).toSet();

      expect(fileNames, containsAll([
        '[Content_Types].xml',
        '_rels/.rels',
        'xl/_rels/workbook.xml.rels',
        'xl/workbook.xml',
        'xl/styles.xml',
        'xl/sharedStrings.xml',
        'xl/worksheets/sheet1.xml',
      ]));

      // Verify Arabic UTF-8 encoding & XML escaping in sharedStrings.xml
      final sharedStringsXml = utf8.decode(archive.findFile('xl/sharedStrings.xml')!.content);
      expect(sharedStringsXml, contains('كود الصنف'));
      expect(sharedStringsXml, contains('الوصف'));
      expect(sharedStringsXml, contains('الكمية'));
      expect(sharedStringsXml, contains('السعر'));
      expect(sharedStringsXml, contains('ITM-001'));
      expect(sharedStringsXml, contains('سبائك ألومنيوم 6063'));
      expect(sharedStringsXml, contains('ITM-002'));
      expect(sharedStringsXml, contains('صمام أمان &amp; ضغط &lt;عالي&gt;'));

      final sheetXml = utf8.decode(archive.findFile('xl/worksheets/sheet1.xml')!.content);

      // RTL sheetView set
      expect(sheetXml, contains('rightToLeft="1"'));

      // Numeric cells encoded with t="n"
      expect(sheetXml, contains('t="n"><v>100</v>'));
      expect(sheetXml, contains('t="n"><v>2350.5</v>'));
      expect(sheetXml, contains('t="n"><v>5</v>'));
      expect(sheetXml, contains('t="n"><v>19.25</v>'));
    });

    test('strips bidi isolate characters and handles LTR mode cleanly', () {
      final bytes = TableExportService.buildXlsxBytes(
        ['Code', 'Description'],
        [
          ['\u2066ITM-01\u2069', '\u2067صنف\u2069'],
        ],
        sheetName: 'Items',
        rightToLeft: false,
      );

      final archive = ZipDecoder().decodeBytes(bytes);
      final sharedStringsXml = utf8.decode(archive.findFile('xl/sharedStrings.xml')!.content);
      expect(sharedStringsXml, isNot(contains('\u2066')));
      expect(sharedStringsXml, isNot(contains('\u2067')));
      expect(sharedStringsXml, isNot(contains('\u2069')));
      expect(sharedStringsXml, contains('ITM-01'));
      expect(sharedStringsXml, contains('صنف'));

      final sheetXml = utf8.decode(archive.findFile('xl/worksheets/sheet1.xml')!.content);
      expect(sheetXml, isNot(contains('rightToLeft="1"')));
    });

    test('handles empty rows and empty headers gracefully without invalid XML', () {
      final emptyRowsBytes = TableExportService.buildXlsxBytes(
        ['Item Code', 'Description'],
        const [],
        sheetName: 'Empty_Rows',
      );
      final emptyRowsArchive = ZipDecoder().decodeBytes(emptyRowsBytes);
      final sheet1 = utf8.decode(emptyRowsArchive.findFile('xl/worksheets/sheet1.xml')!.content);
      expect(RegExp(r'<row\b').allMatches(sheet1).length, 1);

      final completelyEmptyBytes = TableExportService.buildXlsxBytes(
        const [],
        const [],
        sheetName: 'Empty_All',
      );
      final emptyAllArchive = ZipDecoder().decodeBytes(completelyEmptyBytes);
      final sheetEmpty = utf8.decode(emptyAllArchive.findFile('xl/worksheets/sheet1.xml')!.content);
      expect(sheetEmpty, isNot(contains('<cols>')));
      expect(sheetEmpty, contains('<sheetData></sheetData>'));
    });

    test('includes additionalSections and sanitizes sheet names', () {
      final bytes = TableExportService.buildXlsxBytes(
        ['Col A', 'Col B'],
        [
          ['Val 1', true],
        ],
        additionalSections: const [
          TableExportSection(
            title: 'Summary Totals',
            headers: ['Metric', 'Value'],
            rows: [
              ['Total Count', 1],
            ],
          ),
        ],
        sheetName: 'Bad/Name\\With:Invalid*Chars?[1234567890]',
      );

      final archive = ZipDecoder().decodeBytes(bytes);
      final workbookXml = utf8.decode(archive.findFile('xl/workbook.xml')!.content);
      final match = RegExp(r'<sheet name="([^"]+)"').firstMatch(workbookXml);
      expect(match, isNotNull);
      final sheetNameAttr = match!.group(1)!;
      expect(sheetNameAttr.length, lessThanOrEqualTo(31));
      expect(RegExp(r'[\\/?*\[\]:]').hasMatch(sheetNameAttr), isFalse);

      final sharedStringsXml = utf8.decode(archive.findFile('xl/sharedStrings.xml')!.content);
      expect(sharedStringsXml, contains('Summary Totals'));
      expect(sharedStringsXml, contains('Total Count'));
    });

    test('columnLetter converts 1-based indices accurately beyond Z', () {
      expect(XlsxWorkbookBuilder.columnLetter(1), 'A');
      expect(XlsxWorkbookBuilder.columnLetter(26), 'Z');
      expect(XlsxWorkbookBuilder.columnLetter(27), 'AA');
      expect(XlsxWorkbookBuilder.columnLetter(28), 'AB');
    });
  });
}
