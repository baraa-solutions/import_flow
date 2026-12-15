import 'package:flutter/material.dart';

import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/theme/app_theme.dart';
import 'package:frontend/core/widgets/buttons/app_button.dart';
import 'package:frontend/features/cargo_insurance/models/cargo_insurance_model.dart';
import 'package:frontend/features/cargo_insurance/services/cargo_insurance_export_service.dart';
import 'package:frontend/features/customs_clearance/widgets/customs_ui.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';

class CargoInsuranceToolbar extends StatelessWidget {
  final List<CargoInsuranceModel> filteredCertificates;
  final List<ImportFileModel> importFiles;
  final VoidCallback onAddNew;
  final VoidCallback? onScheduleDeferred;
  final VoidCallback onRefresh;

  const CargoInsuranceToolbar({
    super.key,
    required this.filteredCertificates,
    required this.importFiles,
    required this.onAddNew,
    this.onScheduleDeferred,
    required this.onRefresh,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;

    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
      child: Container(
        padding: const EdgeInsetsDirectional.all(10),
        decoration: AppTheme.toolbarDecorationOf(context),
        child: Wrap(
          spacing: 8,
          runSpacing: 8,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            CcUi.fit(AppButton(
              label: l.insuranceNewCertificateBtn,
              icon: Icons.add_moderator_rounded,
              size: AppButtonSize.small,
              onPressed: onAddNew,
            )),
            if (onScheduleDeferred != null)
              CcUi.fit(AppButton(
                key: const Key('toolbarDeferInsuranceBtn'),
                label: l.insuranceScheduleDeferredBtn,
                icon: Icons.schedule_send_rounded,
                variant: AppButtonVariant.secondary,
                size: AppButtonSize.small,
                onPressed: onScheduleDeferred,
              )),
            CcUi.fit(AppButton(
              label: l.insuranceRefreshRegistryBtn,
              icon: Icons.refresh_rounded,
              variant: AppButtonVariant.ghost,
              size: AppButtonSize.small,
              onPressed: onRefresh,
            )),
            CcUi.fit(AppButton(
              label: l.insuranceExportTsvBtn,
              icon: Icons.table_chart_outlined,
              variant: AppButtonVariant.ghost,
              size: AppButtonSize.small,
              onPressed: () => CargoInsuranceExportService.saveCertificatesTsvToFile(
                context,
                filteredCertificates,
                shipments: importFiles,
              ),
            )),
            CcUi.fit(AppButton(
              label: l.insuranceExportExcelBtn,
              icon: Icons.table_chart,
              variant: AppButtonVariant.success,
              size: AppButtonSize.small,
              onPressed: () => CargoInsuranceExportService.saveCertificatesCsvToFile(
                context,
                filteredCertificates,
                shipments: importFiles,
              ),
            )),
            CcUi.fit(AppButton(
              label: l.insurancePrintPdfBtn,
              icon: Icons.picture_as_pdf,
              variant: AppButtonVariant.danger,
              size: AppButtonSize.small,
              onPressed: () => CargoInsuranceExportService.printOrSaveCertificatesPdf(
                context,
                filteredCertificates,
                shipments: importFiles,
              ),
            )),
            CcUi.fit(AppButton(
              label: l.shipmentUpdateBtnSavePdf,
              icon: Icons.save_alt_rounded,
              variant: AppButtonVariant.secondary,
              size: AppButtonSize.small,
              onPressed: () => CargoInsuranceExportService.printOrSaveCertificatesPdf(
                context,
                filteredCertificates,
                shipments: importFiles,
                save: true,
              ),
            )),
            CcUi.fit(AppButton(
              label: l.insuranceCopyDossierBtn,
              icon: Icons.copy_all_rounded,
              variant: AppButtonVariant.secondary,
              size: AppButtonSize.small,
              onPressed: () => CargoInsuranceExportService.copyDossierToClipboard(
                context,
                filteredCertificates,
                shipments: importFiles,
              ),
            )),
          ],
        ),
      ),
    );
  }
}
