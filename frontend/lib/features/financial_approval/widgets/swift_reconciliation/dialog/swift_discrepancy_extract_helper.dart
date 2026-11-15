import 'package:file_picker/file_picker.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../providers/financial_approval_provider.dart';
import '../swift_reconciliation_common.dart';

/// Helper to handle SWIFT extraction from sample text, clipboard, or uploaded file.
class SwiftDiscrepancyExtractHelper {
  static Future<void> handleSampleExtract({
    required WidgetRef ref,
    required int targetPaymentId,
    required void Function(Map<String, dynamic> data) onExtracted,
  }) async {
    final res = await ref.read(paymentRequestsProvider.notifier).smartExtractSwift(
          rawText: kSampleSwiftMT103,
          targetPaymentId: targetPaymentId,
        );
    if (res['success'] == true && res['parsed_swift'] != null) {
      onExtracted(res['parsed_swift'] as Map<String, dynamic>);
    }
  }

  static Future<void> handlePasteExtract({
    required WidgetRef ref,
    required int targetPaymentId,
    required void Function(Map<String, dynamic> data) onExtracted,
  }) async {
    final data = await Clipboard.getData(Clipboard.kTextPlain);
    if (data != null && data.text != null && data.text!.isNotEmpty) {
      final res = await ref.read(paymentRequestsProvider.notifier).smartExtractSwift(
            rawText: data.text!,
            targetPaymentId: targetPaymentId,
          );
      if (res['success'] == true && res['parsed_swift'] != null) {
        onExtracted(res['parsed_swift'] as Map<String, dynamic>);
      }
    }
  }

  static Future<void> handleUploadExtract({
    required WidgetRef ref,
    required int targetPaymentId,
    required void Function(Map<String, dynamic> data) onExtracted,
  }) async {
    final result = await FilePicker.pickFiles(
      type: FileType.custom,
      allowedExtensions: [
        'pdf', 'docx', 'doc', 'xlsx', 'xls', 'csv',
        'jpg', 'jpeg', 'png', 'webp', 'bmp', 'txt'
      ],
      withData: true,
    );
    if (result != null && result.files.isNotEmpty) {
      final f = result.files.first;
      if (f.bytes != null) {
        final res = await ref
            .read(paymentRequestsProvider.notifier)
            .smartExtractSwiftFromFile(
              fileBytes: f.bytes!,
              filename: f.name,
              targetPaymentId: targetPaymentId,
            );
        if (res['success'] == true && res['parsed_swift'] != null) {
          onExtracted(res['parsed_swift'] as Map<String, dynamic>);
        }
      }
    }
  }
}
