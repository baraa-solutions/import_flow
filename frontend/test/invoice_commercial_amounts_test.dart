import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';
import 'package:frontend/features/import_documentation/services/customs_declaration46_calculator.dart';

void main() {
  test('saving an import file preserves deducted advances and reader details', () {
    final input = <String, dynamic>{
      'invoice_no': 'CI-123',
      'invoice_date': '2026-12-01',
      'currency': 'EUR',
      'amount': '37000.000001',
      'advance_deducted_amount': '15000.123456',
      'amount_is_net_after_advance': true,
      'origin_tax_amount': '2000',
      'wht_subject': false,
      'items': [{'sku': 'A1'}],
      'customs_goods_value_fx': '52000.123457',
    };
    final invoice = InvoiceItemModel.fromJson(input);
    final saved = invoice.toJson();
    final original = Map.of(input)..remove('customs_goods_value_fx');
    expect(saved, original);
    expect(invoice.amount, 37000.000001);
    expect(Form46Calculator.invoiceFob([invoice]).amount, 52000.123457);
  });

  test('fully prepaid invoices retain their commercial value in Form 46', () {
    final invoice = InvoiceItemModel.fromJson({
      'invoice_no': 'PAID', 'amount': 0, 'currency': 'EUR',
      'amount_is_net_after_advance': true, 'advance_deducted_amount': 52000,
      'customs_goods_value_fx': '52000',
    });
    expect(Form46Calculator.invoiceFob([invoice]).amount, 52000);
  });
}
