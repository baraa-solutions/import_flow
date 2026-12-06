import '../../customs_clearance/widgets/customs_ui.dart';
import '../models/cargo_insurance_model.dart';

/// Helper for calculating and formatting per-currency insurance totals.
/// Ensures amounts in different currencies are never naively summed together
/// or incorrectly multiplied by EGP exchange rates.
class InsuranceTotalsHelper {
  InsuranceTotalsHelper._();

  /// Computes a map of uppercase currency code to sum for the given [selector].
  static Map<String, double> computePerCurrencyTotals(
    Iterable<CargoInsuranceModel> certs,
    double Function(CargoInsuranceModel cert) selector,
  ) {
    final Map<String, double> totals = {};
    for (final c in certs) {
      final currency = c.currency.trim().toUpperCase();
      final val = selector(c);
      totals[currency] = (totals[currency] ?? 0.0) + val;
    }
    return totals;
  }

  /// Sums insured value grouped by currency.
  static Map<String, double> computeInsuredTotals(Iterable<CargoInsuranceModel> certs) {
    return computePerCurrencyTotals(certs, (c) => c.insuredValue);
  }

  /// Sums payable premiums grouped by currency.
  static Map<String, double> computePremiumTotals(Iterable<CargoInsuranceModel> certs) {
    return computePerCurrencyTotals(certs, (c) => c.totalPayablePremium);
  }

  /// Formats per-currency totals as e.g. "10,000.00 USD · 300.00 EUR".
  /// Returns [emptyPlaceholder] if [totals] is empty.
  static String formatPerCurrencyTotals(
    Map<String, double> totals, {
    String emptyPlaceholder = '—',
  }) {
    if (totals.isEmpty) return emptyPlaceholder;
    return totals.entries
        .map((e) => '${CcFormat.money(e.value)} ${e.key}')
        .join(' · ');
  }
}

/// Convenience top-level helper for computing per-currency totals.
Map<String, double> computePerCurrencyTotals(
  Iterable<CargoInsuranceModel> certs, {
  double Function(CargoInsuranceModel cert)? selector,
}) {
  return InsuranceTotalsHelper.computePerCurrencyTotals(
    certs,
    selector ?? (c) => c.insuredValue,
  );
}

/// Convenience top-level helper for formatting per-currency totals.
String formatPerCurrencyTotals(
  Map<String, double> totals, {
  String emptyPlaceholder = '—',
}) {
  return InsuranceTotalsHelper.formatPerCurrencyTotals(
    totals,
    emptyPlaceholder: emptyPlaceholder,
  );
}
