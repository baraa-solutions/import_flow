import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/constants/api_constants.dart';
import 'package:frontend/features/import_documentation/widgets/smart_extractor/smart_extractor_service.dart';
import 'package:frontend/features/smart_document_upload/providers/smart_document_upload_provider.dart';
import 'package:frontend/features/smart_document_upload/services/smart_document_upload_service.dart';

void main() {
  const sampleInvoiceData = <String, dynamic>{
    'invoice_number': 'INV-2026-001',
    'total_amount': 12500.0,
    'gross_weight_kg': 1000.0,
  };

  const sampleBlData = <String, dynamic>{
    'bl_number': 'BL-2026-001',
    'gross_weight_kg': 1005.0,
    'container_count': 1,
  };

  const mockCrossCheckResponse = <String, dynamic>{
    'has_discrepancies': false,
    'discrepancies': <dynamic>[],
    'summary': 'All fields match',
  };

  group('SmartDocumentUploadService.crossCheckInvoiceVsBL', () {
    test(
        'POSTs invoice_data and bl_data without weight_tolerance_pct and returns response map',
        () async {
      String? capturedMethod;
      String? capturedPath;
      Map<String, dynamic>? capturedBody;

      final dio = Dio();
      dio.interceptors.add(
        InterceptorsWrapper(
          onRequest: (options, handler) {
            capturedMethod = options.method;
            capturedPath = options.path;
            capturedBody = options.data is Map<String, dynamic>
                ? Map<String, dynamic>.from(options.data as Map<String, dynamic>)
                : null;
            return handler.resolve(
              Response(
                requestOptions: options,
                statusCode: 200,
                data: Map<String, dynamic>.from(mockCrossCheckResponse),
              ),
            );
          },
        ),
      );

      final service = SmartDocumentUploadService(dio);
      final result = await service.crossCheckInvoiceVsBL(
        invoiceData: sampleInvoiceData,
        blData: sampleBlData,
      );

      expect(capturedMethod, equals('POST'));
      expect(
        capturedPath,
        equals('${ApiConstants.smartDocumentUpload}/cross-check/invoice-vs-bl'),
      );
      expect(capturedBody, isNotNull);
      expect(capturedBody!.containsKey('weight_tolerance_pct'), isFalse);
      expect(capturedBody!.keys.toSet(), equals({'invoice_data', 'bl_data'}));
      expect(capturedBody!['invoice_data'], equals(sampleInvoiceData));
      expect(capturedBody!['bl_data'], equals(sampleBlData));
      expect(result, equals(mockCrossCheckResponse));
    });
  });

  group('SmartDocumentUploadNotifier.crossCheckInvoiceVsBL', () {
    Dio buildNotifierDio({required bool failCrossCheck, void Function(RequestOptions)? onCrossCheck}) {
      final dio = Dio();
      dio.interceptors.add(
        InterceptorsWrapper(
          onRequest: (options, handler) {
            if (options.path.endsWith('/sessions')) {
              return handler.resolve(
                Response(
                  requestOptions: options,
                  statusCode: 200,
                  data: <dynamic>[],
                ),
              );
            }
            if (options.path.endsWith('/modules')) {
              return handler.resolve(
                Response(
                  requestOptions: options,
                  statusCode: 200,
                  data: <String, dynamic>{'supported_modules': <dynamic>[]},
                ),
              );
            }
            if (options.path.endsWith('/cross-check/invoice-vs-bl')) {
              onCrossCheck?.call(options);
              if (failCrossCheck) {
                return handler.reject(
                  DioException(
                    requestOptions: options,
                    type: DioExceptionType.badResponse,
                    response: Response(
                      requestOptions: options,
                      statusCode: 500,
                      data: <String, dynamic>{'detail': 'Cross-check failed'},
                    ),
                    error: 'Cross-check failed',
                  ),
                );
              }
              return handler.resolve(
                Response(
                  requestOptions: options,
                  statusCode: 200,
                  data: Map<String, dynamic>.from(mockCrossCheckResponse),
                ),
              );
            }
            return handler.reject(
              DioException(
                requestOptions: options,
                type: DioExceptionType.unknown,
                error: 'Unexpected path: ${options.path}',
              ),
            );
          },
        ),
      );
      return dio;
    }

    test('delegates to service without weight_tolerance_pct and returns response map on success',
        () async {
      String? capturedPath;
      Map<String, dynamic>? capturedBody;

      final dio = buildNotifierDio(
        failCrossCheck: false,
        onCrossCheck: (options) {
          capturedPath = options.path;
          capturedBody = options.data is Map<String, dynamic>
              ? Map<String, dynamic>.from(options.data as Map<String, dynamic>)
              : null;
        },
      );

      final service = SmartDocumentUploadService(dio);
      final notifier = SmartDocumentUploadNotifier(service);
      addTearDown(notifier.dispose);
      await Future<void>.delayed(Duration.zero);

      final result = await notifier.crossCheckInvoiceVsBL(
        invoiceData: sampleInvoiceData,
        blData: sampleBlData,
      );

      expect(
        capturedPath,
        equals('${ApiConstants.smartDocumentUpload}/cross-check/invoice-vs-bl'),
      );
      expect(capturedBody, isNotNull);
      expect(capturedBody!.containsKey('weight_tolerance_pct'), isFalse);
      expect(capturedBody!.keys.toSet(), equals({'invoice_data', 'bl_data'}));
      expect(capturedBody!['invoice_data'], equals(sampleInvoiceData));
      expect(capturedBody!['bl_data'], equals(sampleBlData));
      expect(result, equals(mockCrossCheckResponse));
      expect(notifier.state.errorMessage, isNull);
    });

    test('sets state.errorMessage and returns null when Dio throws', () async {
      final dio = buildNotifierDio(failCrossCheck: true);
      final service = SmartDocumentUploadService(dio);
      final notifier = SmartDocumentUploadNotifier(service);
      addTearDown(notifier.dispose);
      await Future<void>.delayed(Duration.zero);

      final result = await notifier.crossCheckInvoiceVsBL(
        invoiceData: sampleInvoiceData,
        blData: sampleBlData,
      );

      expect(result, isNull);
      expect(notifier.state.errorMessage, isNotNull);
      expect(notifier.state.errorMessage, isNotEmpty);
    });
  });

  group('SmartExtractorService.crossCheckInvoiceVsBL', () {
    test('POSTs invoice_data and bl_data without weight_tolerance_pct', () async {
      String? capturedMethod;
      String? capturedPath;
      Map<String, dynamic>? capturedBody;

      final dio = Dio();
      dio.interceptors.add(
        InterceptorsWrapper(
          onRequest: (options, handler) {
            capturedMethod = options.method;
            capturedPath = options.path;
            capturedBody = options.data is Map<String, dynamic>
                ? Map<String, dynamic>.from(options.data as Map<String, dynamic>)
                : null;
            return handler.resolve(
              Response(
                requestOptions: options,
                statusCode: 200,
                data: Map<String, dynamic>.from(mockCrossCheckResponse),
              ),
            );
          },
        ),
      );

      final result = await SmartExtractorService.crossCheckInvoiceVsBL(
        dio: dio,
        invoiceData: sampleInvoiceData,
        blData: sampleBlData,
      );

      expect(capturedMethod, equals('POST'));
      expect(
        capturedPath,
        equals('${ApiConstants.smartDocumentUpload}/cross-check/invoice-vs-bl'),
      );
      expect(capturedBody, isNotNull);
      expect(capturedBody!.containsKey('weight_tolerance_pct'), isFalse);
      expect(capturedBody!.keys.toSet(), equals({'invoice_data', 'bl_data'}));
      expect(capturedBody!['invoice_data'], equals(sampleInvoiceData));
      expect(capturedBody!['bl_data'], equals(sampleBlData));
      expect(result, equals(mockCrossCheckResponse));
    });
  });
}
