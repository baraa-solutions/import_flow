import 'package:flutter/material.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../customs_tariff/models/customs_tariff_model.dart';
import '../../../purchase_orders/models/purchase_order_model.dart';
import '../../models/customs_consultation_model.dart';
import '../../utils/customs_estimate_payload_builder.dart';

/// Holds backend-calculated duty/CIF totals and request/response helpers for
/// [ConsultationCalcCoordinator]. Keeps financial arithmetic out of Flutter.
class ConsultationCalcBackendTotals {
  double? fobEgp;
  double? candFEgp;
  double? freightEgp;
  double? insuranceEgp;
  double? cifEgp;
  double? cifForeign;

  /// Clears all backend-computed totals when inputs change or reset.
  void clear() {
    fobEgp = null;
    candFEgp = null;
    freightEgp = null;
    insuranceEgp = null;
    cifEgp = null;
    cifForeign = null;
  }

  /// Synchronizes freight EGP text when currency changes to EGP and clears stale
  /// backend freight estimates when editing foreign freight.
  void applyFreightCurrencyChange({
    required String freightCurrency,
    required TextEditingController freightForeignController,
    required TextEditingController freightEgpController,
  }) {
    if (freightCurrency.toUpperCase() == 'EGP') {
      freightEgpController.text = freightForeignController.text.trim();
    } else if (freightForeignController.text.trim().isNotEmpty) {
      freightEgpController.clear();
    }
    freightEgp = null;
  }

  /// Prepares the multi-item estimate payload and normalizes deemed/actual inputs
  /// before calling POST /api/v1/customs-tariff/estimate-multi.
  ({
    Map<String, dynamic> payload,
    double scaleFactor,
    double freightForeign,
    bool isDeemed,
  })? prepareEstimateRequest({
    required double fxRate,
    required double totalInvoicesForeign,
    required List<POLineItemModel> allPoLines,
    required List<CustomsTariffModel> tariffsList,
    required String customsCurrency,
    required String freightCurrency,
    required TextEditingController freightForeignController,
    required TextEditingController freightExchangeRateController,
    required TextEditingController freightEgpController,
    required TextEditingController insuranceEgpController,
    TextEditingController? unloadingEgpController,
    required String insuranceOption,
    required double? deemedRate,
    required DateTime studyDate,
    required String? defaultOriginCountry,
  }) {
    final double poItemsFobSum =
        allPoLines.fold(0.0, (s, l) => s + l.totalPrice);
    final double scaleFactor = (totalInvoicesForeign > 0 && poItemsFobSum > 0)
        ? (totalInvoicesForeign / poItemsFobSum)
        : 1.0;
    final double freightForeign =
        double.tryParse(freightForeignController.text.trim()) ?? 0.0;
    final double? freightFxTyped =
        double.tryParse(freightExchangeRateController.text.trim());
    final double freightEgpInput =
        double.tryParse(freightEgpController.text.trim()) ?? 0.0;

    final bool isDeemed =
        insuranceOption != 'Custom' && insuranceOption != 'actual';
    if (isDeemed) {
      insuranceEgpController.clear();
    }
    final double insuranceEgpInput = isDeemed
        ? 0.0
        : (double.tryParse(insuranceEgpController.text.trim()) ?? 0.0);
    final double unloadingEgpInput =
        double.tryParse(unloadingEgpController?.text.trim() ?? '') ?? 0.0;

    final payload = CustomsEstimatePayloadBuilder.buildPayload(
      lines: allPoLines,
      tariffs: tariffsList,
      currency: customsCurrency,
      exchangeRate: fxRate,
      freightForeign: freightForeign,
      freightCurrency: freightCurrency,
      freightExchangeRate: freightFxTyped,
      freightEgp: freightEgpInput,
      insuranceEgp: insuranceEgpInput,
      unloadingEgp: unloadingEgpInput,
      insuranceOption: insuranceOption,
      deemedInsuranceRate: deemedRate,
      estimateDate: studyDate,
      scaleFactor: scaleFactor,
      defaultOriginCountry: defaultOriginCountry,
    );
    if (payload == null) return null;

    return (
      payload: payload,
      scaleFactor: scaleFactor,
      freightForeign: freightForeign,
      isDeemed: isDeemed,
    );
  }

  /// Applies backend estimate-multi totals into state and controller text fields.
  ({List<CustomsItemCalcRow> rows, double grandTotal}) applyBackendResponse({
    required Map<String, dynamic> res,
    required List<POLineItemModel> allPoLines,
    required List<CustomsTariffModel> tariffsList,
    required String? defaultOriginCountry,
    required double scaleFactor,
    required double fxRate,
    required double freightForeign,
    required bool isDeemed,
    required TextEditingController insuranceEgpController,
    required TextEditingController freightEgpController,
  }) {
    final backendInsurance =
        CustomsEstimatePayloadBuilder.parseToDouble(res['insurance_egp']);
    if (isDeemed && backendInsurance != null) {
      insuranceEgpController.text = backendInsurance.toStringAsFixed(2);
    }
    final backendFreight =
        CustomsEstimatePayloadBuilder.parseToDouble(res['freight_egp']);
    if (backendFreight != null && freightForeign > 0) {
      freightEgpController.text = backendFreight.toStringAsFixed(2);
    }
    final grandTotal = CustomsEstimatePayloadBuilder.parseToDouble(
          res['grand_total_payable_egp'],
        ) ??
        0.0;
    final rows = CustomsEstimatePayloadBuilder.mapEngineResponseToCalcRows(
      engineResponse: res,
      allLines: allPoLines,
      tariffs: tariffsList,
      defaultOriginCountry: defaultOriginCountry,
      scaleFactor: scaleFactor,
      exchangeRate: fxRate,
    );

    fobEgp = CustomsEstimatePayloadBuilder.parseToDouble(res['fob_value_egp']);
    candFEgp = CustomsEstimatePayloadBuilder.parseToDouble(
      res['candf_base_egp'] ?? res['candf_egp'] ?? res['c_and_f_egp'],
    );
    freightEgp = backendFreight;
    insuranceEgp = backendInsurance;
    cifEgp = CustomsEstimatePayloadBuilder.parseToDouble(res['cif_total_egp']);
    cifForeign =
        CustomsEstimatePayloadBuilder.parseToDouble(res['cif_total_fc']);

    return (rows: rows, grandTotal: grandTotal);
  }

  /// Resolves display totals strictly from backend results (falling back to
  /// explicit user-typed EGP inputs when backend fields are empty).
  ({
    double freightEgp,
    double insuranceEgp,
    double fobEgp,
    double candFEgp,
    double cifEgp,
    double cifForeign,
  }) resolveDisplayTotals({
    required TextEditingController freightEgpController,
    required TextEditingController insuranceEgpController,
  }) {
    return (
      freightEgp: freightEgp ??
          (double.tryParse(freightEgpController.text.trim()) ?? 0.0),
      insuranceEgp: insuranceEgp ??
          (double.tryParse(insuranceEgpController.text.trim()) ?? 0.0),
      fobEgp: fobEgp ?? 0.0,
      candFEgp: candFEgp ?? 0.0,
      cifEgp: cifEgp ?? 0.0,
      cifForeign: cifForeign ?? 0.0,
    );
  }

  /// Applies the highest linked freight quotation without computing EGP locally.
  static void applyFreightQuotationResult({
    required BuildContext context,
    required double highestQuotation,
    required String highestCurrency,
    required double rate,
    required Function({
      required String foreignAmount,
      required String currency,
      required String fxRate,
      required String freightEgp,
    }) onApplied,
  }) {
    onApplied(
      foreignAmount: highestQuotation.toStringAsFixed(2),
      currency: highestCurrency,
      fxRate: rate.toStringAsFixed(4),
      freightEgp: '',
    );

    if (context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        AppTheme.snackBar(
          context,
          context.l10n.freightAutoFetchedDetailsToast(
            highestQuotation.toStringAsFixed(2),
            highestCurrency,
            rate.toStringAsFixed(4),
            context.l10n.calculatedUponCalculation,
          ),
          severity: AppSeverity.info,
          duration: const Duration(seconds: 5),
        ),
      );
    }
  }
}
