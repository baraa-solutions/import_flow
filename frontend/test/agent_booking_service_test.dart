import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/services/ai_agent_tool_executor.dart';

void main() {
  late AiAgentToolExecutor executor;
  late List<RequestOptions> requests;
  late List<Map<String, dynamic>> cargo;
  late Map<String, dynamic>? booking;
  late Map<String, dynamic>? review;
  late bool persistHouse;
  late bool confirm;

  setUp(() {
    requests = [];
    booking = null;
    review = null;
    persistHouse = true;
    confirm = true;
    cargo = [
      {
        'import_file_id': 4,
        'shipment_type': 'FCL',
        'containers_loading_data': [
          {'container_type': '20GP', 'container_no': 'C1', 'seal_no': 'S1', 'quantity': 1},
          {'container_type': '40HC', 'container_no': 'C2', 'quantity': 1},
        ],
      },
    ];
    final dio = Dio();
    dio.interceptors.add(InterceptorsWrapper(onRequest: (req, handler) {
      requests.add(req);
      void reply(Object data) => handler.resolve(Response(requestOptions: req, data: data, statusCode: 200));
      if (req.method == 'GET') {
        expect(req.queryParameters['import_file_id'], 4);
        if (req.path.endsWith('/cargo-shipping')) return reply(cargo);
        if (req.path.endsWith('/freight-booking')) return reply([if (booking != null) booking!]);
        if (req.path.endsWith('/draft-bl')) return reply([if (review != null) review!]);
      }
      if (req.method == 'POST' && req.path.endsWith('/freight-booking')) {
        booking = {'import_file_id': 4, 'booking_id': 7, 'status': 'Draft'};
        return reply(booking!);
      }
      if (req.method == 'POST' && req.path.endsWith('/freight-booking/7/confirm')) {
        booking = {
          ...booking!,
          'booking_confirmation_no': req.data['booking_confirmation_no'],
          if (confirm) 'status': 'Confirmed'
        };
        return reply(booking!);
      }
      if (req.method == 'POST' && req.path.endsWith('/draft-bl')) {
        review = {...req.data as Map<String, dynamic>, 'bl_review_id': 9, if (!persistHouse) 'hbl_no': null};
        return reply(review!);
      }
      fail('Unexpected request ${req.method} ${req.path}');
    }));
    executor = AiAgentToolExecutor(dio: dio);
  });

  test('copies each real allocation and confirms the draft before linking House B/L', () async {
    final result = await executor.createOrUpdateBooking(importFileId: 4, bookingNo: 'B1', houseBlNo: 'H1');
    final writes = requests.where((req) => req.method != 'GET').toList();
    expect(writes, hasLength(3));
    expect(writes.first.data, {
      'import_file_id': 4,
      'shipment_type': 'Ocean FCL',
      'containers_data': [
        {
          'container_type': '20GP',
          'quantity': 1,
          'container_numbers': ['C1'],
          'seal_numbers': ['S1']
        },
        {
          'container_type': '40HC',
          'quantity': 1,
          'container_numbers': ['C2'],
          'seal_numbers': []
        },
      ],
    });
    expect(writes[1].data, {'booking_confirmation_no': 'B1'});
    expect(writes.last.data['booking_id'], 7);
    expect(result['verified'], isTrue);
    expect(result['house_bl_no'], 'H1');
    expect(executor.auditTrail.single.verified, isTrue);
  });

  test('does not fabricate a container when allocation is missing', () async {
    cargo.single['containers_loading_data'] = [];
    final result = await executor.createOrUpdateBooking(importFileId: 4, bookingNo: 'B1');
    expect(result['verified'], isFalse);
    expect(requests.every((req) => req.method == 'GET'), isTrue);
    expect(executor.auditTrail.single.verified, isFalse);
  });

  test('unconfirmed read-back blocks downstream B/L writes', () async {
    confirm = false;
    final result = await executor.createOrUpdateBooking(importFileId: 4, bookingNo: 'B1', houseBlNo: 'H1');
    expect(result['verified'], isFalse);
    expect(review, isNull);
  });

  test('does not substitute the input for a missing House B/L on read-back', () async {
    persistHouse = false;
    final result = await executor.createOrUpdateBooking(importFileId: 4, bookingNo: 'B1', houseBlNo: 'H1');
    expect(result['verified'], isFalse);
    expect(result['success'], isFalse);
    expect(executor.auditTrail.single.verified, isFalse);
  });

  test('repeating a confirmation without House B/L does not change documents or repeat side effects',
      () async {
    booking = {'booking_id': 7, 'import_file_id': 4, 'booking_confirmation_no': 'B1', 'status': 'Confirmed'};
    final result = await executor.createOrUpdateBooking(importFileId: 4, bookingNo: 'B1');
    expect(result['verified'], isTrue);
    expect(result['house_bl_no'], isNull);
    expect(requests.every((req) => req.method == 'GET' && req.path.endsWith('/freight-booking')), isTrue);
  });
}
