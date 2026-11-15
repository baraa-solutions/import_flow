import '../models/financial_settlement_model.dart';

/// Parses a user-entered decimal (accepts a comma separator). Null when empty or invalid.
double? parseSettlementNumber(String? raw) {
  final text = (raw ?? '').trim().replaceAll(',', '.');
  if (text.isEmpty) return null;
  return double.tryParse(text);
}

/// Builds the create payload from user-entered values only.
///
/// No money math happens here: `amount_egp`, totals and allocations are computed
/// by the backend. Optional weight / CBM stay 0 when left empty, and the exchange
/// rate is sent only when the user typed one.
Map<String, dynamic> buildSettlementCreatePayload({
  required int importFileId,
  required ExpenseInvoiceModel invoice,
  required ItemLandedCostModel item,
}) {
  return {
    'import_file_id': importFileId,
    'expense_invoices': [invoice.toCreateJson()],
    'item_landed_costs': [item.toCreateJson()],
  };
}
