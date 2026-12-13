import 'package:flutter/material.dart';

import '../../../shipping_scenarios/models/shipping_scenario_model.dart';
import '../../models/transshipment_leg_model.dart';
import 'booking_form_containers_tab.dart';
import 'booking_form_controller.dart';
import 'booking_form_general_tab.dart';
import 'booking_form_origin_agent_card.dart';
import 'booking_form_precision_cutoffs_card.dart';
import 'booking_form_routing_tab.dart';

/// Details tab assembling general info, carrier routing, precision cut-offs, origin agent, and containers.
class BookingFormDetailsTab extends StatelessWidget {
  final BookingFormController ctrl;
  final List<dynamic> importFiles;
  final List<dynamic> shippingLines;
  final List<dynamic> freightForwarders;
  final List<dynamic> ports;
  final List<ShippingEvaluationModel> matchingSessions;
  final String? quoteMismatchError;
  final bool cargoMetricsMissing;
  final ValueChanged<int?> onImportFileChanged;
  final void Function(ShippingEvaluationModel session, ShippingScenarioItemModel item) onApplyScenarioQuote;
  final void Function(String name, int? id) onShippingLineChanged;
  final void Function(String name, int? id) onFreightForwarderChanged;
  final void Function(String name, int? id) onPolChanged;
  final void Function(String name, int? id) onPodChanged;
  final ValueChanged<DateTime> onEtdChanged;
  final ValueChanged<DateTime> onEtaChanged;
  final ValueChanged<DateTime> onAtdChanged;
  final VoidCallback onClearAtd;
  final ValueChanged<String>? onTransitDaysChanged;
  final ValueChanged<String> onStatusChanged;
  final ValueChanged<String>? onExpectedWhDaysChanged;
  final ValueChanged<String> onContainerTypeChanged;
  final ValueChanged<int> onContainerQtyChanged;

  final ValueChanged<bool> onRouteTypeChanged;
  final ValueChanged<List<TransshipmentLegModel>> onTransshipmentLegsChanged;
  final ValueChanged<DateTime?> onAgentDataSentDateChanged;
  final ValueChanged<DateTime?> onDocCutoffDateChanged;
  final ValueChanged<DateTime?> onVgmCutoffDateChanged;
  final ValueChanged<DateTime?> onFclCutoffDateChanged;
  final ValueChanged<DateTime?> onDgCutoffDateChanged;
  final ValueChanged<DateTime?> onEarliestGateInDateChanged;

  const BookingFormDetailsTab({
    super.key,
    required this.ctrl,
    required this.importFiles,
    required this.shippingLines,
    required this.freightForwarders,
    required this.ports,
    required this.matchingSessions,
    required this.quoteMismatchError,
    required this.cargoMetricsMissing,
    required this.onImportFileChanged,
    required this.onApplyScenarioQuote,
    required this.onShippingLineChanged,
    required this.onFreightForwarderChanged,
    required this.onPolChanged,
    required this.onPodChanged,
    required this.onEtdChanged,
    required this.onEtaChanged,
    required this.onAtdChanged,
    required this.onClearAtd,
    this.onTransitDaysChanged,
    required this.onStatusChanged,
    required this.onExpectedWhDaysChanged,
    required this.onContainerTypeChanged,
    required this.onContainerQtyChanged,
    required this.onRouteTypeChanged,
    required this.onTransshipmentLegsChanged,
    required this.onAgentDataSentDateChanged,
    required this.onDocCutoffDateChanged,
    required this.onVgmCutoffDateChanged,
    required this.onFclCutoffDateChanged,
    required this.onDgCutoffDateChanged,
    required this.onEarliestGateInDateChanged,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        BookingFormGeneralTab(
          selectedImportFileId: ctrl.selectedImportFileId,
          bookingConfirmNoController: ctrl.bookingConfirmNo,
          importFiles: importFiles,
          matchingSessions: matchingSessions,
          selectedScenarioItemId: ctrl.selectedScenarioItemId,
          selectedScenarioProviderName: ctrl.selectedScenarioProviderName,
          vesselName: ctrl.vesselName.text,
          onImportFileChanged: onImportFileChanged,
          onApplyScenarioQuote: onApplyScenarioQuote,
        ),
        const SizedBox(height: 12),
        BookingFormRoutingTab(
          shippingLineName: ctrl.shippingLineName,
          shippingLines: shippingLines,
          onShippingLineChanged: onShippingLineChanged,
          freightForwarderName: ctrl.freightForwarderName,
          freightForwarders: freightForwarders,
          onFreightForwarderChanged: onFreightForwarderChanged,
          polController: ctrl.pol,
          podController: ctrl.pod,
          ports: ports,
          onPolChanged: onPolChanged,
          onPodChanged: onPodChanged,
          etd: ctrl.etd,
          eta: ctrl.eta,
          etaSource: ctrl.etaSource,
          atd: ctrl.atd,
          onEtdChanged: onEtdChanged,
          onEtaChanged: onEtaChanged,
          onAtdChanged: onAtdChanged,
          onClearAtd: onClearAtd,
          transitDaysController: ctrl.transitDays,
          onTransitDaysChanged: onTransitDaysChanged,
          freeDemurrageController: ctrl.freeDemurrage,
          expectedWhDaysController: ctrl.expectedWhDays,
          onExpectedWhDaysChanged: onExpectedWhDaysChanged,
          status: ctrl.status,
          onStatusChanged: onStatusChanged,
          vesselNameController: ctrl.vesselName,
          voyageNoController: ctrl.voyageNo,
          releaseOrderNoController: ctrl.releaseOrderNo,
          isDirectRoute: ctrl.isDirectRoute,
          onRouteTypeChanged: onRouteTypeChanged,
          transshipmentLegs: ctrl.transshipmentLegs,
          onTransshipmentLegsChanged: onTransshipmentLegsChanged,
        ),
        const SizedBox(height: 12),
        BookingFormPrecisionCutoffsCard(
          docCutoffDate: ctrl.docCutoffDate,
          onDocCutoffDateChanged: onDocCutoffDateChanged,
          docCutoffTimeController: ctrl.docCutoffTime,
          vgmCutoffDate: ctrl.vgmCutoffDate,
          onVgmCutoffDateChanged: onVgmCutoffDateChanged,
          vgmCutoffTimeController: ctrl.vgmCutoffTime,
          fclCutoffDate: ctrl.fclCutoffDate,
          onFclCutoffDateChanged: onFclCutoffDateChanged,
          fclCutoffTimeController: ctrl.fclCutoffTime,
          dgCutoffDate: ctrl.dgCutoffDate,
          onDgCutoffDateChanged: onDgCutoffDateChanged,
          dgCutoffTimeController: ctrl.dgCutoffTime,
          earliestGateInDate: ctrl.earliestGateInDate,
          onEarliestGateInDateChanged: onEarliestGateInDateChanged,
          polTerminalController: ctrl.polTerminalName,
          podTerminalController: ctrl.podTerminalName,
        ),
        const SizedBox(height: 12),
        BookingFormOriginAgentCard(
          agentNameController: ctrl.originAgentName,
          agentContactController: ctrl.originAgentContact,
          agentEmailController: ctrl.originAgentEmail,
          agentPhoneController: ctrl.originAgentPhone,
          emptyPickupDepotController: ctrl.emptyPickupDepot,
          agentDataSentDate: ctrl.agentDataSentToSupplierDate,
          onAgentDataSentDateChanged: onAgentDataSentDateChanged,
        ),
        const SizedBox(height: 12),
        BookingFormContainersTab(
          containers: ctrl.containers,
          quoteRevision: ctrl.quoteRevision,
          hasQuoteMismatch: ctrl.hasQuoteMismatch,
          quoteMismatchError: quoteMismatchError,
          cargoMetricsMissing: cargoMetricsMissing,
          onContainerTypeChanged: onContainerTypeChanged,
          onContainerQtyChanged: onContainerQtyChanged,
        ),
      ],
    );
  }
}
