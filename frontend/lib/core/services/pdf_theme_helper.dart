import 'dart:io' as io;
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';

/// Resolves an Arabic-capable PDF theme with offline Windows/Helvetica fallback.
Future<pw.ThemeData> resolveArabicPdfTheme({pw.ThemeData? themeOverride}) async {
  if (themeOverride != null) return themeOverride;
  try {
    final arabicFont = await PdfGoogleFonts.cairoRegular();
    final arabicBoldFont = await PdfGoogleFonts.cairoBold();
    return pw.ThemeData.withFont(base: arabicFont, bold: arabicBoldFont);
  } catch (_) {
    try {
      final arabicFont = await PdfGoogleFonts.amiriRegular();
      final arabicBoldFont = await PdfGoogleFonts.amiriBold();
      return pw.ThemeData.withFont(base: arabicFont, bold: arabicBoldFont);
    } catch (_) {
      for (final pair in [
        (r'C:\Windows\Fonts\tahoma.ttf', r'C:\Windows\Fonts\tahomabd.ttf'),
        (r'C:\Windows\Fonts\arial.ttf', r'C:\Windows\Fonts\arialbd.ttf'),
      ]) {
        final regFile = io.File(pair.$1);
        if (regFile.existsSync()) {
          final regBytes = regFile.readAsBytesSync().buffer.asByteData();
          final boldFile = io.File(pair.$2);
          final boldBytes = boldFile.existsSync()
              ? boldFile.readAsBytesSync().buffer.asByteData()
              : regBytes;
          return pw.ThemeData.withFont(
            base: pw.Font.ttf(regBytes),
            bold: pw.Font.ttf(boldBytes),
          );
        }
      }
      return pw.ThemeData.withFont(
        base: pw.Font.helvetica(),
        bold: pw.Font.helveticaBold(),
      );
    }
  }
}
