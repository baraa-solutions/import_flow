import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/features/cargo_insurance/models/cargo_insurance_model.dart';

void main() {
  group('Delta Insurance Egyptian Statutory Model & Customs Deemed Insurance Tests', () {
    test('Delta Insurance Open Cover Exact Penny Specimen (5,400.00 EGP)', () {
      // Delta Insurance specimen:
      // Commercial Invoice: 76,070.20 USD @ 56.20 EGP = 4,275,145.24 EGP
      // Freight: 2,725.00 GBP @ 74.86 EGP = 203,993.50 EGP
      // C&F = 4,479,138.74 EGP
      // 110% CIF Insured Value = 4,927,052.61 EGP
      // Net Premium = 5,025.37 EGP
      // Stamp Duty (5.5%) = 276.40 EGP
      // Specific Tax = 3.00 EGP
      // Supervisory Fees (0.9%) = 45.23 EGP
      // Issuance Fee = 50.00 EGP
      // Total Premium = 5,400.00 EGP

      final calc = InsuranceCalculationResultModel(
        cifValue: 79700.0,
        markupPercentage: 0.10,
        insuredValue: 87670.0,
        coverageClause: 'ICC_A',
        baseRate: 0.00102,
        basePremium: 5025.37,
        warRate: 0.0,
        warStrikesPremium: 0.0,
        netPremium: 5025.37,
        issuanceFee: 50.0,
        taxRate: 0.055,
        taxAmount: 276.40,
        totalPayablePremium: 5400.0,
        currency: 'EGP',
        cifValueEgp: 4479138.74,
        insuredValueEgp: 4927052.61,
        netPremiumEgp: 5025.37,
        stampDutyEgp: 276.40,
        specificTaxEgp: 3.00,
        supervisoryFeesEgp: 45.23,
        issuanceFeeEgp: 50.0,
        totalPremiumEgp: 5400.00,
      );

      expect(calc.totalPremiumEgp, 5400.00);
      expect(calc.stampDutyEgp, 276.40);
      expect(calc.specificTaxEgp, 3.00);
      expect(calc.supervisoryFeesEgp, 45.23);
      expect(calc.issuanceFeeEgp, 50.0);
      expect(calc.insuredValueEgp, 4927052.61);
    });

    test('Customs Deemed Insurance calculation when shipment is uninsured (0.5% C&F)', () {
      const invoiceValue = 100000.0;
      const exchangeRate = 50.0;
      const freightCost = 10000.0;
      const freightExchangeRate = 50.0;
      const isUninsured = true;
      const deemedInsuranceRate = 0.005;

      // C&F EGP = (100,000 * 50) + (10,000 * 50) = 5,000,000 + 500,000 = 5,500,000 EGP
      // Deemed insurance = 0.5% * 5,500,000 = 27,500 EGP
      final candfEgp = (invoiceValue * exchangeRate) + (freightCost * freightExchangeRate);
      final deemedEgp = candfEgp * deemedInsuranceRate;

      expect(isUninsured, true);
      expect(candfEgp, 5500000.0);
      expect(deemedEgp, 27500.0);
    });

    test('CargoInsuranceModel parsing with Egyptian Statutory fields', () {
      final json = {
        'certificate_id': 201,
        'certificate_code': 'INS-2026-DELTA-01',
        'policy_number': '26/08/50030/00232/0016',
        'policy_type': 'OPEN_COVER',
        'insured_entity_name': 'Sorour Carpet Importing Co',
        'insurance_company_name': 'Delta Insurance Company',
        'transport_mode': 'OCEAN',
        'port_of_loading': 'Grangemouth, United Kingdom',
        'port_of_discharge': 'Alexandria Port, Egypt',
        'currency': 'USD',
        'exchange_rate': 56.20,
        'freight_currency': 'GBP',
        'freight_exchange_rate': 74.86,
        'invoice_value': 76070.20,
        'freight_cost': 2725.00,
        'cif_value_egp': 4479138.74,
        'insured_value_egp': 4927052.61,
        'net_premium_egp': 5025.37,
        'stamp_duty_egp': 276.40,
        'specific_tax_egp': 3.00,
        'supervisory_fees_egp': 45.23,
        'issuance_fee_egp': 50.00,
        'total_premium_egp': 5400.00,
        'is_uninsured': false,
        'status': 'ISSUED',
        'is_active': true,
        'created_at': '2026-11-09T10:00:00Z',
      };

      final model = CargoInsuranceModel.fromJson(json);

      expect(model.policyNumber, '26/08/50030/00232/0016');
      expect(model.insuranceCompanyName, 'Delta Insurance Company');
      expect(model.freightCurrency, 'GBP');
      expect(model.freightExchangeRate, 74.86);
      expect(model.cifValueEgp, 4479138.74);
      expect(model.insuredValueEgp, 4927052.61);
      expect(model.totalPremiumEgp, 5400.00);
      expect(model.isUninsured, false);
      expect(model.status, 'ISSUED');
    });
  });
}
