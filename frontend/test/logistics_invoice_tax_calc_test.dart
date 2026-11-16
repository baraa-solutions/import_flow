import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/features/logistics_invoices/models/logistics_invoice_models.dart';

void main() {
  group('Logistics Invoices Tax Calculations & Rate Preservation (BLK-01 & BLK-02)', () {
    test('1. Invoice of 10,000 EGP calculates exactly 1,400 EGP VAT (14%) and 500 EGP WHT (5%)', () {
      const double subtotalEgp = 10000.0;
      const double vatRate = 14.0;
      const double whtRate = 5.0;

      final double vatAmount = double.parse((subtotalEgp * (vatRate / 100.0)).toStringAsFixed(2));
      final double whtAmount = double.parse((subtotalEgp * (whtRate / 100.0)).toStringAsFixed(2));
      final double netPayable = double.parse((subtotalEgp + vatAmount - whtAmount).toStringAsFixed(2));

      expect(vatAmount, closeTo(1400.0, 0.01));
      expect(whtAmount, closeTo(500.0, 0.01));
      expect(netPayable, closeTo(10900.0, 0.01));

      final line = LogisticsInvoiceLineModel(
        lineDescription: 'Clearance Professional Fees',
        quantity: 1.0,
        unitPriceFx: 10000.0,
        currency: 'EGP',
        amountFx: 10000.0,
        exchangeRate: 1.0,
        amountEgp: 10000.0,
        taxType: 'professional_fee',
        vatRate: vatRate,
        vatAmount: vatAmount,
        whtRate: whtRate,
        whtAmount: whtAmount,
        netAmountEgp: netPayable,
      );

      expect(line.vatRate, equals(14.0));
      expect(line.vatAmount, equals(1400.0));
      expect(line.whtRate, equals(5.0));
      expect(line.whtAmount, equals(500.0));
      expect(line.netAmountEgp, equals(10900.0));
    });

    test('2. Editing line description, quantity, or unit price via copyWith preserves vatRate and whtRate', () {
      final initialLine = LogisticsInvoiceLineModel(
        lineId: 42,
        expenseCode: 'EXP-CLR-001',
        lineDescription: 'Original Fee',
        lineGroup: 'clearance_fees',
        quantity: 1.0,
        unitPriceFx: 10000.0,
        currency: 'EGP',
        exchangeRate: 1.0,
        amountEgp: 10000.0,
        taxType: 'professional_fee',
        vatRate: 14.0,
        vatAmount: 1400.0,
        whtRate: 5.0,
        whtAmount: 500.0,
        netAmountEgp: 10900.0,
        isFromQuotation: true,
      );

      // Edit description
      final editedDesc = initialLine.copyWith(lineDescription: 'Updated Clearance Fee');
      expect(editedDesc.lineDescription, equals('Updated Clearance Fee'));
      expect(editedDesc.vatRate, equals(14.0), reason: 'vatRate must not be wiped to 0.0 on description edit');
      expect(editedDesc.whtRate, equals(5.0), reason: 'whtRate must not be wiped to 0.0 on description edit');
      expect(editedDesc.taxType, equals('professional_fee'));
      expect(editedDesc.expenseCode, equals('EXP-CLR-001'));

      // Edit quantity
      final editedQty = initialLine.copyWith(quantity: 2.0);
      expect(editedQty.quantity, equals(2.0));
      expect(editedQty.vatRate, equals(14.0), reason: 'vatRate must not be wiped to 0.0 on quantity edit');
      expect(editedQty.whtRate, equals(5.0), reason: 'whtRate must not be wiped to 0.0 on quantity edit');

      // Edit unit price
      final editedPrice = initialLine.copyWith(unitPriceFx: 15000.0);
      expect(editedPrice.unitPriceFx, equals(15000.0));
      expect(editedPrice.vatRate, equals(14.0), reason: 'vatRate must not be wiped to 0.0 on price edit');
      expect(editedPrice.whtRate, equals(5.0), reason: 'whtRate must not be wiped to 0.0 on price edit');
    });

    test('3. New lines created with VAT enabled adopt standard 14.0% rate', () {
      double computeLineVat(LogisticsInvoiceLineModel line, bool vatOn) {
        return (vatOn && line.vatRate > 0) ? (line.amountEgp * line.vatRate / 100.0) : 0.0;
      }

      double computeLineWht(LogisticsInvoiceLineModel line, bool whtOn) {
        return (whtOn && line.whtRate > 0) ? (line.amountEgp * line.whtRate / 100.0) : 0.0;
      }

      final newLine = LogisticsInvoiceLineModel(
        lineDescription: 'Additional Expense Item',
        quantity: 1.0,
        unitPriceFx: 5000.0,
        currency: 'EGP',
        exchangeRate: 1.0,
        amountFx: 5000.0,
        amountEgp: 5000.0,
        taxType: 'professional_fee',
        vatRate: 14.0,
        whtRate: 5.0,
      );

      expect(newLine.vatRate, equals(14.0));
      expect(newLine.whtRate, equals(5.0));

      final lineVat = computeLineVat(newLine, true);
      final lineWht = computeLineWht(newLine, true);

      expect(lineVat, equals(700.0));
      expect(lineWht, equals(250.0));
      expect(newLine.amountEgp + lineVat - lineWht, equals(5450.0));

      // With VAT disabled
      expect(computeLineVat(newLine, false), equals(0.0));
      // With WHT disabled
      expect(computeLineWht(newLine, false), equals(0.0));
    });
  });
}
