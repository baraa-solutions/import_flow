class ShipmentCifSummaryModel {
  final int importFileId;
  final String importFileCode;
  final double invoiceValueFc;
  final String invoiceCurrency;
  final double invoiceFxToEgp;
  final double invoiceValueEgp;
  final double freightCostFc;
  final String freightCurrency;
  final double freightFxToEgp;
  final double freightValueEgp;
  final double cifValueEgp;
  final String targetCurrency;
  final double targetFxToEgp;
  final double cifValueTarget;

  const ShipmentCifSummaryModel({
    required this.importFileId,
    required this.importFileCode,
    required this.invoiceValueFc,
    required this.invoiceCurrency,
    required this.invoiceFxToEgp,
    required this.invoiceValueEgp,
    required this.freightCostFc,
    required this.freightCurrency,
    required this.freightFxToEgp,
    required this.freightValueEgp,
    required this.cifValueEgp,
    required this.targetCurrency,
    required this.targetFxToEgp,
    required this.cifValueTarget,
  });

  factory ShipmentCifSummaryModel.fromJson(Map<String, dynamic> json) {
    return ShipmentCifSummaryModel(
      importFileId: (json['import_file_id'] as num?)?.toInt() ?? 0,
      importFileCode: json['import_file_code']?.toString() ?? '',
      invoiceValueFc: (json['invoice_value_fc'] as num?)?.toDouble() ?? 0.0,
      invoiceCurrency: json['invoice_currency']?.toString() ?? 'USD',
      invoiceFxToEgp: (json['invoice_fx_to_egp'] as num?)?.toDouble() ?? 1.0,
      invoiceValueEgp: (json['invoice_value_egp'] as num?)?.toDouble() ?? 0.0,
      freightCostFc: (json['freight_cost_fc'] as num?)?.toDouble() ?? 0.0,
      freightCurrency: json['freight_currency']?.toString() ?? 'USD',
      freightFxToEgp: (json['freight_fx_to_egp'] as num?)?.toDouble() ?? 1.0,
      freightValueEgp: (json['freight_value_egp'] as num?)?.toDouble() ?? 0.0,
      cifValueEgp: (json['cif_value_egp'] as num?)?.toDouble() ?? 0.0,
      targetCurrency: json['target_currency']?.toString() ?? 'USD',
      targetFxToEgp: (json['target_fx_to_egp'] as num?)?.toDouble() ?? 1.0,
      cifValueTarget: (json['cif_value_target'] as num?)?.toDouble() ?? 0.0,
    );
  }
}

class InsuranceCalculationResultModel {
  final double cifValue;
  final double markupPercentage;
  final double insuredValue;
  final String coverageClause;
  final double baseRate;
  final double basePremium;
  final double warRate;
  final double warStrikesPremium;
  final double netPremium;
  final double issuanceFee;
  final double taxRate;
  final double taxAmount;
  final double totalPayablePremium;
  final String currency;
  final double? exchangeRate;
  final double? freightExchangeRate;

  // Egyptian Blueprint Additions
  final double invoiceEgp;
  final double freightEgp;
  final double cifValueEgp;
  final double insuredValueEgp;
  final double netPremiumEgp;
  final double stampDutyEgp;
  final double specificTaxEgp;
  final double supervisoryFeesEgp;
  final double issuanceFeeEgp;
  final double totalPremiumEgp;
  final bool isUninsured;
  final double? deemedInsuranceRate;
  final double? deemedInsuranceAmountEgp;

  InsuranceCalculationResultModel({
    required this.cifValue,
    required this.markupPercentage,
    required this.insuredValue,
    required this.coverageClause,
    required this.baseRate,
    required this.basePremium,
    required this.warRate,
    required this.warStrikesPremium,
    required this.netPremium,
    required this.issuanceFee,
    required this.taxRate,
    required this.taxAmount,
    required this.totalPayablePremium,
    required this.currency,
    this.exchangeRate,
    this.freightExchangeRate,
    this.invoiceEgp = 0.0,
    this.freightEgp = 0.0,
    this.cifValueEgp = 0.0,
    this.insuredValueEgp = 0.0,
    this.netPremiumEgp = 0.0,
    this.stampDutyEgp = 0.0,
    this.specificTaxEgp = 3.0,
    this.supervisoryFeesEgp = 0.0,
    this.issuanceFeeEgp = 50.0,
    this.totalPremiumEgp = 0.0,
    this.isUninsured = false,
    this.deemedInsuranceRate,
    this.deemedInsuranceAmountEgp,
  });

  factory InsuranceCalculationResultModel.fromJson(Map<String, dynamic> json) {
    return InsuranceCalculationResultModel(
      cifValue: (json['cif_value'] as num?)?.toDouble() ?? 0.0,
      markupPercentage: (json['markup_percentage'] as num?)?.toDouble() ?? 0.0,
      insuredValue: (json['insured_value'] as num?)?.toDouble() ?? 0.0,
      coverageClause: json['coverage_clause'] ?? 'ICC_A',
      baseRate: (json['base_rate'] as num?)?.toDouble() ?? 0.0,
      basePremium: (json['base_premium'] as num?)?.toDouble() ?? 0.0,
      warRate: (json['war_rate'] as num?)?.toDouble() ?? 0.0,
      warStrikesPremium: (json['war_strikes_premium'] as num?)?.toDouble() ?? 0.0,
      netPremium: (json['net_premium'] as num?)?.toDouble() ?? 0.0,
      issuanceFee: (json['issuance_fee'] as num?)?.toDouble() ?? 0.0,
      taxRate: (json['tax_rate'] as num?)?.toDouble() ?? 0.0,
      taxAmount: (json['tax_amount'] as num?)?.toDouble() ?? 0.0,
      totalPayablePremium: (json['total_payable_premium'] as num?)?.toDouble() ?? 0.0,
      currency: json['currency'] ?? 'USD',
      exchangeRate: (json['exchange_rate'] as num?)?.toDouble(),
      freightExchangeRate: (json['freight_exchange_rate'] as num?)?.toDouble(),
      invoiceEgp: (json['invoice_egp'] as num?)?.toDouble() ?? 0.0,
      freightEgp: (json['freight_egp'] as num?)?.toDouble() ?? 0.0,
      cifValueEgp: (json['cif_value_egp'] as num?)?.toDouble() ?? 0.0,
      insuredValueEgp: (json['insured_value_egp'] as num?)?.toDouble() ?? 0.0,
      netPremiumEgp: (json['net_premium_egp'] as num?)?.toDouble() ?? 0.0,
      stampDutyEgp: (json['stamp_duty_egp'] as num?)?.toDouble() ?? 0.0,
      specificTaxEgp: (json['specific_tax_egp'] as num?)?.toDouble() ?? 3.0,
      supervisoryFeesEgp: (json['supervisory_fees_egp'] as num?)?.toDouble() ?? 0.0,
      issuanceFeeEgp: (json['issuance_fee_egp'] as num?)?.toDouble() ?? 50.0,
      totalPremiumEgp: (json['total_premium_egp'] as num?)?.toDouble() ?? 0.0,
      isUninsured: json['is_uninsured'] ?? false,
      deemedInsuranceRate: (json['deemed_insurance_rate'] as num?)?.toDouble(),
      deemedInsuranceAmountEgp: (json['deemed_insurance_amount_egp'] as num?)?.toDouble(),
    );
  }
}
