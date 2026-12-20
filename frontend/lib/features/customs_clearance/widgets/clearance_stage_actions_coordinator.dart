import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../../auth/providers/auth_provider.dart';
import '../../external_service_providers/providers/partners_provider.dart';
import '../../import_files/models/import_file_model.dart';
import '../../import_files/providers/import_files_provider.dart';
import '../models/customs_clearance_model.dart';
import '../providers/customs_clearance_provider.dart';
import 'broker_custody_settlement_dialog.dart';
import 'clearance_details_dialog.dart';
import 'clearance_expenses_dialog.dart';
import 'clearance_followup_dialog.dart';
import 'clearance_screen_dialogs.dart';
import 'customs_broker_authorization_dialog.dart';
import 'customs_declaration_46_dialog.dart';
import 'customs_duty_payment_dialog.dart';
import 'customs_final_release_dialog.dart';
import 'customs_inspection_sampling_dialog.dart';
import 'customs_ui.dart';
import 'delivery_order_payment_dialog.dart';
import 'final_duty_assessment_dialog.dart';
import 'import_file_picker_dialog.dart';
import 'inspection_appeals_dialog.dart';
import 'reexport_protocol_dialog.dart';

/// Coordinator for Customs Clearance stage actions, modal dialogs, and clone workflow.
/// Extracts business and modal orchestration from CustomsClearanceScreen to enforce the 400-line limit.
class ClearanceStageActionsCoordinator {
  final BuildContext context;
  final WidgetRef ref;
  final int? initialImportFileId;
  final VoidCallback onRefresh;

  const ClearanceStageActionsCoordinator({
    required this.context,
    required this.ref,
    required this.initialImportFileId,
    required this.onRefresh,
  });

  AppLocalizations get l => context.l10n;

  Future<void> openStage(void Function(ImportFileModel file) open) async {
    final files = ref.read(importFilesProvider).valueOrNull ?? [];
    if (files.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        AppTheme.snackBar(context, l.ccNoImportFiles, severity: AppSeverity.warning),
      );
      return;
    }
    ImportFileModel? targetFile;
    if (initialImportFileId != null) {
      targetFile = files.where((f) => f.importFileId == initialImportFileId).firstOrNull;
    }
    if (targetFile == null) {
      targetFile = await showImportFilePickerDialog(
        context,
        ref,
        title: l.importFilePickerTitle,
      );
      if (targetFile == null) return;
    }
    if (!context.mounted) return;
    open(targetFile);
  }

  void openRecordStage(CustomsClearanceModel record, void Function(ImportFileModel file) open) {
    final files = ref.read(importFilesProvider).valueOrNull ?? [];
    final file = files.where((f) => f.importFileId == record.importFileId).firstOrNull;
    if (file == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        AppTheme.snackBar(
          context,
          l.ccRecordFileNotFound,
          severity: AppSeverity.warning,
        ),
      );
      return;
    }
    open(file);
  }

  void showBrokerAuth(CustomsClearanceModel r) {
    openRecordStage(r, (f) => CustomsBrokerAuthorizationDialog.show(context, f));
  }

  void showDeliveryOrder(CustomsClearanceModel r) {
    openRecordStage(r, (f) => DeliveryOrderPaymentDialog.show(context, f));
  }

  void showDeclaration46(CustomsClearanceModel r) {
    openRecordStage(r, (f) => CustomsDeclaration46Dialog.show(context, f));
  }

  void showInspection(CustomsClearanceModel r) {
    openRecordStage(r, (f) => CustomsInspectionSamplingDialog.show(context, f, clearanceRecord: r));
  }

  void showAssessDuties(CustomsClearanceModel r) {
    openRecordStage(r, (f) => FinalDutyAssessmentDialog.show(context, f));
  }

  void showDutyPaymentDialog(CustomsClearanceModel record) {
    final allFiles = ref.read(importFilesProvider).valueOrNull ?? [];
    final matchingFile = allFiles.where((f) => f.importFileId == record.importFileId).firstOrNull;
    if (matchingFile != null) {
      CustomsDutyPaymentDialog.show(
        context,
        matchingFile,
        clearanceRecord: record,
      );
    } else {
      showDialog(
        context: context,
        barrierDismissible: false,
        builder: (context) => ClearanceDutyPaymentFallbackDialog(record: record),
      );
    }
  }

  void showFinalReleaseDialog(CustomsClearanceModel record) {
    final allFiles = ref.read(importFilesProvider).valueOrNull ?? [];
    final matchingFile = allFiles.where((f) => f.importFileId == record.importFileId).firstOrNull;
    if (matchingFile != null) {
      CustomsFinalReleaseDialog.show(
        context,
        matchingFile,
        clearanceRecord: record,
      );
    } else {
      showDialog(
        context: context,
        barrierDismissible: false,
        builder: (context) => ClearanceFinalReleaseFallbackDialog(record: record),
      );
    }
  }

  void showClearanceExpensesDialog(CustomsClearanceModel record) {
    final allFiles = ref.read(importFilesProvider).valueOrNull ?? [];
    final matchingFile = allFiles.where((f) => f.importFileId == record.importFileId).firstOrNull;
    if (matchingFile != null) {
      ClearanceExpensesDialog.show(
        context,
        matchingFile,
        clearanceRecord: record,
      );
    }
  }

  void showFollowupDialog(CustomsClearanceModel record) {
    final allFiles = ref.read(importFilesProvider).valueOrNull ?? [];
    final matchingFile = allFiles.where((f) => f.importFileId == record.importFileId).firstOrNull;
    ClearanceFollowupDialog.show(
      context,
      clearanceRecord: record,
      importFile: matchingFile,
    );
  }

  void showClearanceDetails(CustomsClearanceModel record) {
    ClearanceDetailsDialog.show(context, record: record);
  }

  void cloneClearance(CustomsClearanceModel rec, void Function(CustomsClearanceModel clonedDraft) onCloned) {
    final isAr = l.isArabic;
    final copiedPayable = rec.isLocalEstimateOnly ? null : rec.totalDutyPayable;
    final newDraftCode = 'CLR-DRAFT-${DateTime.now().millisecondsSinceEpoch.toString().substring(7)}';

    showDialog(
      context: context,
      builder: (dialogCtx) => AppLocalizationsProvider(
        locale: isAr ? const Locale('ar') : const Locale('en'),
        child: Directionality(
          textDirection: isAr ? TextDirection.rtl : TextDirection.ltr,
          child: CloneEntityReviewDialog(
            entityType: l.ccCloneEntityType,
            sourceCode: rec.clearanceCode,
            suggestedNewCode: newDraftCode,
            sourceTitle: rec.declaration46No != null && rec.declaration46No!.isNotEmpty
                ? '${l.customsClearanceDeclaration46Label}: ${rec.declaration46No}'
                : rec.customsOfficeName,
            copiedFieldsSummary: {
              l.ccCloneFieldOffice: rec.customsOfficeName,
              l.ccCloneFieldChannel: rec.channelType,
              l.ccCloneFieldImportDuty: '${CcFormat.money(rec.importDutyAmount)} ${l.egpCurrency}',
              l.ccCloneFieldVat: '${CcFormat.money(rec.vatAmount)} ${l.egpCurrency}',
              l.ccCloneFieldScheduleTax: '${CcFormat.money(rec.scheduleTaxAmount)} ${l.egpCurrency}',
              l.ccCloneFieldWht: '${CcFormat.money(rec.whtAmount)} ${l.egpCurrency}',
              l.ccCloneFieldLabFees: '${CcFormat.money(rec.labServiceFees)} ${l.egpCurrency}',
              l.ccCloneFieldTotalDuty: '${CcFormat.money(copiedPayable)} ${l.egpCurrency}',
              l.ccCloneFieldFreeDays: l.ccCloneDaysValue(rec.freeDaysAllowed),
            },
            mandatorilyResetFields: [
              l.ccCloneReset1,
              l.ccCloneReset2,
              l.ccCloneReset3,
              l.ccCloneReset4,
              l.ccCloneReset5,
              l.ccCloneReset6,
            ],
            allowCopyLineItems: true,
            allowCopyAttachments: false,
            onConfirm: ({
              required String newCode,
              required String newTitle,
              required bool copyLineItems,
              required bool copyAttachments,
              String? notes,
            }) async {
              final clonedDraft = CustomsClearanceModel(
                customsClearanceId: 0,
                clearanceCode: newCode,
                importFileId: rec.importFileId,
                declaration46No: null,
                customsOfficeName: rec.customsOfficeName,
                channelType: rec.channelType,
                inspectionDate: null,
                regulatoryBodies: List<String>.from(rec.regulatoryBodies),
                sampleTestStatus: 'Samples Under Testing',
                inspectionNotes: null,
                importDutyAmount: rec.importDutyAmount,
                vatAmount: rec.vatAmount,
                scheduleTaxAmount: rec.scheduleTaxAmount,
                whtAmount: rec.whtAmount,
                labServiceFees: rec.labServiceFees,
                totalDutyPayable: copiedPayable,
                estimatedDutyTotal: rec.estimatedDutyTotal,
                actualDutyTotal: 0.0,
                dutyVarianceAmount: 0.0,
                dutyVariancePercentage: 0.0,
                dutyVarianceReason: null,
                nafezaAssessmentJson: null,
                portArrivalDate: null,
                deliveryOrderNumber: null,
                deliveryOrderExpiry: null,
                freeDaysAllowed: rec.freeDaysAllowed,
                portGateOutDate: null,
                paymentStatus: 'Unpaid',
                bankReceiptNo: null,
                payingBankName: null,
                paymentDate: null,
                paymentNotes: null,
                releasePermitNo: null,
                releaseDate: null,
                demurrageStorageFees: 0.0,
                dispatchAuthorized: false,
                dispatchDate: null,
                status: 'Inspection In Progress',
                owner: ref.read(authProvider).user?.fullName ?? '',
                notes: notes ?? 'Cloned from ${rec.clearanceCode}',
                isActive: true,
                createdAt: DateTime.now().toIso8601String(),
                updatedAt: DateTime.now().toIso8601String(),
              );

              WidgetsBinding.instance.addPostFrameCallback((_) {
                onCloned(clonedDraft);
              });
            },
          ),
        ),
      ),
    );
  }

  Widget stageActionButton({
    required String keyName,
    required IconData icon,
    required String label,
    required void Function(ImportFileModel file) open,
  }) {
    return Padding(
      padding: const EdgeInsetsDirectional.only(end: 6),
      child: AppButton(
        key: Key(keyName),
        label: label,
        icon: icon,
        size: AppButtonSize.small,
        onPressed: () => openStage(open),
      ),
    );
  }

  List<Widget> buildHeaderActions({
    required VoidCallback onRefreshData,
    required VoidCallback onClone,
  }) {
    return [
      Padding(
        padding: const EdgeInsetsDirectional.only(end: 6),
        child: AppButton(
          label: l.customsClearanceAiBrokerExtractorBtn,
          icon: Icons.auto_awesome_rounded,
          variant: AppButtonVariant.success,
          size: AppButtonSize.small,
          onPressed: () => UniversalEntityExtractorDialog.showCustomsBrokerExtractor(
            context,
            onSaved: () => ref.read(partnersProvider.notifier).fetchPartners(),
          ),
        ),
      ),
      stageActionButton(
        keyName: 'authorizeCustomsBrokerHeaderBtn',
        icon: Icons.assignment_ind_rounded,
        label: l.ccStageBrokerAuth,
        open: (f) => CustomsBrokerAuthorizationDialog.show(context, f),
      ),
      stageActionButton(
        keyName: 'deliveryOrderPaymentScreenBtn',
        icon: Icons.directions_boat_filled_rounded,
        label: l.ccStageDeliveryOrder,
        open: (f) => DeliveryOrderPaymentDialog.show(context, f),
      ),
      stageActionButton(
        keyName: 'customsDeclaration46ScreenBtn',
        icon: Icons.description_rounded,
        label: l.ccStageDeclaration46,
        open: (f) => CustomsDeclaration46Dialog.show(context, f),
      ),
      stageActionButton(
        keyName: 'customsInspectionSamplingScreenBtn',
        icon: Icons.biotech_rounded,
        label: l.ccStageInspection,
        open: (f) => CustomsInspectionSamplingDialog.show(
          context,
          f,
          clearanceRecord: (ref.read(customsClearanceProvider).valueOrNull ?? [])
              .where((r) => r.importFileId == f.importFileId)
              .firstOrNull,
        ),
      ),
      stageActionButton(
        keyName: 'finalDutyAssessmentScreenBtn',
        icon: Icons.calculate_rounded,
        label: l.ccStageAssessment,
        open: (f) => FinalDutyAssessmentDialog.show(context, f),
      ),
      stageActionButton(
        keyName: 'customsDutyPaymentScreenBtn',
        icon: Icons.receipt_long_rounded,
        label: l.ccStageDutyPayment,
        open: (f) => CustomsDutyPaymentDialog.show(context, f),
      ),
      stageActionButton(
        keyName: 'customsFinalReleaseScreenBtn',
        icon: Icons.verified_outlined,
        label: l.ccStageRelease,
        open: (f) => CustomsFinalReleaseDialog.show(context, f),
      ),
      stageActionButton(
        keyName: 'customsBrokerCustodyBtn',
        icon: Icons.account_balance_wallet_outlined,
        label: l.isArabic ? 'عهد ومصروفات المخلص' : 'Broker Custody',
        open: (f) => BrokerCustodySettlementDialog.show(context, initialImportFileId: f.importFileId),
      ),
      stageActionButton(
        keyName: 'customsClearanceInvoicesScreenBtn',
        icon: Icons.receipt_long_rounded,
        label: l.ccStageInvoices,
        open: (f) => ClearanceExpensesDialog.show(context, f),
      ),
      stageActionButton(
        keyName: 'customsFollowupsScreenBtn',
        icon: Icons.checklist_rtl_rounded,
        label: l.isArabic ? 'المتابعة الميدانية' : 'Field Follow-ups',
        open: (f) {
          final record = (ref.read(customsClearanceProvider).valueOrNull ?? []).where((r) => r.importFileId == f.importFileId).firstOrNull;
          if (record == null) {
            ScaffoldMessenger.of(context).showSnackBar(AppTheme.snackBar(context, l.isArabic ? 'يجب تسجيل قيد تخليص جمركي للشحنة أولاً' : 'Clearance record required first', severity: AppSeverity.warning));
            return;
          }
          ClearanceFollowupDialog.show(context, clearanceRecord: record, importFile: f);
        },
      ),
      stageActionButton(
        keyName: 'customsInspectionAppealsBtn',
        icon: Icons.biotech_rounded,
        label: l.isArabic ? 'تظلمات الفحص المعملي' : 'Lab Appeals',
        open: (f) => InspectionAppealsDialog.show(context, initialImportFileId: f.importFileId),
      ),
      stageActionButton(
        keyName: 'customsReexportProtocolBtn',
        icon: Icons.outbox_rounded,
        label: l.isArabic ? 'إعادة التصدير والرفض' : 'Re-Export Protocol',
        open: (f) => ReexportProtocolDialog.show(context, initialImportFileId: f.importFileId),
      ),
      IconButton(icon: Icon(Icons.refresh, color: AppTheme.cloudWhite.withValues(alpha: 0.85), size: 20), tooltip: l.refresh, onPressed: onRefreshData),
      const BackToDashboardButton(),
    ];
  }
}
