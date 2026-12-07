import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/features/cargo_insurance/models/cargo_insurance_model.dart';
import 'package:frontend/features/cargo_insurance/services/cargo_insurance_totals_helper.dart';

void main() {
  group('InsuranceTotalsHelper tests (ACC3-T09)', () {
    test('per-currency totals helper returns {USD: 10000.0, EUR: 300.0}', () {
      final certs = [
        CargoInsuranceModel(
          certificateId: 1,
          certificateCode: 'INS-001',
          insuredEntityName: 'Sorour Logistics',
          portOfLoading: 'Shanghai',
          portOfDischarge: 'Alexandria',
          currency: 'USD',
          insuredValue: 10000.0,
          totalPayablePremium: 85.0,
          exchangeRate: 50.0,
          createdAt: '2026-10-19T00:00:00',
          updatedAt: '2026-10-19T00:00:00',
        ),
        CargoInsuranceModel(
          certificateId: 2,
          certificateCode: 'INS-002',
          insuredEntityName: 'Sorour Logistics',
          portOfLoading: 'Hamburg',
          portOfDischarge: 'Damietta',
          currency: 'EUR',
          insuredValue: 300.0,
          totalPayablePremium: 12.0,
          exchangeRate: 54.0,
          createdAt: '2026-10-19T00:00:00',
          updatedAt: '2026-10-19T00:00:00',
        ),
      ];

      final totals = computePerCurrencyTotals(certs, selector: (c) => c.insuredValue);
      expect(totals, equals({'USD': 10000.0, 'EUR': 300.0}));

      final insuredTotals = InsuranceTotalsHelper.computeInsuredTotals(certs);
      expect(insuredTotals, equals({'USD': 10000.0, 'EUR': 300.0}));

      final premiumTotals = InsuranceTotalsHelper.computePremiumTotals(certs);
      expect(premiumTotals, equals({'USD': 85.0, 'EUR': 12.0}));
    });

    test('formatPerCurrencyTotals formats multiple currencies correctly', () {
      final totals = {'USD': 10000.0, 'EUR': 300.0};
      final formatted = formatPerCurrencyTotals(totals);
      expect(formatted, equals('10,000.00 USD · 300.00 EUR'));
    });

    test('formatPerCurrencyTotals handles empty map', () {
      final totals = <String, double>{};
      final formatted = formatPerCurrencyTotals(totals);
      expect(formatted, equals('—'));
    });

    test('computePerCurrencyTotals aggregates amounts with same currency without using exchangeRate', () {
      final certs = [
        CargoInsuranceModel(
          certificateId: 1,
          certificateCode: 'INS-001',
          insuredEntityName: 'Sorour Logistics',
          portOfLoading: 'Shanghai',
          portOfDischarge: 'Alexandria',
          currency: 'USD',
          insuredValue: 5000.0,
          totalPayablePremium: 40.0,
          exchangeRate: 50.0, // Should NOT be multiplied!
          createdAt: '2026-10-19T00:00:00',
          updatedAt: '2026-10-19T00:00:00',
        ),
        CargoInsuranceModel(
          certificateId: 2,
          certificateCode: 'INS-002',
          insuredEntityName: 'Sorour Logistics',
          portOfLoading: 'Ningbo',
          portOfDischarge: 'Alexandria',
          currency: 'USD',
          insuredValue: 5000.0,
          totalPayablePremium: 45.0,
          exchangeRate: 51.0, // Should NOT be multiplied!
          createdAt: '2026-10-19T00:00:00',
          updatedAt: '2026-10-19T00:00:00',
        ),
      ];

      final insuredTotals = InsuranceTotalsHelper.computeInsuredTotals(certs);
      expect(insuredTotals, equals({'USD': 10000.0}));
      expect(formatPerCurrencyTotals(insuredTotals), equals('10,000.00 USD'));

      final premiumTotals = InsuranceTotalsHelper.computePremiumTotals(certs);
      expect(premiumTotals, equals({'USD': 85.0}));
      expect(formatPerCurrencyTotals(premiumTotals), equals('85.00 USD'));
    });

    test('CargoInsuranceModel keeps exchangeRate nullable when absent in json (BE45-T08)', () {
      final model = CargoInsuranceModel.fromJson({
        'certificate_id': 1,
        'certificate_code': 'INS-001',
        'insured_entity_name': 'Sorour Logistics',
        'port_of_loading': 'Shanghai',
        'port_of_discharge': 'Alexandria',
        'created_at': '2026-10-19T00:00:00',
        'updated_at': '2026-10-19T00:00:00',
      });
      expect(model.exchangeRate, isNull);
    });
  });
}
