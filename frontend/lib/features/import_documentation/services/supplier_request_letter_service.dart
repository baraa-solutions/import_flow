import 'dart:io';
import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import '../models/supplier_request_letter_model.dart';

class SupplierRequestLetterService {
  static const Set<String> _allowedSchemes = {'mailto', 'http', 'https'};

  /// Fetches the readiness and tracking status for requesting final original documents.
  static Future<SupplierRequestStatusModel> fetchStatus(Dio dio, int importFileId) async {
    final response = await dio.get('/formal-letters/supplier-request-status/$importFileId');
    return SupplierRequestStatusModel.fromJson(response.data as Map<String, dynamic>);
  }

  /// Generates the formal letter record and text for the supplier originals request.
  static Future<Map<String, dynamic>> generateLetter(
    Dio dio, {
    required int importFileId,
    bool includeArabicCopy = true,
    String? dispatchDeadline,
    String? courierAddress,
    String? courierContact,
    String? courierPhone,
    String? customNotes,
  }) async {
    final payload = <String, dynamic>{
      'import_file_id': importFileId,
      'template_type': 'supplier_final_originals_request',
      'include_arabic_copy': includeArabicCopy,
      'dispatch_deadline': dispatchDeadline,
      'courier_address': courierAddress,
      'courier_contact': courierContact,
      'courier_phone': courierPhone,
      'custom_notes': customNotes,
    };
    final response = await dio.post('/formal-letters/generate', data: payload);
    return response.data as Map<String, dynamic>;
  }

  /// Marks the request as sent, recording sent date and method, and links to follow-up SmartTask.
  static Future<SupplierRequestStatusModel> markSent(Dio dio, MarkSupplierRequestSentModel model) async {
    final response = await dio.post(
      '/formal-letters/mark-supplier-request-sent',
      data: model.toJson(),
    );
    return SupplierRequestStatusModel.fromJson(response.data as Map<String, dynamic>);
  }

  /// Opens the mailto URL with the local mail client on Windows or OS handler.
  static Future<void> launchMailto(String mailtoUrl) async {
    try {
      final trimmed = mailtoUrl.trim();
      final uri = Uri.tryParse(trimmed);
      if (uri == null || !_allowedSchemes.contains(uri.scheme)) return;
      if (Platform.isWindows) {
        await Process.start('explorer.exe', [trimmed]);
      }
    } catch (e) {
      debugPrint('Error launching mailto: $e');
    }
  }
}
