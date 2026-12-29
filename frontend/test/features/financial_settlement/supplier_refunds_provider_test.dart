import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/network/api_client.dart';
import 'package:frontend/features/financial_settlement/providers/supplier_refunds_provider.dart';

class _StubAdapter implements HttpClientAdapter {
  final List<RequestOptions> requests = [];
  int postStatus = 200;
  Object? postBody;

  @override
  void close({bool force = false}) {}

  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) async {
    requests.add(options);
    if (options.method == 'GET') {
      return ResponseBody.fromString(
        jsonEncode(<dynamic>[]),
        200,
        headers: {
          Headers.contentTypeHeader: ['application/json'],
        },
      );
    }
    return ResponseBody.fromString(
      jsonEncode(postBody ?? _refundJson(status: 'RECEIVED')),
      postStatus,
      headers: {
        Headers.contentTypeHeader: ['application/json'],
      },
    );
  }
}

Map<String, dynamic> _refundJson({required String status, String? closedDate}) {
  return {
    'refund_id': 7,
    'refund_code': 'REF-2026-007',
    'import_file_id': 12,
    'swift_reference_no': 'SW-7',
    'amount': 500.0,
    'currency': 'USD',
    'status': status,
    'received_amount': 500.0,
    'received_date': '2026-12-29',
    'closed_date': closedDate,
    'is_active': true,
  };
}

ProviderContainer _container(_StubAdapter adapter) {
  final dio = Dio(BaseOptions(baseUrl: 'http://stub'))..httpClientAdapter = adapter;
  final c = ProviderContainer(overrides: [dioProvider.overrideWithValue(dio)]);
  addTearDown(c.dispose);
  return c;
}

Future<void> _waitForInitialLoad(ProviderContainer c, {int maxAttempts = 50}) async {
  for (var i = 0; i < maxAttempts; i++) {
    if (!c.read(supplierRefundsProvider).isLoading) return;
    await Future<void>.delayed(const Duration(milliseconds: 5));
  }
  fail('supplierRefundsProvider remained loading after $maxAttempts attempts');
}

void main() {
  test('receiveRefund posts receipt fields without obsolete close_refund flag and reloads list', () async {
    final adapter = _StubAdapter()..postBody = _refundJson(status: 'RECEIVED');
    final c = _container(adapter);
    final notifier = c.read(supplierRefundsProvider.notifier);
    await _waitForInitialLoad(c);
    adapter.requests.clear();

    final updated = await notifier.receiveRefund(
      7,
      receivedAmount: 500.0,
      receivedDate: '2026-12-29',
      notes: 'Wire received',
    );

    final post = adapter.requests.firstWhere((r) => r.method == 'POST');
    expect(post.path, endsWith('/supplier-refunds/7/receive'));
    final data = Map<String, dynamic>.from(post.data as Map);
    expect(data.containsKey('close_refund'), isFalse);
    expect(data['received_amount'], 500.0);
    expect(data['received_date'], '2026-12-29');
    expect(data['notes'], 'Wire received');
    expect(updated.status, 'RECEIVED');
    expect(adapter.requests.last.method, 'GET');
    expect(adapter.requests.last.path, endsWith('/supplier-refunds'));
  });

  test('receiveRefund and closeRefund omit empty notes string', () async {
    final adapter = _StubAdapter()..postBody = _refundJson(status: 'RECEIVED');
    final c = _container(adapter);
    final notifier = c.read(supplierRefundsProvider.notifier);
    await _waitForInitialLoad(c);
    adapter.requests.clear();

    await notifier.receiveRefund(7, receivedAmount: 500.0, notes: '');
    final receivePost = adapter.requests.firstWhere((r) => r.method == 'POST');
    final receiveData = Map<String, dynamic>.from(receivePost.data as Map);
    expect(receiveData.containsKey('notes'), isFalse);
    expect(receiveData.containsKey('close_refund'), isFalse);
    expect(receiveData.containsKey('received_date'), isFalse);
    expect(receiveData['received_amount'], 500.0);

    adapter.requests.clear();
    adapter.postBody = _refundJson(status: 'CLOSED', closedDate: '2026-12-29');
    await notifier.closeRefund(7, notes: '');
    final closePost = adapter.requests.firstWhere((r) => r.method == 'POST');
    expect(closePost.path, endsWith('/supplier-refunds/7/close'));
    expect(closePost.data, isNull);
  });

  test('closeRefund posts to /close and reloads list on success', () async {
    final adapter = _StubAdapter()..postBody = _refundJson(status: 'CLOSED', closedDate: '2026-12-29');
    final c = _container(adapter);
    final notifier = c.read(supplierRefundsProvider.notifier);
    await _waitForInitialLoad(c);
    adapter.requests.clear();

    final closed = await notifier.closeRefund(7, notes: 'Final close');

    final post = adapter.requests.firstWhere((r) => r.method == 'POST');
    expect(post.path, endsWith('/supplier-refunds/7/close'));
    expect(post.data, {'notes': 'Final close'});
    expect(closed.status, 'CLOSED');
    expect(adapter.requests.last.method, 'GET');
  });

  test('closeRefund propagates 422 settlement/approval errors without reloading list', () async {
    for (final errorCode in ['SUPPLIER_REFUND_SETTLEMENT_REQUIRED', 'SUPPLIER_REFUND_APPROVAL_REQUIRED']) {
      final adapter = _StubAdapter();
      final c = _container(adapter);
      final notifier = c.read(supplierRefundsProvider.notifier);
      await _waitForInitialLoad(c);
      adapter.requests.clear();
      adapter
        ..postStatus = 422
        ..postBody = {
          'detail': {'code': errorCode, 'message': 'Blocked by D02'},
        };

      await expectLater(
        notifier.closeRefund(7),
        throwsA(
          isA<DioException>()
              .having((e) => e.response?.statusCode, 'statusCode', 422)
              .having(
                (e) => ((e.response?.data as Map)['detail'] as Map)['code'],
                'detail.code',
                errorCode,
              ),
        ),
      );
      expect(adapter.requests.where((r) => r.method == 'GET'), isEmpty);
      expect(adapter.requests.single.data, isNull);
    }
  });
}
