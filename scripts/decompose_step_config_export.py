with open('frontend/lib/features/lifecycle_board/services/step_config_export_service.dart', 'r', encoding='utf-8') as f:
    lines = f.readlines()

new_lines = []
for line in lines[:251]:
    if 'package:pdf/' in line or 'package:printing/' in line:
        continue
    new_lines.append(line)

new_lines.insert(1, "import 'step_config_pdf_builder.dart';\n")

new_lines.append("""  /// Prints or saves a vector A4 PDF using Cairo font with official layout
  static Future<void> printOrSavePdf(
      BuildContext context, List<StepConfigModel> configs,
      {required bool isArabic}) async {
    await StepConfigPdfBuilder.printOrSavePdf(context, configs, isArabic: isArabic);
  }
}
""")

with open('frontend/lib/features/lifecycle_board/services/step_config_export_service.dart', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)

print('Updated step_config_export_service.dart, total lines:', len(new_lines))
