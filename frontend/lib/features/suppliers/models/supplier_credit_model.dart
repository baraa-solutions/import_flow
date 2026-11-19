// Foreign vendor credit limit, check and override history models.
// Mirrors modules/suppliers/schemas.py (SupplierCreditStatusResponse, SupplierCreditCheckResponse, etc.)

import 'supplier_ledger_model.dart';

double _num(dynamic v) => (v as num?)?.toDouble() ?? 0.0;
double? _numOrNull(dynamic v) => (v as num?)?.toDouble();
DateTime? _date(dynamic v) => v == null ? null : DateTime.tryParse(v.toString());
List<Map<String, dynamic>> _list(dynamic v) =>
    v is List ? v.whereType<Map>().map((e) => Map<String, dynamic>.from(e)).toList() : const [];

class SupplierCreditCheck {
  final bool hasLimit;
  final String currency;
  final String policy;
  final double limitAmount;
  final double utilizationAmount;
  final double requestedAmount;
  final double projectedAmount;
  final double? availableAmount;
  final double? utilizationPct;
  final bool exceeded;
  final bool allowed;
  final String decision;
  final double openPoAmount; // part of utilization from open, not yet invoiced purchase orders

  const SupplierCreditCheck({
    required this.hasLimit,
    required this.currency,
    required this.policy,
    this.limitAmount = 0,
    this.utilizationAmount = 0,
    this.requestedAmount = 0,
    this.projectedAmount = 0,
    this.availableAmount,
    this.utilizationPct,
    this.exceeded = false,
    this.allowed = true,
    this.decision = 'NO_LIMIT',
    this.openPoAmount = 0,
  });

  /// Progress bar value 0..1 (capped), null when there is no limit.
  double? get utilizationRatio {
    if (!hasLimit || limitAmount <= 0) return null;
    final r = utilizationAmount / limitAmount;
    return r < 0 ? 0 : (r > 1 ? 1 : r);
  }

  factory SupplierCreditCheck.fromJson(Map<String, dynamic> json) => SupplierCreditCheck(
        hasLimit: json['has_limit'] as bool? ?? false,
        currency: json['currency']?.toString() ?? '',
        policy: json['policy']?.toString() ?? 'BLOCK',
        limitAmount: _num(json['limit_amount']),
        utilizationAmount: _num(json['utilization_amount']),
        requestedAmount: _num(json['requested_amount']),
        projectedAmount: _num(json['projected_amount']),
        availableAmount: _numOrNull(json['available_amount']),
        utilizationPct: _numOrNull(json['utilization_pct']),
        exceeded: json['exceeded'] as bool? ?? false,
        allowed: json['allowed'] as bool? ?? true,
        decision: json['decision']?.toString() ?? 'NO_LIMIT',
        openPoAmount: _num(json['open_po_amount']),
      );
}

class SupplierCreditOverride {
  final int overrideId;
  final String context;
  final String? reference;
  final String currency;
  final double limitAmount;
  final double utilizationAmount;
  final double requestedAmount;
  final double projectedAmount;
  final String reason;
  final DateTime? createdAt;
  final String createdBy;

  const SupplierCreditOverride({
    required this.overrideId,
    required this.context,
    this.reference,
    required this.currency,
    required this.limitAmount,
    required this.utilizationAmount,
    required this.requestedAmount,
    required this.projectedAmount,
    required this.reason,
    this.createdAt,
    required this.createdBy,
  });

  factory SupplierCreditOverride.fromJson(Map<String, dynamic> json) => SupplierCreditOverride(
        overrideId: json['override_id'] as int? ?? 0,
        context: json['context']?.toString() ?? '',
        reference: json['reference']?.toString(),
        currency: json['currency']?.toString() ?? '',
        limitAmount: _num(json['limit_amount']),
        utilizationAmount: _num(json['utilization_amount']),
        requestedAmount: _num(json['requested_amount']),
        projectedAmount: _num(json['projected_amount']),
        reason: json['reason']?.toString() ?? '',
        createdAt: _date(json['created_at']),
        createdBy: json['created_by']?.toString() ?? '',
      );
}

class SupplierCreditStatus {
  final int supplierId;
  final SupplierCreditCheck credit;
  final List<SupplierCurrencyBalance> balances;
  final List<SupplierCreditOverride> overrides;

  const SupplierCreditStatus({
    required this.supplierId,
    required this.credit,
    this.balances = const [],
    this.overrides = const [],
  });

  factory SupplierCreditStatus.fromJson(Map<String, dynamic> json) => SupplierCreditStatus(
        supplierId: json['supplier_id'] as int? ?? 0,
        credit: SupplierCreditCheck.fromJson(Map<String, dynamic>.from(json['credit'] as Map? ?? const {})),
        balances: _list(json['balances']).map(SupplierCurrencyBalance.fromJson).toList(),
        overrides: _list(json['overrides']).map(SupplierCreditOverride.fromJson).toList(),
      );
}
