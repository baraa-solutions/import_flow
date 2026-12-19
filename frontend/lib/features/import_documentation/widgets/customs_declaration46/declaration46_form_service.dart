import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/helpers/table_copy_helper.dart';
import '../../../../core/localization/api_error_text.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../currencies/providers/currencies_provider.dart';
import '../../../customs_clearance/models/customs_clearance_model.dart';
import '../../../customs_clearance/providers/customs_clearance_provider.dart';
import '../../../customs_consultation/models/customs_consultation_model.dart';
import '../../../customs_consultation/providers/customs_consultation_provider.dart';
import '../../../customs_consultation/utils/customs_estimate_payload_builder.dart';
import '../../../customs_tariff/models/customs_tariff_model.dart';
import '../../../customs_tariff/providers/customs_tariff_provider.dart';
import '../../../freight_booking/providers/freight_booking_provider.dart';
import '../../../import_files/models/import_file_model.dart';
import '../../../import_files/providers/import_files_provider.dart';
import '../../../purchase_orders/models/purchase_order_model.dart';
import '../../../purchase_orders/providers/purchase_orders_provider.dart';
import '../../models/customs_declaration_assessment.dart';
import '../../providers/import_documentation_provider.dart';
import '../../services/customs_declaration46_calculator.dart';
import 'declaration46_calculation_helper.dart';

class Form46LoadedData {
  final String acidNumber;
  final String form4Number;
  final String blNumber;
  final String form46No;
  final DateTime declarationDate;
  final String? selectedOffice;
  final List<CustomsTariffModel> matchedTariffs;
  final double? appliedDutyRate;
  final List<String> figuresMissing;
  final String cifEgp;
  final String importDutyEgp;
  final String vatEgp;
  final String otherFeesEgp;
  final String totalDutiesEgp;
  final bool hasExemption;
  final List<Map<String, dynamic>> regulatoryApprovals;
  final Form46Figures? figures;
  final String? selectedChannel;
  final double? revisedExchangeRate;
  final double? revisedFreightEgp;
  final double? revisedInsuranceEgp;
  final double? revisedUnloadingEgp;
  final double? revisedExtraFeesEgp;
  final double? revisedCifEgp;
  final double? revisedImportDutyEgp;
  final double? revisedVatEgp;
  final double? revisedOtherFeesEgp;
  final double? revisedTotalDutiesEgp;
  final bool revisedIsLocalEstimate;
  final String? actualDutySource;
  final double? actualCifEgp;
  final double? actualImportDutyEgp;
  final double? actualVatEgp;
  final double? actualOtherFeesEgp;
  final double? actualTotalDutiesEgp;
  final String? nafezaClaimNumber;
  final String? nafezaClaimDate;
  final String? dutyVarianceReason;
  final String? notes;

  const Form46LoadedData({
    required this.acidNumber,
    required this.form4Number,
    required this.blNumber,
    required this.form46No,
    required this.declarationDate,
    required this.selectedOffice,
    required this.matchedTariffs,
    required this.appliedDutyRate,
    required this.figuresMissing,
    required this.cifEgp,
    required this.importDutyEgp,
    required this.vatEgp,
    required this.otherFeesEgp,
    required this.totalDutiesEgp,
    required this.hasExemption,
    required this.regulatoryApprovals,
    this.figures,
    this.selectedChannel,
    this.revisedExchangeRate,
    this.revisedFreightEgp,
    this.revisedInsuranceEgp,
    this.revisedUnloadingEgp,
    this.revisedExtraFeesEgp,
    this.revisedCifEgp,
    this.revisedImportDutyEgp,
    this.revisedVatEgp,
    this.revisedOtherFeesEgp,
    this.revisedTotalDutiesEgp,
    this.revisedIsLocalEstimate = false,
    this.actualDutySource,
    this.actualCifEgp,
    this.actualImportDutyEgp,
    this.actualVatEgp,
    this.actualOtherFeesEgp,
    this.actualTotalDutiesEgp,
    this.nafezaClaimNumber,
    this.nafezaClaimDate,
    this.dutyVarianceReason,
    this.notes,
  });
}

class CustomsDeclaration46FormService {
  static Form46LoadedData loadForFile(WidgetRef ref, int fileId) {
    final files = ref.read(importFilesProvider).valueOrNull ?? [];
    final file = files.where((f) => f.importFileId == fileId).firstOrNull;

    if (file == null) {
      return Form46LoadedData(
        acidNumber: '',
        form4Number: '',
        blNumber: '',
        form46No: '',
        declarationDate: DateTime.now(),
        selectedOffice: null,
        matchedTariffs: [],
        appliedDutyRate: null,
        figuresMissing: const [],
        cifEgp: '0.00',
        importDutyEgp: '0.00',
        vatEgp: '0.00',
        otherFeesEgp: '0.00',
        totalDutiesEgp: '0.00',
        hasExemption: false,
        regulatoryApprovals: [],
      );
    }

    String acidVal = file.acidNumber ?? '';
    if (acidVal.isEmpty) {
      final acids = ref.read(acidSessionsProvider).valueOrNull ?? [];
      final matchedAcid = acids.where((a) => a.importFileId == fileId).firstOrNull;
      if (matchedAcid != null && matchedAcid.acidNumber.isNotEmpty) {
        acidVal = matchedAcid.acidNumber;
      }
    }

    String f4Val = file.form4No ?? '';
    if (f4Val.isEmpty) {
      final bankDocs = ref.read(bankingDocumentsProvider).valueOrNull ?? [];
      final matchedF4 = bankDocs.where((d) => d.importFileId == fileId && d.docType == 'Form 4').firstOrNull;
      if (matchedF4 != null && matchedF4.docReferenceNumber != 'PENDING' && matchedF4.docReferenceNumber.isNotEmpty) {
        f4Val = matchedF4.docReferenceNumber;
      }
    }

    String blVal = '';
    final reviews = ref.read(draftBLReviewsProvider).valueOrNull ?? [];
    final linkedReview = reviews.where((r) => r.importFileId == fileId).firstOrNull;
    if (linkedReview != null) {
      final extractedBl = linkedReview.draftExtractedData?['draft_bl_number'] ??
          linkedReview.draftExtractedData?['bl_number'] ??
          linkedReview.systemDataSnapshot?['draft_bl_number'] ??
          linkedReview.draftBlNumber;
      if (extractedBl != null && extractedBl.toString().trim().isNotEmpty) {
        blVal = extractedBl.toString().trim();
      }
    }
    if (blVal.isEmpty) {
      final bookings = ref.read(freightBookingProvider).valueOrNull ?? [];
      final linkedBooking = bookings.where((b) => b.importFileId == fileId).firstOrNull;
      if (linkedBooking != null) {
        blVal = linkedBooking.bookingConfirmationNo ?? linkedBooking.bookingCode;
      }
    }
    if (blVal.isEmpty && file.customFileNumber != null && file.customFileNumber!.isNotEmpty) {
      blVal = file.customFileNumber!;
    }

    final clearances = _safeClearances(ref);
    final clearance = clearances
        .where((c) => c.isActive && c.importFileId == fileId)
        .firstOrNull;

    final declaration46No = (clearance?.declaration46No?.trim().isNotEmpty == true)
        ? clearance!.declaration46No!
        : (file.form46No ?? '');
    DateTime declarationDate = DateTime.now();
    final rawDate = (clearance?.declaration46Date?.isNotEmpty == true)
        ? clearance!.declaration46Date!
        : (file.form46Date ?? '');
    if (rawDate.isNotEmpty) {
      final parsedDate = DateTime.tryParse(rawDate);
      if (parsedDate != null) declarationDate = parsedDate;
    }

    String? selectedOffice = (clearance != null && clearance.customsOfficeName.trim().isNotEmpty)
        ? clearance.customsOfficeName
        : null;
    if (selectedOffice == null && file.portOfDischarge != null && file.portOfDischarge!.isNotEmpty) {
      final pod = file.portOfDischarge!.toLowerCase();
      if (pod.contains('dekheila') || pod.contains('دخيلة')) {
        selectedOffice = 'El Dekheila Port Customs';
      } else if (pod.contains('alex') || pod.contains('إسكندرية')) {
        selectedOffice = 'Alexandria Port Customs';
      } else if (pod.contains('said') || pod.contains('بورسعيد')) {
        selectedOffice = 'Port Said Customs';
      } else if (pod.contains('damietta') || pod.contains('دمياط')) {
        selectedOffice = 'Damietta Port Customs';
      } else if (pod.contains('sokhna') || pod.contains('سخنة')) {
        selectedOffice = 'Sokhna Port Customs';
      }
    }

    final allTariffs = ref.read(customsTariffProvider).valueOrNull ?? [];
    final List<String> fileHsCodes = [];
    final poState = ref.read(purchaseOrdersProvider);
    final linkedPos = poState.purchaseOrders.where((p) => p.importFileId == fileId).toList();
    for (var po in linkedPos) {
      for (var item in po.items) {
        if (item.hsCode != null && item.hsCode!.trim().isNotEmpty) {
          fileHsCodes.add(item.hsCode!.trim());
        }
      }
    }

    final primaryTariff = Form46Calculator.matchTariff(fileHsCodes, allTariffs);
    final matchedTariffs = Form46Calculator.matchTariffs(fileHsCodes, allTariffs);

    final fobRes = Form46Calculator.invoiceFob(List<InvoiceItemModel>.from(file.invoicesData as List));
    final fxRate = Form46Calculator.customsRateFor(
      fobRes.currency,
      ref.read(currenciesProvider).valueOrNull ?? [],
    );

    final primaryHasExemption = primaryTariff != null && primaryTariff.customsDutyRate == 0;
    // 1. Primary source for Column A: saved consultation duty_breakdown_json
    Form46Figures? consultationFigures;
    final consultations = _safeConsultations(ref)
        .where((c) => c.isActive && c.importFileId == fileId && c.dutyBreakdownJson != null && c.dutyBreakdownJson!.isNotEmpty)
        .toList()
      ..sort((a, b) => b.updatedAt.compareTo(a.updatedAt));
    for (final c in consultations) {
      consultationFigures = Declaration46CalculationHelper.figuresFromEngineBreakdown(
        c.dutyBreakdownJson,
        fallbackFobForeign: fobRes.amount,
        fallbackFxRate: fxRate,
        dutyRate: primaryTariff?.customsDutyRate,
        vatRate: primaryTariff?.vatRate,
        devRate: primaryTariff?.developmentFeeRate,
        serviceRate: primaryTariff?.customsServiceFeeRate,
        scheduleTaxRate: primaryTariff?.scheduleTaxRate,
        importFeeRate: primaryTariff?.importFeeRate,
        hasExemption: primaryHasExemption,
      );
      if (consultationFigures != null) break;
    }

    // Never fabricate FOB-only study totals via Form46Calculator.compute().
    // If consultation duty_breakdown_json is absent, carry metadata inputs cleanly
    // while leaving all tax/CIF/total fields null until resolveStudyFromEngine runs.
    final missingList = <String>[
      if (primaryTariff == null) 'tariff',
      if (fxRate == null || fxRate <= 0) 'fx_rate',
      if (fobRes.issue != null) fobRes.issue! else if (fobRes.amount == null || fobRes.amount! <= 0) 'fob',
    ];
    final figures = consultationFigures ??
        Form46Figures(
          fobForeign: fobRes.amount,
          exchangeRate: fxRate,
          dutyRate: primaryTariff?.customsDutyRate,
          vatRate: primaryTariff?.vatRate,
          devRate: primaryTariff?.developmentFeeRate,
          serviceRate: primaryTariff?.customsServiceFeeRate,
          scheduleTaxRate: primaryTariff?.scheduleTaxRate,
          importFeeRate: primaryTariff?.importFeeRate,
          hasExemption: primaryHasExemption,
          missing: missingList,
        );

    final regulatoryApprovals = matchedTariffs.map((t) => <String, dynamic>{
      'hs_code': t.hsCode,
      'description': t.hsDescription,
      'authority': t.regulatoryAuthority,
      'requires_inspection': t.requiresInspection,
      'requires_coo': t.requiresCoo,
      'requires_acid': t.requiresAcid,
      'note': t.priorApprovalNote,
    }).toList();

    final revisedOther = (clearance?.revisedTotalDutiesEgp != null)
        ? ((clearance!.revisedTotalDutiesEgp! -
                (clearance.revisedImportDutyEgp ?? 0.0) -
                (clearance.revisedVatEgp ?? 0.0))
            .clamp(0.0, double.infinity))
        : null;

    final bool restoreActuals = clearance != null &&
        !clearance.isLocalEstimateOnly &&
        (clearance.actualDutySource == 'NAFEZA_ACTUAL' ||
            (clearance.nafezaClaimNumber?.trim().isNotEmpty ?? false) ||
            (clearance.actualDutyTotal ?? 0.0) > 0);
    final double? actualOther = restoreActuals
        ? ((clearance.scheduleTaxAmount ?? 0.0) +
            (clearance.developmentFeeAmount ?? 0.0) +
            (clearance.customsServiceFees ?? 0.0) +
            (clearance.whtAmount ?? 0.0) +
            (clearance.labServiceFees ?? 0.0))
        : null;

    return Form46LoadedData(
      acidNumber: acidVal,
      form4Number: f4Val,
      blNumber: blVal,
      form46No: declaration46No,
      declarationDate: declarationDate,
      selectedOffice: selectedOffice,
      selectedChannel: clearance?.channelType,
      matchedTariffs: matchedTariffs,
      appliedDutyRate: figures.dutyRate,
      figuresMissing: figures.missing,
      cifEgp: figures.cifEgp?.toStringAsFixed(2) ?? '',
      importDutyEgp: figures.importDutyEgp?.toStringAsFixed(2) ?? '',
      vatEgp: figures.vatEgp?.toStringAsFixed(2) ?? '',
      otherFeesEgp: figures.otherFeesEgp?.toStringAsFixed(2) ?? '',
      totalDutiesEgp: figures.totalDutiesEgp?.toStringAsFixed(2) ?? '',
      hasExemption: figures.hasExemption,
      regulatoryApprovals: regulatoryApprovals,
      figures: figures,
      revisedExchangeRate: clearance?.revisedExchangeRate,
      revisedFreightEgp: clearance?.revisedFreightEgp,
      revisedInsuranceEgp: clearance?.revisedInsuranceEgp,
      revisedUnloadingEgp: clearance?.revisedUnloadingEgp,
      revisedExtraFeesEgp: clearance?.revisedExtraFeesEgp,
      revisedCifEgp: clearance?.revisedCifEgp,
      revisedImportDutyEgp: clearance?.revisedImportDutyEgp,
      revisedVatEgp: clearance?.revisedVatEgp,
      revisedOtherFeesEgp: revisedOther,
      revisedTotalDutiesEgp: clearance?.revisedTotalDutiesEgp,
      revisedIsLocalEstimate: clearance?.isLocalEstimateOnly ?? false,
      actualDutySource: clearance?.actualDutySource,
      actualCifEgp: restoreActuals ? clearance.cifBaseAmount : null,
      actualImportDutyEgp: restoreActuals ? clearance.importDutyAmount : null,
      actualVatEgp: restoreActuals ? clearance.vatAmount : null,
      actualOtherFeesEgp: actualOther,
      actualTotalDutiesEgp: restoreActuals ? (clearance.actualDutyTotal ?? clearance.totalDutyPayable) : null,
      nafezaClaimNumber: restoreActuals ? clearance.nafezaClaimNumber : null,
      nafezaClaimDate: restoreActuals ? clearance.nafezaClaimDate : null,
      dutyVarianceReason: clearance?.dutyVarianceReason,
      notes: clearance?.inspectionNotes,
    );
  }

  static List<CustomsClearanceModel> _safeClearances(WidgetRef ref) {
    try {
      return ref.read(customsClearanceProvider).valueOrNull ?? const [];
    } catch (_) {
      return const [];
    }
  }

  static List<CustomsConsultationModel> _safeConsultations(WidgetRef ref) {
    try {
      return ref.read(customsConsultationsProvider).valueOrNull ?? const [];
    } catch (_) {
      return const [];
    }
  }

  /// 2. Secondary source for Column A when no consultation breakdown is stored:
  /// resolves directly via backend engine (without fabricating local totals on failure).
  static Future<Form46Figures?> resolveStudyFromEngine(
    WidgetRef ref,
    int fileId, {
    required DateTime declarationDate,
    Form46Figures? baseline,
  }) async {
    final files = ref.read(importFilesProvider).valueOrNull ?? [];
    final file = files.where((f) => f.importFileId == fileId).firstOrNull;
    if (file == null) return null;

    final allTariffs = ref.read(customsTariffProvider).valueOrNull ?? [];
    final poState = ref.read(purchaseOrdersProvider);
    final linkedPos = poState.purchaseOrders.where((p) => p.importFileId == fileId).toList();
    final List<POLineItemModel> poLines = linkedPos.expand((p) => p.items).toList();

    final fobRes = Form46Calculator.invoiceFob(List<InvoiceItemModel>.from(file.invoicesData as List));
    final fobForeign = baseline?.fobForeign ?? fobRes.amount;
    final fxRate = baseline?.exchangeRate ??
        Form46Calculator.customsRateFor(fobRes.currency, ref.read(currenciesProvider).valueOrNull ?? []);
    if (fxRate == null || fxRate <= 0) return null;

    final matchedTariffs = Form46Calculator.matchTariffs(
      poLines.map((l) => l.hsCode ?? '').where((c) => c.trim().isNotEmpty).toList(),
      allTariffs,
    );
    if (matchedTariffs.isEmpty) return null;

    final bookings = ref.read(freightBookingProvider).valueOrNull ?? [];
    final linkedBooking = bookings.where((b) => b.importFileId == fileId).firstOrNull;
    final freightUsd = linkedBooking?.totalFreightCostUsd ?? 0.0;
    final freightEgp = freightUsd > 0 ? double.parse((freightUsd * fxRate).toStringAsFixed(2)) : 0.0;

    final resolvedCurrency = fobRes.currency.isNotEmpty
        ? fobRes.currency
        : (file.estimatedCostCurrency.isNotEmpty ? file.estimatedCostCurrency : 'USD');

    Map<String, dynamic>? payload = CustomsEstimatePayloadBuilder.buildPayload(
      lines: poLines,
      tariffs: allTariffs,
      currency: resolvedCurrency,
      exchangeRate: fxRate,
      freightEgp: freightEgp,
      estimateDate: declarationDate,
    );
    if (payload != null && file.incotermCode.trim().isNotEmpty) {
      payload = <String, dynamic>{
        ...payload,
        'incoterm': file.incotermCode,
        'has_freight_document': freightEgp > 0,
        'has_insurance_document': false,
        'include_fee_codes': true,
      };
    }

    if (payload == null && fobForeign != null && fobForeign > 0) {
      final primary = matchedTariffs.first;
      final dateStr =
          '${declarationDate.year.toString().padLeft(4, '0')}-${declarationDate.month.toString().padLeft(2, '0')}-${declarationDate.day.toString().padLeft(2, '0')}';
      payload = {
        'currency': resolvedCurrency,
        'exchange_rate': fxRate,
        'incoterm': file.incotermCode,
        'freight_egp': freightEgp,
        'has_freight_document': freightEgp > 0,
        'has_insurance_document': false,
        'include_fee_codes': true,
        'estimate_date': dateStr,
        'lines': [
          {
            'line_no': 1,
            'hs_code': primary.hsCode,
            'value_fc': fobForeign,
            'qty': 1.0,
          },
        ],
      };
    }
    if (payload == null) return null;

    try {
      final res = await ref.read(customsTariffProvider.notifier).estimateMultiItemDuty(payload);
      if (res == null) return null;
      final primary = matchedTariffs.first;
      return Declaration46CalculationHelper.figuresFromEngineBreakdown(
        res,
        fallbackFobForeign: fobForeign,
        fallbackFxRate: fxRate,
        dutyRate: primary.customsDutyRate,
        vatRate: primary.vatRate,
        devRate: primary.developmentFeeRate,
        serviceRate: primary.customsServiceFeeRate,
        scheduleTaxRate: primary.scheduleTaxRate,
        importFeeRate: primary.importFeeRate,
        hasExemption: primary.customsDutyRate == 0,
      );
    } catch (_) {
      return null;
    }
  }

  static ({int? matchedFileId, Form46LoadedData data}) loadClonedAssessment(WidgetRef ref, CustomsDeclarationAssessment a) {
    final files = ref.read(importFilesProvider).valueOrNull ?? [];
    final matchedFile = files.where((f) => f.importFileCode == a.importFileCode).firstOrNull;
    final tariffs = ref.read(customsTariffProvider).valueOrNull ?? [];
    final matchedTariffs = a.hsCode.isNotEmpty
        ? Form46Calculator.matchTariffs([a.hsCode], tariffs)
        : <CustomsTariffModel>[];
    final primaryTariff = matchedTariffs.firstOrNull;

    final regApprovals = tariffs
        .where((t) => t.hsCode == a.hsCode)
        .map((t) => <String, dynamic>{
              'hs_code': t.hsCode,
              'description': t.hsDescription,
              'authority': t.regulatoryAuthority,
              'requires_inspection': t.requiresInspection,
              'requires_coo': t.requiresCoo,
              'requires_acid': t.requiresAcid,
              'note': t.priorApprovalNote,
            })
        .toList();

    Form46Figures? engineStudy;
    if (matchedFile != null) {
      final consultations = _safeConsultations(ref)
          .where((c) =>
              c.isActive &&
              c.importFileId == matchedFile.importFileId &&
              c.dutyBreakdownJson != null &&
              c.dutyBreakdownJson!.isNotEmpty)
          .toList()
        ..sort((x, y) => y.updatedAt.compareTo(x.updatedAt));
      for (final c in consultations) {
        engineStudy = Declaration46CalculationHelper.figuresFromEngineBreakdown(
          c.dutyBreakdownJson,
          fallbackFobForeign: a.fobForeign,
          fallbackFxRate: a.exchangeRate,
          dutyRate: primaryTariff?.customsDutyRate ?? a.dutyRate,
          vatRate: primaryTariff?.vatRate ?? a.vatRate,
          devRate: primaryTariff?.developmentFeeRate ?? a.devRate,
          serviceRate: primaryTariff?.customsServiceFeeRate ?? a.serviceRate,
          scheduleTaxRate: primaryTariff?.scheduleTaxRate,
          importFeeRate: primaryTariff?.importFeeRate,
          hasExemption: primaryTariff != null ? primaryTariff.customsDutyRate == 0 : a.hasExemption,
        );
        if (engineStudy != null) break;
      }
    }

    final resolvedFigures = engineStudy ??
        Form46Figures(
          fobForeign: a.fobForeign,
          exchangeRate: a.exchangeRate,
          fobEgp: a.fobEgp,
          cifEgp: a.cifEgp,
          dutyRate: a.dutyRate,
          importDutyEgp: a.importDutyEgp,
          devRate: a.devRate,
          devFeeEgp: a.devFeeEgp,
          serviceRate: a.serviceRate,
          serviceFeeEgp: a.serviceFeeEgp,
          otherFeesEgp: a.otherFeesEgp,
          vatRate: a.vatRate,
          vatBaseEgp: a.vatBaseEgp,
          vatEgp: a.vatEgp,
          totalDutiesEgp: a.totalDutiesEgp,
          hasExemption: a.hasExemption,
          missing: a.missing,
        );

    return (
      matchedFileId: matchedFile?.importFileId,
      data: Form46LoadedData(
        acidNumber: a.acidNumber,
        form4Number: a.form4Number,
        blNumber: a.blNumber,
        form46No: '46-DRAFT-${a.importFileCode}',
        declarationDate: DateTime.now(),
        selectedOffice: null,
        matchedTariffs: matchedTariffs,
        appliedDutyRate: resolvedFigures.dutyRate,
        figuresMissing: resolvedFigures.missing,
        cifEgp: resolvedFigures.cifEgp?.toStringAsFixed(2) ?? '',
        importDutyEgp: resolvedFigures.importDutyEgp?.toStringAsFixed(2) ?? '',
        vatEgp: resolvedFigures.vatEgp?.toStringAsFixed(2) ?? '',
        otherFeesEgp: resolvedFigures.otherFeesEgp?.toStringAsFixed(2) ?? '',
        totalDutiesEgp: resolvedFigures.totalDutiesEgp?.toStringAsFixed(2) ?? '',
        hasExemption: resolvedFigures.hasExemption,
        regulatoryApprovals: regApprovals,
        figures: resolvedFigures,
      ),
    );
  }

  static Future<bool> saveDeclaration46({
    required BuildContext context,
    required WidgetRef ref,
    required AppLocalizations l,
    required int importFileId,
    required String declaration46No,
    required DateTime declarationDate,
    required String customsOffice,
    required String channelType,
    required int tariffItemsCount,
    required String? notes,
    double? customsExchangeRate,
    double? revisedExchangeRate,
    double? revisedFreightEgp,
    double? revisedInsuranceEgp,
    double? revisedUnloadingEgp,
    double? revisedExtraFeesEgp,
    double? revisedCifEgp,
    double? revisedImportDutyEgp,
    double? revisedVatEgp,
    double? revisedTotalDutiesEgp,
    bool revisedIsLocalEstimate = false,
    String? estimateSource,
    double? importDutyAmount,
    double? vatAmount,
    double? totalDutyPayable,
    double? estimatedDutyTotal,
    double? actualDutyTotal,
    double? dutyVarianceAmount,
    double? dutyVariancePercentage,
    String? dutyVarianceReason,
    String? nafezaClaimNumber,
    DateTime? nafezaClaimDate,
  }) async {
    try {
      final payload = <String, dynamic>{
        'import_file_id': importFileId,
        'declaration_46_no': declaration46No.trim(),
        'declaration_46_date': declarationDate.toIso8601String(),
        'customs_office_name': customsOffice,
        'channel_type': channelType,
        'regulatory_bodies': <String>[],
        'mts_certificate_number': null,
        'customs_tariff_items_count': tariffItemsCount > 0 ? tariffItemsCount : 1,
        'inspection_notes': notes != null && notes.trim().isNotEmpty ? notes.trim() : null,
        if (customsExchangeRate != null) 'customs_exchange_rate': customsExchangeRate,
        if (revisedExchangeRate != null) 'revised_exchange_rate': revisedExchangeRate,
        if (revisedFreightEgp != null) 'revised_freight_egp': revisedFreightEgp,
        if (revisedInsuranceEgp != null) 'revised_insurance_egp': revisedInsuranceEgp,
        if (revisedUnloadingEgp != null) 'revised_unloading_egp': revisedUnloadingEgp,
        if (revisedExtraFeesEgp != null) 'revised_extra_fees_egp': revisedExtraFeesEgp,
        if (revisedCifEgp != null) 'revised_cif_egp': revisedCifEgp,
        if (revisedImportDutyEgp != null) 'revised_import_duty_egp': revisedImportDutyEgp,
        if (revisedVatEgp != null) 'revised_vat_egp': revisedVatEgp,
        if (revisedTotalDutiesEgp != null) 'revised_total_duties_egp': revisedTotalDutiesEgp,
        if (revisedIsLocalEstimate) 'revised_is_local_estimate': true,
        if (estimateSource != null) 'estimate_source': estimateSource,
        if (importDutyAmount != null) 'import_duty_amount': importDutyAmount,
        if (vatAmount != null) 'vat_amount': vatAmount,
        if (totalDutyPayable != null) 'total_duty_payable': totalDutyPayable,
        if (estimatedDutyTotal != null) 'estimated_duty_total': estimatedDutyTotal,
        if (actualDutyTotal != null) 'actual_duty_total': actualDutyTotal,
        if (dutyVarianceAmount != null) 'duty_variance_amount': dutyVarianceAmount,
        if (dutyVariancePercentage != null) 'duty_variance_percentage': dutyVariancePercentage,
        if (dutyVarianceReason != null && dutyVarianceReason.trim().isNotEmpty)
          'duty_variance_reason': dutyVarianceReason.trim(),
        if (nafezaClaimNumber != null && nafezaClaimNumber.trim().isNotEmpty)
          'nafeza_claim_number': nafezaClaimNumber.trim(),
        if (nafezaClaimDate != null)
          'nafeza_claim_date': nafezaClaimDate.toIso8601String(),
      };

      await ref.read(customsClearanceProvider.notifier).registerDeclaration46(payload);

      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(context, l.customsDeclSaveSuccess, severity: AppSeverity.success),
        );
      }
      return true;
    } catch (e) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(context, l.ccDecError(ApiErrorText.of(l, e)), severity: AppSeverity.danger),
        );
      }
      return false;
    }
  }

  static void copyDeclarationAsTsv({
    required BuildContext context,
    required WidgetRef ref,
    required AppLocalizations l,
    required int? importFileId,
    required String declaration46No,
    required String submissionDate,
    required String acidNumber,
    required String form4Number,
    required String blNumber,
    required String? selectedOffice,
    required String? selectedChannel,
    required String cifTotal,
    required String dutyRate,
    required String vatRate,
    required String totalDuties,
    required bool hasExemption,
    required double? appliedDutyRate,
    required String miss,
  }) {
    final files = ref.read(importFilesProvider).valueOrNull ?? [];
    final file = files.where((f) => f.importFileId == importFileId).firstOrNull;

    final headers = [
      l.customsDeclColDeclarationNo,
      l.customsDeclSubmissionDateLabel.replaceAll('*', '').trim(),
      l.customsDeclColFileNumber,
      l.customsDeclColSupplier,
      l.customsDeclAcidNumberLabel,
      l.customsDeclForm4NumberLabel,
      l.customsDeclBlNumberLabel,
      l.ccDecOfficeLabel,
      l.customsDeclChannelLabel,
      l.customsDeclCifTotalEgpLabel,
      l.customsDeclImportDutyRateLabel,
      l.customsDeclVatRateLabel,
      l.customsDeclTotalDutiesLabel,
      l.customsDeclExemptionHeader,
    ];

    final values = [
      declaration46No,
      submissionDate,
      file?.primaryNameWithCode ?? '-',
      file?.supplierName ?? '-',
      acidNumber,
      form4Number,
      blNumber,
      selectedOffice ?? '-',
      selectedChannel ?? '-',
      cifTotal,
      dutyRate,
      vatRate,
      totalDuties,
      hasExemption ? l.customsDeclEur1ExemptionTitle : l.customsDeclMfnExemptionTitle(appliedDutyRate.fixedOrMissing(1, miss)),
    ];

    TableCopyHelper.copyRow(context, values, headers: headers);
  }
}
