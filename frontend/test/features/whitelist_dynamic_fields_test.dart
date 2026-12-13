import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/core/models/whitelist_models.dart';
import 'package:frontend/features/import_companies/models/import_company_model.dart';
import 'package:frontend/features/import_companies/widgets/form/company_compliance_fields.dart';
import 'package:frontend/features/import_companies/widgets/form/company_form_controllers.dart';
import 'package:frontend/features/suppliers/models/supplier_model.dart';
import 'package:frontend/features/suppliers/widgets/form/supplier_bank_compliance_section.dart';
import 'package:frontend/features/suppliers/widgets/form/supplier_form_controllers.dart';

import '../helpers/localized_app.dart';

void main() {
  group('WhiteList models JSON roundtrip', () {
    test('SupplierModel parses and serializes whitelist dynamic fields', () {
      final supplier = SupplierModel.fromJson({
        'supplier_id': 10,
        'supplier_code': 'SUP-000010',
        'company_name': 'Haier Group',
        'supplier_type': 'Manufacturer',
        'registration_type': 'Factory',
        'foreign_exporter_id': 'EXP-10',
        'foreign_exporter_country': 'China',
        'foreign_exporter_country_code': 'CN',
        'address': 'Qingdao',
        'white_list_registered': true,
        'white_list_distribution_centers': [
          {'name': 'Cairo Hub', 'country': 'Egypt', 'address': '10th Ramadan'}
        ],
        'white_list_registered_industries': [
          {
            'factory': 'Qingdao Plant',
            'country': 'China',
            'industry': 'Appliances',
            'hs_codes': ['8418.10', '8415']
          }
        ],
      });

      expect(supplier.whiteListRegistered, isTrue);
      expect(supplier.whiteListDistributionCenters.length, 1);
      expect(supplier.whiteListDistributionCenters.first.name, 'Cairo Hub');
      expect(supplier.whiteListRegisteredIndustries.length, 1);
      expect(supplier.whiteListRegisteredIndustries.first.hsCodes,
          ['8418.10', '8415']);

      final json = supplier.toJson();
      expect(json['white_list_distribution_centers'], [
        {'name': 'Cairo Hub', 'country': 'Egypt', 'address': '10th Ramadan'}
      ]);
      expect(json['white_list_registered_industries'], [
        {
          'factory': 'Qingdao Plant',
          'country': 'China',
          'industry': 'Appliances',
          'hs_codes': ['8418.10', '8415']
        }
      ]);
    });

    test('ImportCompanyModel clears whitelist dynamic fields when unchecked', () {
      final company = ImportCompanyModel(
        importerName: 'Al-Nour Co',
        address: 'Cairo',
        country: 'Egypt',
        whiteListRegistered: false,
        whiteListDistributionCenters: const [
          WhiteListDistributionCenter(name: 'Stale Center')
        ],
        whiteListRegisteredIndustries: const [
          WhiteListRegisteredIndustry(factory: 'Stale Plant', hsCodes: ['8418'])
        ],
      );

      final json = company.toJson();
      expect(json['white_list_registered'], isFalse);
      expect(json['white_list_distribution_centers'], isNull);
      expect(json['white_list_registered_industries'], isNull);
    });
  });

  group('WhiteList dynamic fields toggle & validation', () {
    testWidgets(
        'Supplier form toggles, validates, saves, and clears whitelist fields',
        (tester) async {
      tester.view.physicalSize = const Size(1200, 1800);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.reset);

      final controllers = SupplierFormControllers.fromSupplier(null);
      addTearDown(controllers.dispose);
      final formKey = GlobalKey<FormState>();

      await tester.pumpWidget(
        localizedApp(
          locale: AppLocales.english,
          home: Scaffold(
            body: SingleChildScrollView(
              child: Form(
                key: formKey,
                child: StatefulBuilder(
                  builder: (ctx, setState) => SupplierBankComplianceSection(
                    controllers: controllers,
                    onStateChanged: (fn) => setState(fn),
                  ),
                ),
              ),
            ),
          ),
        ),
      );

      // Initially hidden
      expect(find.byKey(const ValueKey('wl_dc_add_btn')), findsNothing);
      expect(find.byKey(const ValueKey('wl_ind_add_btn')), findsNothing);

      // Toggle White List ON
      await tester.ensureVisible(find.text('White List Registered Exporter'));
      await tester.tap(find.text('White List Registered Exporter'));
      await tester.pumpAndSettle();

      expect(find.byKey(const ValueKey('wl_dc_add_btn')), findsOneWidget);
      expect(find.byKey(const ValueKey('wl_ind_add_btn')), findsOneWidget);

      // Add a distribution center and a registered factory
      await tester.tap(find.byKey(const ValueKey('wl_dc_add_btn')));
      await tester.tap(find.byKey(const ValueKey('wl_ind_add_btn')));
      await tester.pumpAndSettle();

      // Empty required fields fail validation
      expect(formKey.currentState!.validate(), isFalse);

      await tester.enterText(
          find.byKey(const ValueKey('wl_dc_name_0')), 'Alexandria DC');
      await tester.enterText(
          find.byKey(const ValueKey('wl_ind_factory_0')), 'Main Plant');
      await tester.enterText(
          find.byKey(const ValueKey('wl_ind_hs_0')), 'INVALID');
      await tester.pumpAndSettle();
      expect(formKey.currentState!.validate(), isFalse);

      await tester.enterText(
          find.byKey(const ValueKey('wl_ind_hs_0')), '8418.10, 8415');
      await tester.pumpAndSettle();
      expect(formKey.currentState!.validate(), isTrue);

      final model = controllers.buildSupplierModel(null);
      expect(model.whiteListDistributionCenters.single.name, 'Alexandria DC');
      expect(model.whiteListRegisteredIndustries.single.factory, 'Main Plant');
      expect(model.whiteListRegisteredIndustries.single.hsCodes,
          ['8418.10', '8415']);

      // Uncheck White List -> hides, clears, and skips validation
      await tester.ensureVisible(find.text('White List Registered Exporter'));
      await tester.tap(find.text('White List Registered Exporter'));
      await tester.pumpAndSettle();

      expect(find.byKey(const ValueKey('wl_dc_add_btn')), findsNothing);
      expect(controllers.whiteListController.distributionCenters, isEmpty);
      expect(controllers.whiteListController.registeredIndustries, isEmpty);
      expect(formKey.currentState!.validate(), isTrue);

      final clearedModel = controllers.buildSupplierModel(null);
      expect(clearedModel.whiteListRegistered, isFalse);
      expect(clearedModel.whiteListDistributionCenters, isEmpty);
      expect(clearedModel.whiteListRegisteredIndustries, isEmpty);
    });

    testWidgets(
        'Import company form toggles, builds, and clears whitelist fields',
        (tester) async {
      tester.view.physicalSize = const Size(1200, 1800);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.reset);

      final controllers = CompanyFormControllers.fromCompany(null);
      addTearDown(controllers.dispose);
      final formKey = GlobalKey<FormState>();

      await tester.pumpWidget(
        localizedApp(
          locale: AppLocales.english,
          home: Scaffold(
            body: SingleChildScrollView(
              child: Form(
                key: formKey,
                child: StatefulBuilder(
                  builder: (ctx, setState) => CompanyComplianceFields(
                    hasIso: controllers.hasIso,
                    isoExpiry: controllers.isoExpiry,
                    onIsoChanged: (v) =>
                        setState(() => controllers.hasIso = v ?? false),
                    onIsoExpiryChanged: (d) =>
                        setState(() => controllers.isoExpiry = d),
                    registeredDecree43: controllers.registeredDecree43,
                    decree43Expiry: controllers.decree43Expiry,
                    onDecree43Changed: (v) => setState(
                        () => controllers.registeredDecree43 = v ?? false),
                    onDecree43ExpiryChanged: (d) =>
                        setState(() => controllers.decree43Expiry = d),
                    whiteListRegistered: controllers.whiteListRegistered,
                    whiteListExpiry: controllers.whiteListExpiry,
                    onWhiteListChanged: (v) => setState(() {
                      final next = v ?? false;
                      controllers.whiteListRegistered = next;
                      if (!next) {
                        controllers.whiteListExpiry = null;
                        controllers.whiteListController.clear();
                      }
                    }),
                    onWhiteListExpiryChanged: (d) =>
                        setState(() => controllers.whiteListExpiry = d),
                    whiteListController: controllers.whiteListController,
                    onStateChanged: (fn) => setState(fn),
                  ),
                ),
              ),
            ),
          ),
        ),
      );

      expect(find.byKey(const ValueKey('wl_dc_add_btn')), findsNothing);

      await tester.ensureVisible(find.text('White List Registered Exporter'));
      await tester.tap(find.text('White List Registered Exporter'));
      await tester.pumpAndSettle();

      await tester.tap(find.byKey(const ValueKey('wl_dc_add_btn')));
      await tester.tap(find.byKey(const ValueKey('wl_ind_add_btn')));
      await tester.pumpAndSettle();

      await tester.enterText(
          find.byKey(const ValueKey('wl_dc_name_0')), 'Suez Hub');
      await tester.enterText(
          find.byKey(const ValueKey('wl_ind_factory_0')), 'Partner Works');
      await tester.enterText(
          find.byKey(const ValueKey('wl_ind_hs_0')), '7214.20');
      await tester.pumpAndSettle();
      expect(formKey.currentState!.validate(), isTrue);

      final model = controllers.buildCompanyModel(null);
      expect(model.whiteListDistributionCenters.single.name, 'Suez Hub');
      expect(model.whiteListRegisteredIndustries.single.factory, 'Partner Works');
      expect(model.whiteListRegisteredIndustries.single.hsCodes, ['7214.20']);

      await tester.ensureVisible(find.text('White List Registered Exporter'));
      await tester.tap(find.text('White List Registered Exporter'));
      await tester.pumpAndSettle();

      expect(find.byKey(const ValueKey('wl_dc_add_btn')), findsNothing);
      expect(controllers.whiteListController.distributionCenters, isEmpty);
      expect(controllers.whiteListController.registeredIndustries, isEmpty);
    });
  });
}
