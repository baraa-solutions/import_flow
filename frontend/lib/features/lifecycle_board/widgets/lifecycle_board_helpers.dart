import 'package:flutter/material.dart';
import '../models/lifecycle_board_model.dart';

/// Mapping between step codes and their containing phase ID (1..9)
const Map<String, String> kLifecycleStepPhases = {
  // Phase 1: Planning & Studies
  'STEP_01': '1',
  'STEP_02': '1',
  'STEP_03': '1',
  'STEP_65': '1', // Cargo Insurance Policies
  'STEP_87': '1', // Pre-Shipment Inspection & Vendor Quality
  // Phase 2: Budget & Financial Lock
  'STEP_04': '2',
  'STEP_79': '2', // Trade Finance & Letters of Credit
  // Phase 3: Pre-Shipment Registration
  'STEP_05': '3',
  // Phase 4: Freight Booking
  'STEP_06': '4',
  'STEP_88': '4', // Air Freight & Draft AWB
  'STEP_81': '4', // Split Shipments & Allocations
  'STEP_82': '4', // Specialized Freight Handling
  // Phase 5: Active Tracking & Field Operations
  'STEP_07': '5',
  'STEP_71': '5', // Live Vessel & Flight Traffic Radar
  'STEP_85': '5', // Logistics Exceptions & Disputes
  // Phase 6: Document Review Hub
  'STEP_08': '6', // Legacy fallback
  'STEP_08_PO': '6',
  'STEP_08_BL': '6',
  'STEP_08_MATCH': '6',
  'STEP_08_COO': '6',
  'STEP_08_COC': '6',
  'STEP_09': '6',
  'STEP_51': '6', // Central Docs Archive & Discrepancies
  'STEP_43': '6', // AI Document Extraction Hub
  // Phase 7: Digital & Banking Finalization
  'STEP_10': '7',
  'STEP_11': '7',
  'STEP_12': '7',
  'STEP_73': '7', // Formal Letters Drafting & Approvals
  // Phase 8: Port Operations & Customs Clearance
  'STEP_13': '8',
  'STEP_14': '8',
  'STEP_74': '8', // Customs Custody Release
  'STEP_15': '8',
  'STEP_16': '8',
  'STEP_17': '8',
  'STEP_18': '8',
  'STEP_80': '8', // Container Lifecycle & Empty Return
  'STEP_83': '8', // Customs Special Regimes
  // Phase 9: Inbound Logistics & File Closure
  'STEP_19': '9',
  'STEP_70': '9', // Logistics Service Invoices & Payments
  'STEP_76': '9', // Refundable Deposits & Guarantees Return
  'STEP_20': '9',
  'STEP_21': '9',
};

/// Parses a hex color string into a Flutter [Color].
Color parseHexColor(String hexString) {
  final buffer = StringBuffer();
  if (hexString.length == 6 || hexString.length == 7) buffer.write('ff');
  buffer.write(hexString.replaceFirst('#', ''));
  return Color(int.parse(buffer.toString(), radix: 16));
}

/// Checks whether a stepCode belongs to the given phaseId in the phases list.
bool isStepInPhase(String stepCode, int phaseId, List<PhaseSummaryModel> phases) {
  try {
    final p = phases.firstWhere((ph) => ph.phaseId == phaseId);
    return p.stepCodes.contains(stepCode);
  } catch (_) {
    return false;
  }
}
