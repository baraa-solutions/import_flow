import '../../../core/localization/app_localizations.dart';
import '../../../core/services/display_name_resolver.dart';
import '../../import_files/models/import_file_model.dart';

/// Row representation of a shipment for dashboard reports (Task D integrated)
class OperationalDashboardReportRow {
  final String shipmentName;
  final String shipmentTitle;
  final String importFileCode;
  final String customFileNumber;
  final String companyName;
  final String supplierName;
  final String priority;
  final String currentPhase;
  final String operationalStep;
  final String brokerName;
  final String poNumber;
  final double progressPercent;
  final String nextAction;
  final String status;

  const OperationalDashboardReportRow({
    required this.shipmentName,
    required this.shipmentTitle,
    required this.importFileCode,
    required this.customFileNumber,
    required this.companyName,
    required this.supplierName,
    required this.priority,
    required this.currentPhase,
    required this.operationalStep,
    required this.brokerName,
    required this.poNumber,
    required this.progressPercent,
    required this.nextAction,
    required this.status,
  });

  static OperationalDashboardReportRow fromImportFile(
    ImportFileModel file,
    AppLocalizations l,
    bool isArabic,
  ) {
    String priorityText;
    switch (file.priority) {
      case 'Low':
        priorityText = l.priorityLow;
        break;
      case 'Medium':
        priorityText = l.priorityMedium;
        break;
      case 'High':
        priorityText = l.priorityHigh;
        break;
      case 'Critical':
        priorityText = l.priorityCritical;
        break;
      default:
        priorityText = file.priority;
    }

    final resolvedShipmentName = DisplayNameResolver.resolveShipmentName(file, isArabic: isArabic);
    final resolvedShipmentTitle = DisplayNameResolver.resolveShipmentTitle(file, isArabic: isArabic, includeCodeSecondary: true);
    final resolvedPhase =
        file.codedStageLabel(l) ?? DisplayNameResolver.resolvePhaseName(file.currentModule, isArabic: isArabic);
    final resolvedStep = DisplayNameResolver.resolveStepName(file.displayStepKey, isArabic: isArabic);
    final resolvedNextAction =
        (file.nextActionCode != null || file.nextAction.isNotEmpty) ? file.displayNextAction(l, forExport: true) : '-';

    return OperationalDashboardReportRow(
      shipmentName: resolvedShipmentName,
      shipmentTitle: resolvedShipmentTitle,
      importFileCode: file.importFileCode,
      customFileNumber: file.customFileNumber ?? '-',
      companyName: file.companyName,
      supplierName: file.supplierName,
      priority: priorityText,
      currentPhase: resolvedPhase,
      operationalStep: resolvedStep,
      brokerName: file.brokerName ?? l.unassigned,
      poNumber: file.poNumber ?? '-',
      progressPercent: file.progressPercent,
      nextAction: resolvedNextAction,
      status: file.status == 'Closed' ? l.statusClosed : l.statusOpen,
    );
  }
}
