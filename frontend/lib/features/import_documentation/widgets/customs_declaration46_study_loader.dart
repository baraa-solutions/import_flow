import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../currencies/providers/currencies_provider.dart';
import '../../import_files/models/import_file_model.dart';
import '../../import_files/providers/import_files_provider.dart';
import '../services/customs_declaration46_calculator.dart';

/// Resolves the invoice currency for [file] without inventing a default currency.
String? resolveForm46FileCurrency(ImportFileModel? file) {
  if (file == null) return null;
  final invoiceCurr = Form46Calculator.invoiceFob(
    List<InvoiceItemModel>.from(file.invoicesData as List),
  ).currency.trim();
  if (invoiceCurr.isNotEmpty) return invoiceCurr.toUpperCase();
  final estCurr = file.estimatedCostCurrency.trim();
  return estCurr.isNotEmpty ? estCurr.toUpperCase() : null;
}

/// Fetches the official customs FX rate as of [declarationDate] for [fileId].
/// Returns `null` when the file or currency is missing or no rate is found.
Future<double?> fetchDatedCustomsRateForFile(
  WidgetRef ref,
  int fileId, {
  required DateTime declarationDate,
}) async {
  final files = ref.read(importFilesProvider).valueOrNull ?? [];
  final file = files.where((f) => f.importFileId == fileId).firstOrNull;
  final currency = resolveForm46FileCurrency(file);
  if (currency == null || currency.isEmpty || currency == 'EGP') return null;

  final rate = await ref.read(currenciesProvider.notifier).fetchCustomsExchangeRate(
        currencyCode: currency,
        onDate: DateTime(
          declarationDate.year,
          declarationDate.month,
          declarationDate.day,
        ),
      );
  return (rate != null && rate > 0) ? rate : null;
}

/// Fetches the dated customs rate + localized audit note for a picked Form 46 submission date.
Future<({double rate, String? note})?> fetchRevisedFxForPickedDate(
  WidgetRef ref, {
  required int? selectedFileId,
  required DateTime picked,
  required bool isAr,
}) async {
  final files = ref.read(importFilesProvider).valueOrNull ?? [];
  final matchedFile = selectedFileId != null
      ? files.where((f) => f.importFileId == selectedFileId).firstOrNull
      : null;
  final curr = resolveForm46FileCurrency(matchedFile);
  if (curr == null || curr.isEmpty) return null;
  final res = await ref.read(currenciesProvider.notifier).fetchHistoricalRate(
        currencyCode: curr,
        asOfDate: picked,
        rateType: 'customs',
      );
  if (res == null || res.rate <= 0) return null;
  final note = res.localizedNote(isAr).trim();
  return (rate: res.rate, note: note.isNotEmpty ? note : null);
}

/// Returns a copy of [base] with [exchangeRate] updated, preserving all other fields.
Form46Figures copyForm46FiguresWithRate(
  Form46Figures? base,
  double exchangeRate,
) {
  return Form46Figures(
    fobForeign: base?.fobForeign,
    exchangeRate: exchangeRate,
    fobEgp: base?.fobEgp,
    cifEgp: base?.cifEgp,
    dutyRate: base?.dutyRate,
    importDutyEgp: base?.importDutyEgp,
    devRate: base?.devRate,
    devFeeEgp: base?.devFeeEgp,
    serviceRate: base?.serviceRate,
    serviceFeeEgp: base?.serviceFeeEgp,
    otherFeesEgp: base?.otherFeesEgp,
    vatRate: base?.vatRate,
    scheduleTaxRate: base?.scheduleTaxRate,
    scheduleTaxEgp: base?.scheduleTaxEgp,
    importFeeRate: base?.importFeeRate,
    importFeeEgp: base?.importFeeEgp,
    vatBaseEgp: base?.vatBaseEgp,
    vatEgp: base?.vatEgp,
    totalDutiesEgp: base?.totalDutiesEgp,
    hasExemption: base?.hasExemption ?? false,
    missing: base?.missing.where((m) => m != 'fx_rate').toList() ?? const [],
    cifExcludesFreightInsurance: base?.cifExcludesFreightInsurance ?? true,
  );
}
