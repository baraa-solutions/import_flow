import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../customs_tariff/models/customs_tariff_model.dart';
import '../../import_files/models/import_file_model.dart';
import '../services/customs_declaration46_calculator.dart';
import 'customs_declaration46/declaration46_actions_bar.dart';
import 'customs_declaration46/declaration46_attributes_card.dart';
import 'customs_declaration46/declaration46_exemption_card.dart';
import 'customs_declaration46/declaration46_form_controllers.dart';
import 'customs_declaration46/declaration46_header_card.dart';
import 'customs_declaration46/declaration46_regulatory_card.dart';
import 'customs_declaration46/declaration46_variance_reason_card.dart';
import 'form46_figures_panel.dart';
import 'form46_three_column_panel.dart';
import 'form46_variance_bar.dart';
import 'idoc_ui_b.dart';

/// Upper import file header, declaration attributes, and missing-figures banner.
class Declaration46HeaderAndAttributes extends StatelessWidget {
  const Declaration46HeaderAndAttributes({
    super.key,
    required this.controllers,
    required this.selectedImportFileId,
    required this.importFiles,
    required this.selectedOffice,
    required this.selectedChannel,
    required this.figuresMissing,
    required this.maxWidth,
    required this.onImportFileSelected,
    required this.onOpenSearchAndClone,
    required this.onOfficeChanged,
    required this.onChannelChanged,
    required this.onSelectDate,
  });

  final Declaration46FormControllers controllers;
  final int? selectedImportFileId;
  final List<ImportFileModel> importFiles;
  final String? selectedOffice;
  final String? selectedChannel;
  final List<String> figuresMissing;
  final double maxWidth;
  final ValueChanged<int?> onImportFileSelected;
  final VoidCallback onOpenSearchAndClone;
  final ValueChanged<String?> onOfficeChanged;
  final ValueChanged<String?> onChannelChanged;
  final VoidCallback onSelectDate;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Declaration46HeaderCard(
          selectedImportFileId: selectedImportFileId,
          importFiles: importFiles,
          onImportFileSelected: onImportFileSelected,
          onOpenSearchAndClone: onOpenSearchAndClone,
        ),
        const SizedBox(height: 20),
        Declaration46AttributesCard(
          declaration46NoCtrl: controllers.declaration46NoCtrl,
          submissionDateCtrl: controllers.submissionDateCtrl,
          acidNumberCtrl: controllers.acidNumberCtrl,
          form4NumberCtrl: controllers.form4NumberCtrl,
          blNumberCtrl: controllers.blNumberCtrl,
          selectedOffice: selectedOffice,
          selectedChannel: selectedChannel,
          onOfficeChanged: onOfficeChanged,
          onChannelChanged: onChannelChanged,
          onSelectDate: onSelectDate,
          maxWidth: maxWidth,
        ),
        if (selectedImportFileId != null && figuresMissing.isNotEmpty) ...[
          const SizedBox(height: 16),
          IdocBNotice(
            key: const Key('decl46FiguresMissingBanner'),
            severity: AppSeverity.danger,
            message: Form46FiguresPanel.missingItemsText(l, figuresMissing),
          ),
        ],
      ],
    );
  }
}

/// Lower comparison, variance, exemption, regulatory and actions section for Form 46.
class Declaration46ComparisonAndActions extends StatelessWidget {
  const Declaration46ComparisonAndActions({
    super.key,
    required this.controllers,
    required this.selectedImportFileId,
    required this.currentFile,
    required this.studyFigures,
    required this.matchedTariffs,
    required this.selectedOffice,
    required this.selectedChannel,
    required this.hasExemption,
    required this.appliedDutyRate,
    required this.regulatoryApprovals,
    required this.over10,
    required this.miss,
    required this.revisedIsLocalEstimate,
    required this.revisedFxRateNote,
    required this.isSavingDeclaration,
    required this.onRevisedVariableChanged,
    required this.onActualComponentChanged,
    required this.onNafezaDataExtracted,
    required this.onSave,
    required this.onCopyTsv,
    required this.onOpenSearchAndClone,
  });

  final Declaration46FormControllers controllers;
  final int? selectedImportFileId;
  final ImportFileModel? currentFile;
  final Form46Figures? studyFigures;
  final List<CustomsTariffModel> matchedTariffs;
  final String? selectedOffice;
  final String? selectedChannel;
  final bool hasExemption;
  final double? appliedDutyRate;
  final List<Map<String, dynamic>> regulatoryApprovals;
  final bool over10;
  final String miss;
  final bool revisedIsLocalEstimate;
  final String? revisedFxRateNote;
  final bool isSavingDeclaration;
  final VoidCallback onRevisedVariableChanged;
  final VoidCallback onActualComponentChanged;
  final ValueChanged<Map<String, dynamic>> onNafezaDataExtracted;
  final VoidCallback onSave;
  final VoidCallback onCopyTsv;
  final VoidCallback onOpenSearchAndClone;

  @override
  Widget build(BuildContext context) {
    final c = controllers;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Form46VarianceBar(
          studyTotal: double.tryParse(c.totalDutyAndTaxesCtrl.text),
          revisedTotal: double.tryParse(c.revisedTotalDutiesCtrl.text),
          actualTotal: double.tryParse(c.actualTotalDutiesCtrl.text),
        ),
        const SizedBox(height: 16),
        Form46ThreeColumnPanel(
          studyFigures: studyFigures,
          appliedTariff: matchedTariffs.firstOrNull,
          revisedFxRateCtrl: c.revisedFxRateCtrl,
          approvedFreightCtrl: c.approvedFreightCtrl,
          actualInsuranceCtrl: c.actualInsuranceCtrl,
          dischargeExpensesCtrl: c.dischargeExpensesCtrl,
          newCustomsFeesCtrl: c.newCustomsFeesCtrl,
          revisedCifCtrl: c.revisedCifCtrl,
          revisedDutyCtrl: c.revisedDutyCtrl,
          revisedVatCtrl: c.revisedVatCtrl,
          revisedOtherFeesCtrl: c.revisedOtherFeesCtrl,
          revisedTotalDutiesCtrl: c.revisedTotalDutiesCtrl,
          onRevisedVariableChanged: onRevisedVariableChanged,
          revisedIsLocalEstimate: revisedIsLocalEstimate,
          revisedFxRateNote: revisedFxRateNote,
          actualCifCtrl: c.actualCifCtrl,
          actualDutyCtrl: c.actualDutyCtrl,
          actualVatCtrl: c.actualVatCtrl,
          actualOtherFeesCtrl: c.actualOtherFeesCtrl,
          actualTotalDutiesCtrl: c.actualTotalDutiesCtrl,
          nafezaClaimNoCtrl: c.nafezaClaimNoCtrl,
          nafezaClaimDateCtrl: c.nafezaClaimDateCtrl,
          onActualComponentChanged: onActualComponentChanged,
          onNafezaDataExtracted: onNafezaDataExtracted,
        ),
        const SizedBox(height: 16),
        Declaration46VarianceReasonCard(
          over10: over10,
          controller: c.dutyVarianceReasonCtrl,
        ),
        const SizedBox(height: 16),
        if (selectedImportFileId != null) ...[
          Declaration46ExemptionCard(
            hasExemption: hasExemption,
            appliedDutyRate: appliedDutyRate,
            miss: miss,
          ),
          const SizedBox(height: 16),
        ],
        if (regulatoryApprovals.isNotEmpty) ...[
          Declaration46RegulatoryCard(
            regulatoryApprovals: regulatoryApprovals,
            selectedImportFile: currentFile,
            declaration46No: c.declaration46NoCtrl.text,
            submissionDate: c.submissionDateCtrl.text,
          ),
          const SizedBox(height: 20),
        ],
        Declaration46ActionsBar(
          isSavingDeclaration: isSavingDeclaration,
          onSave: onSave,
          onCopyTsv: onCopyTsv,
          onOpenSearchAndClone: onOpenSearchAndClone,
          currentFile: currentFile,
          declaration46No: c.declaration46NoCtrl.text,
          submissionDate: c.submissionDateCtrl.text,
          selectedOffice: selectedOffice,
          selectedChannel: selectedChannel,
          acidNumber: c.acidNumberCtrl.text,
          form4Number: c.form4NumberCtrl.text,
          blNumber: c.blNumberCtrl.text,
          cifTotal: c.customsValueEgpCtrl.text,
          dutyRate: c.importDutyEgpCtrl.text,
          vatRate: c.vatEgpCtrl.text,
          totalDuties: c.totalDutyAndTaxesCtrl.text,
          hasExemption: hasExemption,
          appliedDutyRate: appliedDutyRate,
          miss: miss,
        ),
      ],
    );
  }
}
