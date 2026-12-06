import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/features/cargo_insurance/models/cargo_insurance_model.dart';
import 'package:frontend/features/cargo_insurance/widgets/insurance_form/insurance_form_controllers.dart';

void main() {
  group('InsuranceFormControllers.populateFromCertificate', () {
    test('leaves exchangeRateCtrl empty instead of "null" when exchangeRate is null', () {
      final controllers = InsuranceFormControllers();
      addTearDown(controllers.dispose);

      final cert = CargoInsuranceModel(
        certificateId: 1,
        certificateCode: 'INS-2026-00001',
        insuredEntityName: 'Sorour Logistics',
        portOfLoading: 'Shanghai',
        portOfDischarge: 'Alexandria',
        exchangeRate: null,
        createdAt: '2026-12-04T00:00:00',
        updatedAt: '2026-12-04T00:00:00',
      );

      controllers.populateFromCertificate(cert);

      expect(controllers.exchangeRateCtrl.text, equals(''));
      expect(controllers.exchangeRateCtrl.text, isNot(equals('null')));
    });

    test('populates exchangeRateCtrl text when exchangeRate is provided', () {
      final controllers = InsuranceFormControllers();
      addTearDown(controllers.dispose);

      final cert = CargoInsuranceModel(
        certificateId: 2,
        certificateCode: 'INS-2026-00002',
        insuredEntityName: 'Sorour Logistics',
        portOfLoading: 'Shanghai',
        portOfDischarge: 'Alexandria',
        exchangeRate: 50.25,
        createdAt: '2026-12-04T00:00:00',
        updatedAt: '2026-12-04T00:00:00',
      );

      controllers.populateFromCertificate(cert);

      expect(controllers.exchangeRateCtrl.text, equals('50.25'));
    });
  });
}
