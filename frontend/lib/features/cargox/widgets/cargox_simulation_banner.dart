import 'package:flutter/material.dart';

class CargoXSimulationBanner extends StatelessWidget {
  final bool compact;
  final EdgeInsetsGeometry? margin;

  const CargoXSimulationBanner({
    super.key,
    this.compact = false,
    this.margin,
  });

  @override
  Widget build(BuildContext context) {
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    return Container(
      key: const Key('cargox_simulation_banner'),
      width: double.infinity,
      margin: margin,
      padding: EdgeInsets.symmetric(horizontal: 16, vertical: compact ? 6 : 8),
      decoration: BoxDecoration(
        color: Colors.amber.shade50,
        border: Border(
          bottom: BorderSide(color: Colors.amber.shade200),
          top: compact ? BorderSide(color: Colors.amber.shade200) : BorderSide.none,
        ),
      ),
      child: Row(
        children: [
          Icon(Icons.science_outlined, size: 16, color: Colors.amber.shade900),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              isAr
                  ? 'وضع المحاكاة مفعل (SIMULATION MODE) — جميع المعاملات والتوقيعات الإلكترونية تجريبية وليست حقيقية'
                  : 'SIMULATION MODE ACTIVE — All transactions and PKI signatures are simulated.',
              style: TextStyle(
                fontSize: compact ? 11 : 12,
                fontWeight: FontWeight.bold,
                color: Colors.amber.shade900,
              ),
            ),
          ),
        ],
      ),
    );
  }
}
