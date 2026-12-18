import 'package:dio/dio.dart';

import '../constants/api_constants.dart';

class AgentBookingFailure implements Exception {
  final String message;
  const AgentBookingFailure(this.message);
}

typedef _Record = Map<String, dynamic>;

/// Use the same allocation, confirmation and read-back contracts as the booking screen.
class AgentBookingService {
  final Dio _dio;
  AgentBookingService(this._dio);

  String get _bookings => '${ApiConstants.baseUrl}/freight-booking';
  String get _reviews => '${ApiConstants.baseUrl}/import-documentation/draft-bl';

  Future<List<_Record>> _forFile(String url, int fileId) async {
    final response = await _dio.get<List<dynamic>>(
      url,
      queryParameters: {'import_file_id': fileId},
    );
    final rows = response.data;
    if (rows == null || rows.any((row) => row is! _Record || row['import_file_id'] != fileId)) {
      throw const AgentBookingFailure('تعذر التحقق من سجلات ملف الشحنة المطلوب.');
    }
    return rows.cast<_Record>();
  }

  Future<_Record> _createDraft(int fileId) async {
    final cargo = await _forFile('${ApiConstants.baseUrl}/cargo-shipping', fileId);
    const missing = AgentBookingFailure('يلزم تخصيص حاويات الشحنة الكاملة أولاً لإنشاء الحجز.');
    if (cargo.length != 1 || cargo.single['shipment_type'] != 'FCL') throw missing;
    final loading = cargo.single['containers_loading_data'];
    if (loading is! List || loading.isEmpty) throw missing;

    final allocations = <_Record>[];
    for (final item in loading) {
      if (item is! _Record) throw missing;
      final type = item['container_type']?.toString().trim();
      final number = item['container_no']?.toString().trim();
      final seal = item['seal_no']?.toString().trim();
      final quantity = item['quantity'];
      if (type == null ||
          type.isEmpty ||
          number == null ||
          number.isEmpty ||
          quantity is! num ||
          quantity <= 0) {
        throw missing;
      }
      allocations.add({
        'container_type': type,
        'quantity': quantity,
        'container_numbers': [number],
        'seal_numbers': [if (seal != null && seal.isNotEmpty) seal],
      });
    }
    final draft = await _dio.post<_Record>(_bookings, data: {
      'import_file_id': fileId,
      'shipment_type': 'Ocean FCL',
      'containers_data': allocations,
    });
    if (draft.data?['import_file_id'] != fileId || draft.data?['booking_id'] is! int) {
      throw const AgentBookingFailure('تعذر التحقق من إنشاء حجز الشحنة.');
    }
    return draft.data!;
  }

  Future<({_Record? before, _Record booking, String? houseBl})> save(
      int fileId, String number, String? house) async {
    if (number.isEmpty) throw const AgentBookingFailure('رقم الحجز مطلوب.');
    final bookings = await _forFile(_bookings, fileId);
    if (bookings.length > 1) {
      throw const AgentBookingFailure('يوجد أكثر من حجز للملف. يرجى مراجعة الحجز المطلوب.');
    }
    final before = bookings.firstOrNull;
    final booking = before ?? await _createDraft(fileId);
    final id = booking['booking_id'] as int;
    if (booking['status'] != 'Confirmed' || booking['booking_confirmation_no'] != number) {
      // Only the server can advance the booking and enforce the payment and permission gates.
      await _dio.post('$_bookings/$id/confirm', data: {'booking_confirmation_no': number});
    }
    final saved = (await _forFile(_bookings, fileId)).where((row) => row['booking_id'] == id).firstOrNull;
    if (saved == null || saved['status'] != 'Confirmed' || saved['booking_confirmation_no'] != number) {
      throw const AgentBookingFailure('فشل التحقق من حالة الحجز ورقم التأكيد بعد الحفظ.');
    }
    // A booking reference is not evidence of a House B/L number.
    final verifiedHouse =
        house == null || house.isEmpty ? null : await _saveHouseBl(fileId, id, number, house);
    return (before: before, booking: saved, houseBl: verifiedHouse);
  }

  Future<String> _saveHouseBl(int fileId, int id, String number, String house) async {
    final current = (await _forFile(_reviews, fileId)).firstOrNull;
    final fields = {'booking_no': number, 'hbl_no': house, 'draft_bl_number': house};
    final int reviewId;
    if (current == null) {
      final created = await _dio.post<_Record>(_reviews, data: {
        ...fields,
        'import_file_id': fileId,
        'booking_id': id,
        'draft_source': 'AI_Agent',
        'is_draft': true,
      });
      reviewId = created.data!['bl_review_id'] as int;
    } else {
      reviewId = current['bl_review_id'] as int;
      if (current['booking_id'] != null && current['booking_id'] != id) {
        throw const AgentBookingFailure('مسودة البوليصة مرتبطة بحجز مختلف.');
      }
      if (current['booking_no'] != number || current['hbl_no'] != house) {
        await _dio.put('$_reviews/$reviewId', data: fields);
      }
    }
    final saved =
        (await _forFile(_reviews, fileId)).where((row) => row['bl_review_id'] == reviewId).firstOrNull;
    if (saved == null || saved['booking_no'] != number || saved['hbl_no'] != house) {
      throw const AgentBookingFailure('تم تأكيد الحجز لكن فشل التحقق من رقم البوليصة الهاوس بعد الحفظ.');
    }
    return saved['hbl_no'] as String;
  }
}
