with open('frontend/lib/features/lifecycle_board/services/lifecycle_radar_export_service.dart', 'r', encoding='utf-8') as f:
    lines = f.readlines()

pdf_start = None
for i, line in enumerate(lines):
    if 'static Future<void> printOrSaveRadarPdf' in line:
        pdf_start = i
        break

print('pdf_start in radar:', pdf_start)

# Create lifecycle_radar_pdf_builder.dart
pdf_content = """import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/services/display_name_resolver.dart';
import '../../../core/utils/bidi_text.dart';
import '../../import_files/models/import_file_model.dart';
import '../models/lifecycle_board_model.dart';

/// Dedicated PDF Builder for Live Logistics Tracking Radar.
class LifecycleRadarPdfBuilder {
""" + "".join(lines[pdf_start:])

with open('frontend/lib/features/lifecycle_board/services/lifecycle_radar_pdf_builder.dart', 'w', encoding='utf-8') as f:
    f.write(pdf_content)

# Update lifecycle_radar_export_service.dart
radar_service_lines = lines[:pdf_start]
# Remove pdf and printing imports
filtered_service_lines = []
for line in radar_service_lines:
    if 'package:pdf/' in line or 'package:printing/' in line:
        continue
    filtered_service_lines.append(line)

filtered_service_lines.insert(1, "import 'lifecycle_radar_pdf_builder.dart';\n")

filtered_service_lines.append("""  /// Generates vector A4 landscape Cairo PDF for Live Logistics Tracking Radar.
  static Future<void> printOrSaveRadarPdf({
    required BuildContext context,
    required List<LiveLogisticsTrackingItemModel> items,
    List<ImportFileModel>? allImportFiles,
  }) async {
    await LifecycleRadarPdfBuilder.printOrSaveRadarPdf(
      context: context,
      items: items,
      allImportFiles: allImportFiles,
    );
  }
}
""")

with open('frontend/lib/features/lifecycle_board/services/lifecycle_radar_export_service.dart', 'w', encoding='utf-8') as f:
    f.writelines(filtered_service_lines)

print('Updated lifecycle_radar_export_service.dart')
