import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/localization/app_localizations_ar.dart';
import 'package:frontend/core/localization/app_localizations_en.dart';
import 'package:frontend/core/network/api_client.dart';
import 'package:frontend/features/transport_locations/models/transport_location_model.dart';
import 'package:frontend/features/transport_locations/providers/transport_locations_provider.dart';
import 'package:frontend/features/transport_locations/widgets/transport_location_form_dialog.dart';

class _FakeTransportLocationsAdapter implements HttpClientAdapter {
  int postCalls = 0;

  @override
  void close({bool force = false}) {}

  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<List<int>>? requestStream,
    Future<void>? cancelFuture,
  ) async {
    if (options.method == 'GET' && options.path.endsWith('/transport-locations')) {
      return ResponseBody.fromString(
        '[]',
        200,
        headers: {Headers.contentTypeHeader: [Headers.jsonContentType]},
      );
    }
    if (options.method == 'POST' && options.path.endsWith('/transport-locations')) {
      postCalls += 1;
      return ResponseBody.fromString(
        '{"detail":"Transport location with UN/LOCODE \'EGALY\' already exists."}',
        400,
        headers: {Headers.contentTypeHeader: [Headers.jsonContentType]},
      );
    }
    return ResponseBody.fromString(
      '{}',
      404,
      headers: {Headers.contentTypeHeader: [Headers.jsonContentType]},
    );
  }
}

void main() {
  test(r'UN/LOCODE validator enforces strict 5-char ^[A-Z]{2}[A-Z2-9]{3}$ format', () {
    const l10n = AppLocalizationsEn();
    const ar = AppLocalizationsAr();

    expect(TransportLocationFormDialog.validateUnLocode('', l10n), l10n.requiredField);
    expect(TransportLocationFormDialog.validateUnLocode('EG', l10n), l10n.unLocodeInvalidFormat);
    expect(TransportLocationFormDialog.validateUnLocode('EGAL', l10n), l10n.unLocodeInvalidFormat);
    expect(TransportLocationFormDialog.validateUnLocode('EGALYY', l10n), l10n.unLocodeInvalidFormat);
    expect(TransportLocationFormDialog.validateUnLocode('12ALY', l10n), l10n.unLocodeInvalidFormat);
    expect(TransportLocationFormDialog.validateUnLocode('EG0LY', l10n), l10n.unLocodeInvalidFormat);
    expect(TransportLocationFormDialog.validateUnLocode('EG1LY', l10n), l10n.unLocodeInvalidFormat);
    expect(TransportLocationFormDialog.validateUnLocode('EG', ar), ar.unLocodeInvalidFormat);
    expect(ar.unLocodeInvalidFormat, isNotEmpty);

    expect(TransportLocationFormDialog.validateUnLocode('egaly', l10n), isNull);
    expect(TransportLocationFormDialog.validateUnLocode('CNSHA', l10n), isNull);
    expect(TransportLocationFormDialog.validateUnLocode('EGDK2', l10n), isNull);
  });

  test('TransportLocationsNotifier captures backend detail instead of swallowing errors', () async {
    final dio = Dio();
    dio.httpClientAdapter = _FakeTransportLocationsAdapter();
    final notifier = TransportLocationsNotifier(dio);
    addTearDown(notifier.dispose);

    await Future<void>.delayed(Duration.zero);

    final ok = await notifier.createLocation(
      TransportLocationModel(
        unLocode: 'EGALY',
        locationName: 'Alexandria Port',
        locationType: 'Sea Port',
        country: 'Egypt',
        city: 'Alexandria',
      ),
    );

    expect(ok, isFalse);
    expect(notifier.lastError, contains('EGALY'));
    expect(notifier.lastError, contains('already exists'));
  });

  testWidgets('TransportLocationFormDialog surfaces duplicate error banner and SnackBar', (tester) async {
    final adapter = _FakeTransportLocationsAdapter();
    final dio = Dio();
    dio.httpClientAdapter = adapter;

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          dioProvider.overrideWithValue(dio),
        ],
        child: MaterialApp(
          home: AppLocalizationsProvider(
            locale: const Locale('en'),
            child: Scaffold(
              body: Consumer(
                builder: (context, ref, _) => ElevatedButton(
                  onPressed: () => TransportLocationFormDialog.show(context, ref),
                  child: const Text('Open'),
                ),
              ),
            ),
          ),
        ),
      ),
    );

    await tester.tap(find.text('Open'));
    await tester.pumpAndSettle();

    final fields = find.byType(TextFormField);
    await tester.enterText(fields.at(0), 'egaly');
    await tester.enterText(fields.at(1), 'Alexandria Port');
    await tester.enterText(fields.at(2), 'Egypt');
    await tester.enterText(fields.at(3), 'Alexandria');

    await tester.tap(find.widgetWithText(ElevatedButton, 'Create Location'));
    await tester.pumpAndSettle();

    expect(adapter.postCalls, 1);
    expect(find.textContaining("already exists"), findsWidgets);
    expect(find.byType(SnackBar), findsOneWidget);
  });
}
