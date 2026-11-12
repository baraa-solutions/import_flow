import 'package:flutter/material.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';
import 'focused_shipment_dossier_card.dart';
import 'split_pane_models.dart';
import 'urgent_actions_table.dart';

/// 🎛️ Operational Split-Pane View (Zone 4)
///
/// Responsive split-pane combining:
/// - Urgent Actions Queue Table ("الإجراءات المطلوبة الآن") on the right.
/// - Focused Shipment Dossier Cockpit ("كابينة الشحنة") on the left.
///
/// Automatically switches to a vertical stacked layout on screens < 1000px.
class OperationalSplitPaneView extends StatefulWidget {
  final List<UrgentActionItem>? initialItems;
  final String? initialSelectedFileNumber;
  final ValueChanged<UrgentActionItem>? onShipmentSelected;
  final ValueChanged<UrgentActionItem>? onExecuteAction;
  final ValueChanged<FocusedShipmentDossier>? onPrimaryAction;
  final ValueChanged<FocusedShipmentDossier>? onStopShipment;
  final ValueChanged<FocusedShipmentDossier>? onSkipWithApproval;
  final ValueChanged<FocusedShipmentDossier>? onNavigateToPhase;

  const OperationalSplitPaneView({
    super.key,
    this.initialItems,
    this.initialSelectedFileNumber,
    this.onShipmentSelected,
    this.onExecuteAction,
    this.onPrimaryAction,
    this.onStopShipment,
    this.onSkipWithApproval,
    this.onNavigateToPhase,
  });

  @override
  State<OperationalSplitPaneView> createState() => _OperationalSplitPaneViewState();
}

class _OperationalSplitPaneViewState extends State<OperationalSplitPaneView> {
  late List<UrgentActionItem> _items;
  late String _selectedFileNumber;

  @override
  void initState() {
    super.initState();
    _items = widget.initialItems ?? const [];
    _selectedFileNumber = widget.initialSelectedFileNumber ??
        (_items.isNotEmpty ? _items.first.fileNumber : '');
  }

  @override
  void didUpdateWidget(covariant OperationalSplitPaneView oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.initialItems != null && widget.initialItems != oldWidget.initialItems) {
      _items = widget.initialItems!;
    }
    if (widget.initialSelectedFileNumber != null &&
        widget.initialSelectedFileNumber != oldWidget.initialSelectedFileNumber) {
      _selectedFileNumber = widget.initialSelectedFileNumber!;
    }
  }

  void _handleSelectShipment(UrgentActionItem item) {
    setState(() {
      _selectedFileNumber = item.fileNumber;
    });
    widget.onShipmentSelected?.call(item);
  }

  void _handleExecuteAction(UrgentActionItem item) {
    if (widget.onExecuteAction != null) {
      widget.onExecuteAction!(item);
    } else {
      ScaffoldMessenger.of(context).showSnackBar(
        AppTheme.snackBar(
          context,
          'تم تشغيل: ${item.actionRequired} للملف \u200E${item.fileNumber}\u200E',
          severity: item.isOverdue ? AppSeverity.danger : AppSeverity.info,
        ),
      );
    }
  }

  void _handlePrimaryAction(FocusedShipmentDossier dossier) {
    if (widget.onPrimaryAction != null) {
      widget.onPrimaryAction!(dossier);
    } else {
      ScaffoldMessenger.of(context).showSnackBar(
        AppTheme.snackBar(
          context,
          'جاري سداد رسوم بيان 46 ك.م للملف \u200E${dossier.fileNumber}\u200E',
          severity: AppSeverity.success,
        ),
      );
    }
  }

  void _handleStopShipment(FocusedShipmentDossier dossier) {
    if (widget.onStopShipment != null) {
      widget.onStopShipment!(dossier);
    } else {
      ScaffoldMessenger.of(context).showSnackBar(
        AppTheme.snackBar(
          context,
          'تم إيقاف الشحنة \u200E${dossier.fileNumber}\u200E احترازياً',
          severity: AppSeverity.danger,
        ),
      );
    }
  }

  void _handleSkipWithApproval(FocusedShipmentDossier dossier) {
    if (widget.onSkipWithApproval != null) {
      widget.onSkipWithApproval!(dossier);
    } else {
      ScaffoldMessenger.of(context).showSnackBar(
        AppTheme.snackBar(
          context,
          'تم إرسال طلب تخطي الخطوة بموافقة المدير للملف \u200E${dossier.fileNumber}\u200E',
          severity: AppSeverity.warning,
        ),
      );
    }
  }

  void _handleNavigateToPhase(FocusedShipmentDossier dossier) {
    if (widget.onNavigateToPhase != null) {
      widget.onNavigateToPhase!(dossier);
    } else {
      ScaffoldMessenger.of(context).showSnackBar(
        AppTheme.snackBar(
          context,
          'جاري الانتقال إلى ${dossier.stageLabel}...',
          severity: AppSeverity.info,
        ),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_items.isEmpty) {
      return const Padding(
        padding: EdgeInsetsDirectional.all(24.0),
        child: AppEmptyState(
          icon: Icons.check_circle_outline,
          message: 'لا توجد إجراءات عاجلة',
          subtitle: 'جميع الشحنات والعمليات التشغيلية منتظمة ولا تتطلب تدخلاً عاجلاً.',
        ),
      );
    }

    final dossier = getDossierForFile(_selectedFileNumber);
    final isRtl = Directionality.of(context) == TextDirection.rtl;

    return SelectionArea(
      child: LayoutBuilder(
        builder: (context, constraints) {
          final isWide = constraints.maxWidth >= 1000;

          final tableWidget = UrgentActionsTable(
            items: _items,
            selectedFileNumber: _selectedFileNumber,
            onSelectShipment: _handleSelectShipment,
            onExecuteAction: _handleExecuteAction,
          );

          final dossierWidget = FocusedShipmentDossierCard(
            dossier: dossier,
            onPrimaryAction: _handlePrimaryAction,
            onStopShipment: _handleStopShipment,
            onSkipWithApproval: _handleSkipWithApproval,
            onNavigateToPhase: _handleNavigateToPhase,
          );

          if (!isWide) {
            // Stacked vertical layout for narrow screens
            return Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                tableWidget,
                const SizedBox(height: 16),
                dossierWidget,
              ],
            );
          }

          // Desktop Side-by-Side: Table on the right (RTL start), Dossier on the left (RTL end)
          final children = isRtl
              ? [
                  Expanded(flex: 6, child: tableWidget),
                  const SizedBox(width: 16),
                  SizedBox(width: 380, child: dossierWidget),
                ]
              : [
                  SizedBox(width: 380, child: dossierWidget),
                  const SizedBox(width: 16),
                  Expanded(flex: 6, child: tableWidget),
                ];

          return Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: children,
          );
        },
      ),
    );
  }
}
