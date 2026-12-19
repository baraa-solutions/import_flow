/// Pure formatter for the Excel-compatible TSV statement in the Multi-Item Duty Calculator.
String buildDutyCalculatorStatementTsv({
  required Map<String, dynamic> result,
  required String currency,
  required double exchangeRate,
  required double fobEgp,
  required double insEgp,
  required double frtEgp,
  required double additionalFeesEgp,
  required double cifEgp,
  required bool isArabic,
}) {
  double? parseOpt(dynamic val) {
    if (val == null) return null;
    if (val is num) return val.toDouble();
    if (val is String) {
      final t = val.trim();
      return t.isEmpty ? null : double.tryParse(t);
    }
    return null;
  }

  final buffer = StringBuffer();
  if (isArabic) {
    buffer.writeln('بيان احتساب الرسوم والضرائب الجمركية — منصة نافذة');
    buffer.writeln('العملة:\t$currency\tسعر الصرف:\t$exchangeRate');
    buffer.writeln('إجمالي فوب (ج.م):\t${fobEgp.toStringAsFixed(2)}');
    buffer.writeln('التأمين (ج.م):\t${insEgp.toStringAsFixed(2)}');
    buffer.writeln('النولون (ج.م):\t${frtEgp.toStringAsFixed(2)}');
    if (additionalFeesEgp > 0) {
      buffer.writeln('رسوم إضافية (ج.م):\t${additionalFeesEgp.toStringAsFixed(2)}');
    }
    buffer.writeln('القيمة الجمركية سيف (ج.م):\t${cifEgp.toStringAsFixed(2)}');
    buffer.writeln('');
    buffer.writeln(
        'السطر\tبند التعريفة\tالقيمة سيف (ج.م)\tضريبة الوارد (ج.م)\tضريبة القيمة المضافة (ج.م)\tإجمالي البند (ج.م)');
  } else {
    buffer.writeln('Egyptian Customs Duty & Tax Statement — Nafeza Platform');
    buffer.writeln('Currency:\t$currency\tExchange Rate:\t$exchangeRate');
    buffer.writeln('Total FOB (EGP):\t${fobEgp.toStringAsFixed(2)}');
    buffer.writeln('Insurance (EGP):\t${insEgp.toStringAsFixed(2)}');
    buffer.writeln('Freight (EGP):\t${frtEgp.toStringAsFixed(2)}');
    if (additionalFeesEgp > 0) {
      buffer.writeln('Additional Fees (EGP):\t${additionalFeesEgp.toStringAsFixed(2)}');
    }
    buffer.writeln('Customs Value CIF (EGP):\t${cifEgp.toStringAsFixed(2)}');
    buffer.writeln('');
    buffer.writeln(
        'Line\tHS Code\tCIF Value (EGP)\tImport Duty (EGP)\tVAT (EGP)\tLine Total (EGP)');
  }

  final items = (result['lines'] as List<dynamic>?) ??
      (result['items'] as List<dynamic>?) ??
      [];
  for (int i = 0; i < items.length; i++) {
    final item = items[i] as Map<String, dynamic>;
    final lineNum = item['line_no'] ?? (i + 1);
    final hs = item['hs_code'] ?? '';
    final itemCifVal = parseOpt(item['cif_value_egp'] ?? item['cif_egp']);
    final dutyVal = parseOpt(item['duty_egp'] ?? item['customs_duty_egp']);
    final vatVal = parseOpt(item['vat_egp']);

    double? totalVal = parseOpt(
      item['total_line_duties_egp'] ??
          item['total_item_taxes_egp'] ??
          item['total_duties_and_taxes_egp'],
    );
    if (totalVal == null) {
      const compKeys = [
        'duty_egp',
        'trade_remedy_duty_egp',
        'schedule_tax_egp',
        'vat_egp',
        'development_fee_egp',
        'import_fee_egp',
        'customs_service_fee_egp',
        'inspection_fee_egp',
      ];
      final hasAnyComp = compKeys.any((k) => parseOpt(item[k]) != null);
      if (hasAnyComp) {
        totalVal = compKeys.fold<double>(
          0.0,
          (sum, k) => sum + (parseOpt(item[k]) ?? 0.0),
        );
      }
    }

    final itemCifStr = itemCifVal != null ? itemCifVal.toStringAsFixed(2) : '—';
    final dutyStr = dutyVal != null ? dutyVal.toStringAsFixed(2) : '—';
    final vatStr = vatVal != null ? vatVal.toStringAsFixed(2) : '—';
    final totalStr = totalVal != null ? totalVal.toStringAsFixed(2) : '—';
    buffer.writeln('$lineNum\t$hs\t$itemCifStr\t$dutyStr\t$vatStr\t$totalStr');
  }

  final feeBreakdownRaw = result['fee_codes_breakdown'];
  final feeBreakdown = feeBreakdownRaw is Map
      ? Map<String, dynamic>.from(feeBreakdownRaw)
      : null;
  if (feeBreakdown != null) {
    buffer.writeln('');
    buffer.writeln(isArabic ? 'تفاصيل بنود التحصيل:' : 'Fee Codes Breakdown:');
    final fees = (feeBreakdown['itemized_fees'] as List<dynamic>?) ??
        (feeBreakdown['fees'] as List<dynamic>?);
    if (fees != null) {
      for (final f in fees) {
        final fee = Map<String, dynamic>.from(f as Map);
        final code = fee['code'] ?? '';
        final name = fee['name_ar'] ?? fee['name'] ?? '';
        final amtVal = parseOpt(fee['calculated_amount'] ?? fee['amount_egp']);
        final amt = amtVal != null ? amtVal.toStringAsFixed(2) : '—';
        buffer.writeln('$code\t$name\t$amt');
      }
    }
    final grandVal = parseOpt(
      result['grand_total_payable_egp'] ?? feeBreakdown['grand_total'],
    );
    final grandTotal = grandVal != null ? grandVal.toStringAsFixed(2) : '—';
    buffer.writeln('${isArabic ? "الإجمالي الكلي" : "Grand Total"}\t\t$grandTotal');
  } else {
    final grandVal = parseOpt(
      result['grand_total_payable_egp'] ?? result['total_duties_and_taxes_egp'],
    );
    if (grandVal != null) {
      buffer.writeln('');
      buffer.writeln(
          '${isArabic ? "الإجمالي الكلي للرسوم والضرائب (ج.م)" : "Grand Total Duties & Taxes (EGP)"}\t\t${grandVal.toStringAsFixed(2)}');
    }
  }

  return buffer.toString();
}
