class SupplierRefundModel {
  final int refundId;
  final String refundCode;
  final int importFileId;
  final String? importFileCode;
  final int? poId;
  final int? supplierId;
  final String? supplierName;
  final int? paymentId;
  final String swiftReferenceNo;
  final int? bankId;
  final String? bankName;
  final double amount;
  final String currency;
  final String? dueDate;
  final String status; // DUE, REQUESTED, RECEIVED, CLOSED
  final String? requestedDate;
  final String? requestedBy;
  final double? receivedAmount;
  final String? receivedDate;
  final String? closedDate;
  final String? notes;
  final bool isActive;

  SupplierRefundModel({
    required this.refundId,
    required this.refundCode,
    required this.importFileId,
    this.importFileCode,
    this.poId,
    this.supplierId,
    this.supplierName,
    this.paymentId,
    required this.swiftReferenceNo,
    this.bankId,
    this.bankName,
    required this.amount,
    required this.currency,
    this.dueDate,
    required this.status,
    this.requestedDate,
    this.requestedBy,
    this.receivedAmount,
    this.receivedDate,
    this.closedDate,
    this.notes,
    this.isActive = true,
  });

  bool get isOpen => status == 'DUE' || status == 'REQUESTED';

  factory SupplierRefundModel.fromJson(Map<String, dynamic> json) {
    return SupplierRefundModel(
      refundId: (json['refund_id'] as num?)?.toInt() ?? 0,
      refundCode: json['refund_code']?.toString() ?? '',
      importFileId: (json['import_file_id'] as num?)?.toInt() ?? 0,
      importFileCode: json['import_file_code']?.toString(),
      poId: (json['po_id'] as num?)?.toInt(),
      supplierId: (json['supplier_id'] as num?)?.toInt(),
      supplierName: json['supplier_name']?.toString(),
      paymentId: (json['payment_id'] as num?)?.toInt(),
      swiftReferenceNo: json['swift_reference_no']?.toString() ?? '',
      bankId: (json['bank_id'] as num?)?.toInt(),
      bankName: json['bank_name']?.toString(),
      amount: (json['amount'] as num?)?.toDouble() ?? 0.0,
      currency: json['currency']?.toString() ?? 'USD',
      dueDate: json['due_date']?.toString(),
      status: json['status']?.toString() ?? 'DUE',
      requestedDate: json['requested_date']?.toString(),
      requestedBy: json['requested_by']?.toString(),
      receivedAmount: (json['received_amount'] as num?)?.toDouble(),
      receivedDate: json['received_date']?.toString(),
      closedDate: json['closed_date']?.toString(),
      notes: json['notes']?.toString(),
      isActive: json['is_active'] ?? true,
    );
  }
}
