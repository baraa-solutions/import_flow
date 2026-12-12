import 'dart:convert';
import 'dart:math' as math;

import 'package:archive/archive.dart';

import '../utils/bidi_text.dart';

/// Additional section block rendered below the main table in an XLSX sheet.
class XlsxWorkbookSection {
  final String title;
  final List<String> headers;
  final List<List<dynamic>> rows;

  const XlsxWorkbookSection({
    required this.title,
    required this.headers,
    required this.rows,
  });
}

/// Pure-Dart OOXML (.xlsx) workbook builder with UTF-8 Arabic, RTL, and styling support.
class XlsxWorkbookBuilder {
  static final RegExp _invalidXmlChars = RegExp(r'[\x00-\x08\x0B\x0C\x0E-\x1F]');
  static final RegExp _invalidSheetChars = RegExp(r'[\\/?*\[\]:]');

  /// Sanitizes a worksheet name to comply with Excel's 31-char and character limits.
  static String sanitizeSheetName(String raw) {
    var cleaned = stripBidiIsolates(raw).replaceAll(_invalidSheetChars, '-').trim();
    while (cleaned.startsWith("'")) {
      cleaned = cleaned.substring(1).trim();
    }
    while (cleaned.endsWith("'")) {
      cleaned = cleaned.substring(0, cleaned.length - 1).trim();
    }
    if (cleaned.isEmpty) {
      return 'Data';
    }
    if (cleaned.length > 31) {
      cleaned = cleaned.substring(0, 31).trim();
    }
    return cleaned.isEmpty ? 'Data' : cleaned;
  }

  /// Cleans a cell string value by stripping bidi isolates and invalid XML 1.0 control chars.
  static String cleanText(dynamic value) {
    if (value == null) return '';
    return stripBidiIsolates(value.toString())
        .replaceAll('\r', '')
        .replaceAll(_invalidXmlChars, '')
        .trim();
  }

  static String _escapeXml(String value) {
    return value
        .replaceAll('&', '&amp;')
        .replaceAll('<', '&lt;')
        .replaceAll('>', '&gt;')
        .replaceAll('"', '&quot;')
        .replaceAll("'", '&apos;');
  }

  /// Converts a 1-based column index to an Excel column reference (1 -> A, 27 -> AA).
  static String columnLetter(int colIndex) {
    var n = colIndex;
    final buffer = StringBuffer();
    while (n > 0) {
      final rem = (n - 1) % 26;
      buffer.writeCharCode(65 + rem);
      n = (n - 1) ~/ 26;
    }
    return buffer.toString().split('').reversed.join();
  }

  /// Builds valid `.xlsx` OpenXML bytes from [headers], [rows], and optional [additionalSections].
  static List<int> build({
    required List<String> headers,
    required List<List<dynamic>> rows,
    List<XlsxWorkbookSection>? additionalSections,
    String sheetName = 'Data',
    bool rightToLeft = true,
  }) {
    final safeSheetName = sanitizeSheetName(sheetName);
    final sharedStrings = <String>[];
    final sharedStringIndex = <String, int>{};

    int internString(String value) {
      final existing = sharedStringIndex[value];
      if (existing != null) return existing;
      final idx = sharedStrings.length;
      sharedStrings.add(value);
      sharedStringIndex[value] = idx;
      return idx;
    }

    final colMaxWidths = <int, int>{};
    void trackWidth(int col1Based, String text) {
      final len = text.length;
      final current = colMaxWidths[col1Based] ?? 0;
      if (len > current) {
        colMaxWidths[col1Based] = len;
      }
    }

    final sheetRowsXml = StringBuffer();
    var currentRow = 1;

    void appendStyledRow(List<dynamic> cells, {required int styleIndex, bool isHeader = false}) {
      if (cells.isEmpty) {
        sheetRowsXml.write('<row r="$currentRow"/>');
        currentRow++;
        return;
      }
      sheetRowsXml.write('<row r="$currentRow"');
      if (isHeader) {
        sheetRowsXml.write(' ht="24" customHeight="1"');
      }
      sheetRowsXml.write('>');

      for (var c = 0; c < cells.length; c++) {
        final colNum = c + 1;
        final cellRef = '${columnLetter(colNum)}$currentRow';
        final raw = cells[c];

        if (raw == null) {
          sheetRowsXml.write('<c r="$cellRef" s="$styleIndex"/>');
          continue;
        }

        if (!isHeader && raw is num && raw.isFinite) {
          final numStr = raw.toString();
          trackWidth(colNum, numStr);
          sheetRowsXml.write('<c r="$cellRef" s="$styleIndex" t="n"><v>$numStr</v></c>');
        } else if (!isHeader && raw is bool) {
          trackWidth(colNum, raw ? 'TRUE' : 'FALSE');
          sheetRowsXml.write('<c r="$cellRef" s="$styleIndex" t="b"><v>${raw ? 1 : 0}</v></c>');
        } else {
          final text = cleanText(raw);
          trackWidth(colNum, text);
          if (text.isEmpty) {
            sheetRowsXml.write('<c r="$cellRef" s="$styleIndex"/>');
          } else {
            final idx = internString(text);
            sheetRowsXml.write('<c r="$cellRef" s="$styleIndex" t="s"><v>$idx</v></c>');
          }
        }
      }

      sheetRowsXml.write('</row>');
      currentRow++;
    }

    // Main table header (style 1)
    if (headers.isNotEmpty) {
      appendStyledRow(headers, styleIndex: 1, isHeader: true);
    }

    // Main table rows (styles 2 = even, 3 = odd)
    for (var i = 0; i < rows.length; i++) {
      appendStyledRow(rows[i], styleIndex: i.isOdd ? 3 : 2);
    }

    // Additional sections
    if (additionalSections != null && additionalSections.isNotEmpty) {
      for (final section in additionalSections) {
        // Blank separator row
        sheetRowsXml.write('<row r="$currentRow"/>');
        currentRow++;

        // Section title row (style 4)
        appendStyledRow([section.title], styleIndex: 4, isHeader: true);

        if (section.headers.isNotEmpty) {
          appendStyledRow(section.headers, styleIndex: 1, isHeader: true);
        }
        for (var i = 0; i < section.rows.length; i++) {
          appendStyledRow(section.rows[i], styleIndex: i.isOdd ? 3 : 2);
        }
      }
    }

    final maxCols = colMaxWidths.keys.isEmpty ? headers.length : colMaxWidths.keys.reduce(math.max);
    final colsXml = StringBuffer();
    if (maxCols > 0) {
      colsXml.write('<cols>');
      for (var c = 1; c <= maxCols; c++) {
        final contentLen = colMaxWidths[c] ?? 10;
        final width = math.min(math.max(contentLen + 5, 12), 48).toDouble();
        colsXml.write('<col min="$c" max="$c" width="$width" customWidth="1"/>');
      }
      colsXml.write('</cols>');
    }

    final sheetViewAttrs = rightToLeft ? 'workbookViewId="0" rightToLeft="1"' : 'workbookViewId="0"';
    final sheetXml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<sheetViews><sheetView $sheetViewAttrs/></sheetViews>'
        '${colsXml.toString()}'
        '<sheetData>${sheetRowsXml.toString()}</sheetData>'
        '</worksheet>';

    final sharedStringsBuf = StringBuffer()
      ..write('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>')
      ..write('<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
          'count="${sharedStrings.length}" uniqueCount="${sharedStrings.length}">');
    for (final s in sharedStrings) {
      sharedStringsBuf.write('<si><t xml:space="preserve">${_escapeXml(s)}</t></si>');
    }
    sharedStringsBuf.write('</sst>');

    final workbookXml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="${_escapeXml(safeSheetName)}" sheetId="1" r:id="rId1"/></sheets>'
        '</workbook>';

    const contentTypesXml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        '<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>'
        '</Types>';

    const rootRelsXml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        '</Relationships>';

    const workbookRelsXml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" Target="sharedStrings.xml"/>'
        '</Relationships>';

    const stylesXml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="3">'
        '<font><sz val="11"/><color rgb="FF0F172A"/><name val="Cairo"/></font>'
        '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Cairo"/></font>'
        '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Cairo"/></font>'
        '</fonts>'
        '<fills count="5">'
        '<fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FF0F386A"/></patternFill></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FFF8FAFC"/></patternFill></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FF2C3E50"/></patternFill></fill>'
        '</fills>'
        '<borders count="2">'
        '<border><left/><right/><top/><bottom/><diagonal/></border>'
        '<border>'
        '<left style="thin"><color rgb="FFCBD5E1"/></left>'
        '<right style="thin"><color rgb="FFCBD5E1"/></right>'
        '<top style="thin"><color rgb="FFCBD5E1"/></top>'
        '<bottom style="thin"><color rgb="FFCBD5E1"/></bottom>'
        '<diagonal/></border>'
        '</borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="5">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>'
        '<xf numFmtId="0" fontId="0" fillId="3" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>'
        '<xf numFmtId="0" fontId="2" fillId="4" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>'
        '</cellXfs>'
        '</styleSheet>';

    final archive = Archive()
      ..addFile(ArchiveFile.bytes('[Content_Types].xml', utf8.encode(contentTypesXml)))
      ..addFile(ArchiveFile.bytes('_rels/.rels', utf8.encode(rootRelsXml)))
      ..addFile(ArchiveFile.bytes('xl/_rels/workbook.xml.rels', utf8.encode(workbookRelsXml)))
      ..addFile(ArchiveFile.bytes('xl/workbook.xml', utf8.encode(workbookXml)))
      ..addFile(ArchiveFile.bytes('xl/styles.xml', utf8.encode(stylesXml)))
      ..addFile(ArchiveFile.bytes('xl/sharedStrings.xml', utf8.encode(sharedStringsBuf.toString())))
      ..addFile(ArchiveFile.bytes('xl/worksheets/sheet1.xml', utf8.encode(sheetXml)));

    return ZipEncoder().encodeBytes(archive);
  }
}
