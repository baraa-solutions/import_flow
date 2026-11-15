import 'package:flutter/material.dart';

import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/smart_upload_button.dart';

/// Top banner for proforma/commercial invoice smart AI extraction.
class POInvoiceExtractorBanner extends StatelessWidget {
  final bool isArabic;
  final ValueChanged<Map<String, dynamic>> onInvoiceDataExtracted;

  const POInvoiceExtractorBanner({
    super.key,
    required this.isArabic,
    required this.onInvoiceDataExtracted,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
      margin: const EdgeInsets.only(bottom: 12),
      decoration: BoxDecoration(
        color: AppTheme.cobaltLight,
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: AppTheme.cobaltBorder),
      ),
      child: Row(
        children: [
          const Icon(Icons.receipt_long_outlined, color: AppTheme.cobalt, size: 22),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  isArabic ? 'أداة قراءة واستخراج الفاتورة المبدئية' : 'Proforma Invoice Reader',
                  style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: AppTheme.charcoal),
                ),
                Text(
                  isArabic
                      ? 'قم برفع الفاتورة المبدئية أو التجارية لاستخراج ترويسة الفاتورة والأسعار والبنود تلقائياً'
                      : 'Upload proforma/commercial invoice to extract header details, items and prices automatically',
                  style: const TextStyle(fontSize: 11, color: AppTheme.textSecondary),
                ),
              ],
            ),
          ),
          const SizedBox(width: 12),
          SmartUploadButton(
            module: SmartUploadModule.commercialInvoice,
            compact: false,
            label: isArabic ? 'قراءة الفاتورة' : 'Read Invoice',
            onDataExtracted: (result) {
              onInvoiceDataExtracted(result.extractedFields);
              ScaffoldMessenger.of(context).showSnackBar(
                AppTheme.snackBar(
                  context,
                  isArabic
                      ? 'تمت قراءة واستخراج بيانات الفاتورة المبدئية بنجاح'
                      : 'Proforma invoice extracted successfully',
                  severity: AppSeverity.success,
                ),
              );
            },
          ),
        ],
      ),
    );
  }
}
