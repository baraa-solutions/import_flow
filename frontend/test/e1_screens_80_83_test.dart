import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/network/api_client.dart';
import 'package:frontend/core/theme/app_theme.dart';
import 'package:frontend/core/theme/density_provider.dart';
import 'package:frontend/features/container_tracking/container_tracking_board_screen.dart';
import 'package:frontend/features/container_tracking/widgets/container_tracker_table.dart';
import 'package:frontend/features/customs_regimes/customs_regimes_screen.dart';
import 'package:frontend/features/customs_regimes/widgets/guarantee_bond_tracking_table.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';
import 'package:frontend/features/import_files/providers/import_files_provider.dart';
import 'package:frontend/features/multimodal_freight/multimodal_freight_screen.dart';
import 'package:frontend/features/split_shipments/split_shipments_screen.dart';
import 'package:frontend/features/split_shipments/widgets/prorated_cost_pool_dialog.dart';
import 'package:frontend/features/split_shipments/widgets/unallocated_po_items_table.dart';

class _FakeImportFilesNotifier extends ImportFilesNotifier {
  final List<ImportFileModel> files;
  _FakeImportFilesNotifier(this.files) : super(Dio()) {
    state = AsyncValue.data(files);
  }

  @override
  Future<void> fetchImportFiles({
    bool includeInactive = false,
    String? search,
    int? companyId,
    int? supplierId,
    String? status,
    String? owner,
  }) async {
    state = AsyncValue.data(files);
  }
}

ImportFileModel _sampleFile() => ImportFileModel(
      importFileId: 77,
      importFileCode: 'IMP-2026-0077',
      companyId: 1,
      companyName: 'Importer Co',
      supplierId: 2,
      supplierName: 'Supplier Co',
      shipmentMode: 'Sea FCL',
      incotermCode: 'CFR',
      priority: 'Normal',
      shipmentCategory: 'Commercial',
      status: 'Active',
      owner: 'Admin',
      progressPercent: 0.0,
      estimatedCost: 0.0,
      estimatedCostCurrency: 'USD',
      currentModule: 'Split',
      currentStage: 'Draft',
      nextAction: '',
      invoicesData: const [],
      packingListsData: const [],
      projectIds: const [],
      skippedStages: const [],
      createdAt: '2026-11-01T00:00:00Z',
      updatedAt: '2026-11-01T00:00:00Z',
    );

Dio _mockDio() {
  final dio = Dio(BaseOptions(baseUrl: 'http://test.local'));
  dio.interceptors.add(
    InterceptorsWrapper(
      onRequest: (options, handler) {
        final path = options.path;
        Object data = <String, dynamic>{};

        if (path.contains('/container-tracking/')) {
          data = {
            'total': 6,
            'on_vessel_count': 2,
            'discharged_count': 2,
            'gate_out_held_count': 1,
            'returned_empty_count': 1,
            'damaged_count': 0,
            'total_demurrage_accrued': 450.0,
            'items': List.generate(
              6,
              (i) => {
                'id': i + 1,
                'container_number': 'MSKU123456$i',
                'seal_number': 'SEAL-00$i',
                'iso_type': '40HC',
                'gross_weight': 24000.0,
                'vgm_weight': 24200.0,
                'discharge_date': '2026-10-01',
                'status': i == 0 ? 'DISCHARGED' : 'ON_VESSEL',
                'shipment_id': 77,
                'demurrage_charges': [
                  {
                    'id': i + 1,
                    'container_id': i + 1,
                    'free_time_days': 14,
                    'free_time_end_date': '2026-10-15',
                    'daily_demurrage_rate': 50.0,
                    'days_overdue': 3,
                    'total_demurrage_amount': 150.0,
                    'currency': 'USD',
                  }
                ],
              },
            ),
          };
        } else if (path.endsWith('/unallocated-po-items')) {
          data = {
            'shipment_id': 77,
            'bl_number': 'MSCU7700001',
            'total': 5,
            'items': List.generate(
              5,
              (i) => {
                'po_item_id': 500 + i,
                'po_id': 50,
                'po_number': 'PO-REAL-770$i',
                'item_sku': 'SKU-REAL-$i',
                'item_name': 'Item $i',
                'unit_of_measure': 'PCS',
                'total_quantity': 40,
                'allocated_quantity': 10,
                'remaining_quantity': 30,
              },
            ),
          };
        } else if (path.endsWith('/allocations')) {
          data = {
            'total': 4,
            'items': List.generate(
              4,
              (i) => {
                'id': i + 1,
                'shipment_id': 77,
                'parent_bl_number': 'MSCU7700001',
                'split_bl_number': 'MSCU7700001-$i',
                'po_id': 50,
                'po_item_id': 500 + i,
                'item_sku': 'SKU-REAL-$i',
                'allocated_quantity': 10,
                'total_item_quantity': 40,
                'allocation_ratio': 0.25,
                'prorated_customs_cost': 1000,
                'prorated_freight_cost': 500,
                'currency': 'EGP',
              },
            ),
          };
        } else if (path.contains('/multimodal-freight/')) {
          data = {
            'total': 3,
            'air_count': 1,
            'lcl_count': 1,
            'roro_count': 1,
            'bulk_count': 0,
            'total_estimated_charges': 6500.0,
            'items': [
              {
                'id': 1,
                'shipment_id': 77,
                'transport_mode': 'AIR',
                'awb_number': '077-12345678',
                'airline_code': 'MS',
                'flight_number': 'MS777',
                'terminal_handling_charges': 1500.0,
                'lcl_cbm': 0.0,
                'lcl_rate_per_cbm': 0.0,
                'lcl_cfs_fee': 0.0,
                'roro_dimensions_cbm': 0.0,
                'bulk_tonnage': 0.0,
                'calculated_subtotal': 1500.0,
              },
              {
                'id': 2,
                'shipment_id': 77,
                'transport_mode': 'LCL',
                'lcl_cbm': 12.0,
                'lcl_rate_per_cbm': 100.0,
                'lcl_cfs_fee': 300.0,
                'terminal_handling_charges': 0.0,
                'roro_dimensions_cbm': 0.0,
                'bulk_tonnage': 0.0,
                'calculated_subtotal': 1500.0,
              },
              {
                'id': 3,
                'shipment_id': 77,
                'transport_mode': 'RORO',
                'roro_vehicle_type': 'EXCAVATOR',
                'roro_dimensions_cbm': 45.0,
                'terminal_handling_charges': 0.0,
                'lcl_cbm': 0.0,
                'lcl_rate_per_cbm': 0.0,
                'lcl_cfs_fee': 0.0,
                'bulk_tonnage': 0.0,
                'calculated_subtotal': 3500.0,
              },
            ],
          };
        } else if (path.contains('/customs-regimes')) {
          data = {
            'items': List.generate(
              4,
              (i) => {
                'id': i + 1,
                'regime_code': 'REG-2026-00$i',
                'import_file_id': 77,
                'regime_type': 'TEMPORARY_ADMISSION',
                'status': 'ACTIVE',
                'guarantee_type': 'LETTER_OF_GUARANTEE',
                'guarantee_bank': 'NBE',
                'guarantee_reference': 'LG-$i',
                'guarantee_amount': 50000.0,
                'guarantee_currency': 'EGP',
                'guarantee_expiry_date': '2027-06-01',
                're_export_deadline': '2027-05-01',
                'drawback_refund_amount': 0.0,
                'is_settled': false,
                'days_until_re_export': 120,
                'is_expired': false,
                'guarantee_active': true,
              },
            ),
          };
        }

        handler.resolve(Response(requestOptions: options, statusCode: 200, data: data));
      },
    ),
  );
  return dio;
}

class _TestDensityNotifier extends DisplayDensityNotifier {
  _TestDensityNotifier(DisplayDensityMode initial) {
    state = initial;
  }

  @override
  Future<void> setDensity(DisplayDensityMode mode) async {
    state = mode;
  }
}

Future<ProviderContainer> _pumpScreen(
  WidgetTester tester,
  Widget screen, {
  required Size size,
  Locale locale = const Locale('ar'),
  DisplayDensityMode density = DisplayDensityMode.comfortable,
}) async {
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1.0;
  addTearDown(tester.view.reset);

  final container = ProviderContainer(
    overrides: [
      dioProvider.overrideWithValue(_mockDio()),
      importFilesProvider.overrideWith((_) => _FakeImportFilesNotifier([_sampleFile()])),
      displayDensityProvider.overrideWith((_) => _TestDensityNotifier(density)),
    ],
  );
  addTearDown(container.dispose);

  await tester.pumpWidget(
    UncontrolledProviderScope(
      container: container,
      child: MaterialApp(
        theme: AppTheme.lightTheme,
        home: AppLocalizationsProvider(
          locale: locale,
          child: Directionality(
            textDirection: locale.languageCode == 'ar' ? TextDirection.rtl : TextDirection.ltr,
            child: screen,
          ),
        ),
      ),
    ),
  );
  await tester.pumpAndSettle();
  return container;
}

void main() {
  for (final size in const [Size(1366, 768), Size(1024, 600)]) {
    final label = '${size.width.toInt()}x${size.height.toInt()}';

    group('Overflow checks @ $label', () {
      testWidgets('Screen 80 ContainerTrackingBoardScreen + dialogs/drawer render without overflow', (tester) async {
        await _pumpScreen(tester, const ContainerTrackingBoardScreen(shipmentId: 77), size: size);
        expect(find.byType(ContainerTrackerTable), findsOneWidget);

        // Open timeline endDrawer
        final timelineBtn = find.byIcon(Icons.timeline).first;
        await tester.ensureVisible(timelineBtn);
        await tester.tap(timelineBtn);
        await tester.pumpAndSettle();
        await tester.tap(find.byIcon(Icons.close).first);
        await tester.pumpAndSettle();

        // Open demurrage dialog
        final demurrageBtn = find.byIcon(Icons.attach_money).first;
        await tester.ensureVisible(demurrageBtn);
        await tester.tap(demurrageBtn);
        await tester.pumpAndSettle();
        await tester.tap(find.byIcon(Icons.close).first);
        await tester.pumpAndSettle();

        // Open add container dialog
        await tester.tap(find.byIcon(Icons.add).first);
        await tester.pumpAndSettle();
      });

      testWidgets('Screen 81 SplitShipmentsScreen + dialogs render without overflow', (tester) async {
        await _pumpScreen(tester, const SplitShipmentsScreen(shipmentId: 77), size: size);
        expect(find.byType(UnallocatedPoItemsTable), findsOneWidget);

        // Switch to tab 1 (Split B/L Form)
        await tester.tap(find.byIcon(Icons.call_split).first);
        await tester.pumpAndSettle();

        // Switch to tab 2 (Prorated Costs)
        await tester.tap(find.byIcon(Icons.pie_chart).first);
        await tester.pumpAndSettle();

        // Open prorated cost pool dialog
        final ctx = tester.element(find.byType(SplitShipmentsScreen));
        showProratedCostPoolDialog(ctx);
        await tester.pumpAndSettle();
      });

      testWidgets('Screen 82 MultimodalFreightScreen modes render without overflow', (tester) async {
        await _pumpScreen(tester, const MultimodalFreightScreen(shipmentId: 77), size: size);

        // LCL tab
        final lclChip = find.widgetWithIcon(ChoiceChip, Icons.inventory_2_outlined);
        await tester.ensureVisible(lclChip);
        await tester.tap(lclChip);
        await tester.pumpAndSettle();

        // RORO / BULK tab
        final roroChip = find.widgetWithIcon(ChoiceChip, Icons.directions_car);
        await tester.ensureVisible(roroChip);
        await tester.tap(roroChip);
        await tester.pumpAndSettle();
      });

      testWidgets('Screen 83 CustomsRegimesScreen + dialogs render without overflow', (tester) async {
        await _pumpScreen(tester, const CustomsRegimesScreen(importFileId: 77), size: size);
        expect(find.byType(GuaranteeBondTrackingTable), findsOneWidget);

        // Open Add Regime dialog
        await tester.tap(find.byIcon(Icons.add).first);
        await tester.pumpAndSettle();
        await tester.tap(find.text('إلغاء').last);
        await tester.pumpAndSettle();

        // Open Settle dialog
        final settleBtn = find.byIcon(Icons.check_circle_outline).first;
        await tester.ensureVisible(settleBtn);
        await tester.tap(settleBtn);
        await tester.pumpAndSettle();
        await tester.tap(find.text('إلغاء').last);
        await tester.pumpAndSettle();

        // Switch to Tab 2 (Re-export & Drawback)
        await tester.tap(find.byIcon(Icons.sync_alt_outlined).first);
        await tester.pumpAndSettle();
      });
    });
  }

  group('DisplayDensityMode reactivity', () {
    testWidgets('Screen 80 ContainerTrackerTable updates row heights on density change', (tester) async {
      final container = await _pumpScreen(
        tester,
        const ContainerTrackingBoardScreen(shipmentId: 77),
        size: const Size(1366, 768),
      );

      final comfortableTable = tester.widget<DataTable>(find.byType(DataTable));
      expect(comfortableTable.dataRowMinHeight, DisplayDensityMode.comfortable.tableRowHeight);

      await container.read(displayDensityProvider.notifier).setDensity(DisplayDensityMode.ultraCompact);
      await tester.pumpAndSettle();

      final ultraTable = tester.widget<DataTable>(find.byType(DataTable));
      expect(ultraTable.dataRowMinHeight, DisplayDensityMode.ultraCompact.tableRowHeight);
    });

    testWidgets('Screen 81 UnallocatedPoItemsTable updates row heights on density change', (tester) async {
      final container = await _pumpScreen(
        tester,
        const SplitShipmentsScreen(shipmentId: 77),
        size: const Size(1366, 768),
      );

      final comfortableTable = tester.widget<DataTable>(find.byType(DataTable));
      expect(comfortableTable.dataRowMinHeight, DisplayDensityMode.comfortable.tableRowHeight);

      await container.read(displayDensityProvider.notifier).setDensity(DisplayDensityMode.compact);
      await tester.pumpAndSettle();

      final compactTable = tester.widget<DataTable>(find.byType(DataTable));
      expect(compactTable.dataRowMinHeight, DisplayDensityMode.compact.tableRowHeight);
    });

    testWidgets('Screen 82 MultimodalFreightScreen updates padding on density change', (tester) async {
      final container = await _pumpScreen(
        tester,
        const MultimodalFreightScreen(shipmentId: 77),
        size: const Size(1366, 768),
      );

      final verticalScrollFinder = find.byWidgetPredicate(
        (w) => w is SingleChildScrollView && w.scrollDirection == Axis.vertical && w.padding != null,
      );
      final comfortableScroll = tester.widget<SingleChildScrollView>(verticalScrollFinder.first);
      expect(comfortableScroll.padding, DisplayDensityMode.comfortable.contentPadding);

      await container.read(displayDensityProvider.notifier).setDensity(DisplayDensityMode.compact);
      await tester.pumpAndSettle();

      final compactScroll = tester.widget<SingleChildScrollView>(verticalScrollFinder.first);
      expect(compactScroll.padding, DisplayDensityMode.compact.contentPadding);

      await container.read(displayDensityProvider.notifier).setDensity(DisplayDensityMode.ultraCompact);
      await tester.pumpAndSettle();

      final ultraScroll = tester.widget<SingleChildScrollView>(verticalScrollFinder.first);
      expect(ultraScroll.padding, DisplayDensityMode.ultraCompact.contentPadding);
    });

    testWidgets('Screen 83 GuaranteeBondTrackingTable updates row heights on density change', (tester) async {
      final container = await _pumpScreen(
        tester,
        const CustomsRegimesScreen(importFileId: 77),
        size: const Size(1366, 768),
      );

      final comfortableTable = tester.widget<DataTable>(find.byType(DataTable));
      expect(comfortableTable.dataRowMinHeight, DisplayDensityMode.comfortable.tableRowHeight);

      await container.read(displayDensityProvider.notifier).setDensity(DisplayDensityMode.ultraCompact);
      await tester.pumpAndSettle();

      final ultraTable = tester.widget<DataTable>(find.byType(DataTable));
      expect(ultraTable.dataRowMinHeight, DisplayDensityMode.ultraCompact.tableRowHeight);
    });
  });

  group('Existing l10n wiring in split_shipments', () {
    testWidgets('SplitShipmentsScreen uses existing l10n getters in English locale', (tester) async {
      await _pumpScreen(
        tester,
        const SplitShipmentsScreen(shipmentId: 77),
        size: const Size(1366, 768),
        locale: const Locale('en'),
      );

      expect(find.text('Refresh'), findsOneWidget);
      expect(find.text('PO Number'), findsOneWidget);
      expect(find.text('Ordered Qty'), findsOneWidget);
      expect(find.text('Actions'), findsOneWidget);
    });
  });

  group('Directional LTR and RTL rendering', () {
    testWidgets('Screen 80 ContainerTrackingBoardScreen renders in LTR without overflow', (tester) async {
      await _pumpScreen(
        tester,
        const ContainerTrackingBoardScreen(shipmentId: 77),
        size: const Size(1366, 768),
        locale: const Locale('en'),
      );
      expect(find.byType(ContainerTrackerTable), findsOneWidget);
      expect(
        Directionality.of(tester.element(find.byType(ContainerTrackerTable))),
        TextDirection.ltr,
      );
    });

    testWidgets('Screen 80 ContainerTrackingBoardScreen renders in RTL without overflow', (tester) async {
      await _pumpScreen(
        tester,
        const ContainerTrackingBoardScreen(shipmentId: 77),
        size: const Size(1366, 768),
        locale: const Locale('ar'),
      );
      expect(find.byType(ContainerTrackerTable), findsOneWidget);
      expect(
        Directionality.of(tester.element(find.byType(ContainerTrackerTable))),
        TextDirection.rtl,
      );
    });
  });
}
