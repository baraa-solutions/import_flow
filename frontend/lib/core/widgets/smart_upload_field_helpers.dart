import 'package:flutter/widgets.dart';

import '../localization/app_localizations.dart';
import 'smart_upload_models.dart';

/// Internal metadata keys excluded from the editable extracted-fields list.
const Set<String> internalMetaKeys = {
  'hs_code_compliance_warning',
  'sum_mismatch_warning',
  'extraction_warnings',
  'requires_review',
  'verification_status',
  'number_format_ambiguous',
  'ambiguous_numbers',
  'non_preferential_origin_warning',
  'has_non_preferential_origin',
  'preferential_exemption_blocked',
};

/// Core standard extraction keys; any key outside this set is treated as custom.
const Set<String> standardExtractedFieldKeys = {
  'po_number',
  'order_date',
  'supplier_name',
  'currency',
  'total_amount',
  'incoterms',
  'country_of_origin',
  'items',
  'packing_list_items',
};

/// Maps raw extraction JSON keys to localized display labels.
String formatSmartUploadFieldName(BuildContext context, String rawKey) {
  final l = context.l10n;
  final sanitized = rawKey.replaceAll('\u2605', '').replaceAll('*', '').trim();
  final key = sanitized.toLowerCase().replaceAll(' ', '_');
  final labels = {
    'supplier_address': l.fieldSupplierAddress,
    'supplier_phone': l.fieldSupplierPhone,
    'supplier_tax_id': l.fieldSupplierTaxId,
    'supplier_country': l.fieldSupplierCountry,
    'supplier_city': l.fieldSupplierCity,
    'supplier_email': l.fieldSupplierEmail,
    'customer_name': l.fieldCustomerName,
    'customer_address': l.fieldCustomerAddress,
    'customer_tax_id': l.fieldCustomerTaxId,
    'importer_name': l.fieldCustomerName,
    'importer_address': l.fieldCustomerAddress,
    'importer_tax_id': l.fieldCustomerTaxId,
    'po_number': l.fieldPoNumber,
    'order_date': l.fieldInvoiceDate,
    'supplier_name': l.supplier,
    'currency': l.fieldCurrency,
    'total_amount': l.fieldTotalAmount,
    'bl_number': l.fieldBlNumber,
    'vessel_name': l.fieldCarrierName,
    'voyage_number': l.fieldCarrierName,
    'loading_port': l.fieldPolPort,
    'discharge_port': l.fieldPodPort,
    'delivery_port': l.fieldPolPort,
    'acid_number': l.fieldAcidNumber,
    'country_of_origin': l.fieldOriginCountry,
    'origin_country': l.fieldOriginCountry,
    'payment_terms': l.fieldPaymentTerms,
    'items': l.poLineItemsTabCount(0),
    'packing_list_items': l.poPackingListTabCount(0),
    'eta': l.targetEta,
    'total_gross_weight_kg': l.fieldGrossWeight,
    'gross_weight': l.fieldGrossWeight,
    'net_weight': l.fieldNetWeight,
    'total_cbm': l.fieldTotalCbm,
    'containers': l.fieldContainerNumbers,
    'shipper': l.supplier,
    'consignee': l.fieldCustomerName,
    'declaration_no': l.acidStatusTitle,
    'declaration_date': l.fieldIssueDate,
    'hs_code': l.hsCode,
    'commodity_description': l.fieldCommodityDescription,
    'customs_value_egp': l.fieldCustomsValueEgp,
    'exchange_rate': l.fieldExchangeRate,
    'import_duty': l.fieldImportDuty,
    'vat_amount': l.fieldVatAmount,
    'total_taxes': l.fieldTotalTaxes,
    'invoice_number': l.fieldInvoiceNumber,
    'invoice_date': l.fieldInvoiceDate,
    'invoice_value': l.fieldInvoiceValue,
    'certificate_number': l.fieldCertificateNumber,
    'issue_date': l.fieldIssueDate,
    'carrier_name': l.fieldCarrierName,
    'freight_rate': l.fieldFreightRate,
    'transit_days': l.fieldTransitDays,
    'validity_date': l.fieldValidityDate,
    'booking_number': l.fieldBookingNumber,
    'si_cutoff': l.fieldSiCutoff,
    'amount': l.fieldAmount,
    'bank_name': l.fieldBankName,
    'swift_code': l.fieldSwiftCode,
    'result': l.fieldInspectionResult,
    'packages_count': l.fieldPackagesCount,
    'packing_list_number': l.poRecFinalPackingListNoLabel,
    'total_packages': l.fieldPackagesCount,
    'total_net_weight_kg': l.fieldNetWeight,
    'pallet_count': l.palletCountCol,
  };
  return labels[key] ?? sanitized.replaceAll('_', ' ');
}

/// Formats an extracted field value for preview display.
String formatSmartUploadValue(BuildContext context, dynamic value) {
  final l = context.l10n;
  if (value is List) {
    if (value.isEmpty) return l.smartUploadEmptyListValue;
    return l.smartUploadListItemsCount(value.length);
  }
  if (value is Map) return '{...}';
  return value.toString();
}

/// Whether a raw extracted value is a scalar suitable for copy/inline edit.
bool isSmartUploadScalarValue(dynamic value) => value is! List && value is! Map;

/// Builds a sanitized plain-text summary of all extracted fields for clipboard copy.
String buildSmartUploadCopyText(
  BuildContext context,
  SmartUploadResult result,
  Map<String, dynamic> fields,
) {
  final l = context.l10n;
  final buffer = StringBuffer()
    ..writeln(l.smartUploadCopyHeader)
    ..writeln('${l.smartUploadCopyFileLabel}: ${result.filename}')
    ..writeln('${l.smartUploadCopyConfidenceLabel}: ${result.confidencePercent}%')
    ..writeln('');
  for (final entry in fields.entries) {
    if (entry.value != null && entry.value.toString().trim().isNotEmpty) {
      final label = formatSmartUploadFieldName(context, entry.key);
      final val = formatSmartUploadValue(context, entry.value);
      buffer.writeln('$label: $val');
    }
  }
  return buffer.toString();
}
