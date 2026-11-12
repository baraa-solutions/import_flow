import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';
import '../../l10n/air_lcl_l10n.dart';

/// Form section for Ocean LCL specific details: CFS consolidation terminal name,
/// stripping fees (EGP), and operational notice.
class LclStrippingDetailsSection extends StatelessWidget {
  final TextEditingController cfsTerminalController;
  final TextEditingController strippingFeesController;

  const LclStrippingDetailsSection({
    super.key,
    required this.cfsTerminalController,
    required this.strippingFeesController,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;

    return Container(
      decoration: AppTheme.cardDecorationOf(context),
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.conveyor_belt, color: AppTheme.flatEmerald, size: 20),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  l.seaLclSectionTitle,
                  style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15),
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),
          Row(
            children: [
              Expanded(
                flex: 2,
                child: CustomTextField(
                  controller: cfsTerminalController,
                  label: l.cfsTerminalNameLabel,
                  hint: l.cfsTerminalNameHint,
                  icon: Icons.domain,
                  suffixIcon: cfsTerminalController.text.trim().isNotEmpty
                      ? IconButton(
                          icon: const Icon(Icons.copy, size: 16),
                          onPressed: () => CopyHelper.copy(context, cfsTerminalController.text.trim()),
                        )
                      : null,
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                flex: 1,
                child: CustomTextField(
                  controller: strippingFeesController,
                  label: l.strippingFeesEgpLabel,
                  hint: l.strippingFeesHint,
                  icon: Icons.monetization_on_outlined,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  textDirection: TextDirection.ltr,
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: AppTheme.flatEmerald.withValues(alpha: 0.08),
              borderRadius: BorderRadius.circular(6),
              border: Border.all(color: AppTheme.flatEmerald.withValues(alpha: 0.3)),
            ),
            child: Row(
              children: [
                const Icon(Icons.info_outline, color: AppTheme.flatEmerald, size: 18),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    l.cfsStrippingNotice,
                    style: const TextStyle(
                      fontSize: 12,
                      color: AppTheme.flatEmerald,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
