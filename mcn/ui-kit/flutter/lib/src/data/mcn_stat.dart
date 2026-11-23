import 'package:flutter/material.dart';
import '../theme/mcn_colors.dart';

class MCNStat extends StatelessWidget {
  final String label;
  final String value;
  final double? change;
  final String? changeLabel;
  final Widget? icon;

  const MCNStat({
    Key? key,
    required this.label,
    required this.value,
    this.change,
    this.changeLabel,
    this.icon,
  }) : super(key: key);

  @override
  Widget build(BuildContext context) {
    final isUp = change != null && change! > 0;
    final isDown = change != null && change! < 0;

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: MCNColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(
                label,
                style: const TextStyle(
                  fontSize: 13,
                  fontWeight: FontWeight.w500,
                  color: MCNColors.muted,
                ),
              ),
              if (icon != null) icon!,
            ],
          ),
          const SizedBox(height: 8),
          Text(
            value,
            style: const TextStyle(
              fontSize: 24,
              fontWeight: FontWeight.bold,
              color: MCNColors.text,
            ),
          ),
          if (change != null) ...[
            const SizedBox(height: 6),
            Row(
              children: [
                Icon(
                  isUp ? Icons.arrow_upward : (isDown ? Icons.arrow_downward : Icons.remove),
                  size: 13,
                  color: isUp ? MCNColors.green : (isDown ? MCNColors.red : MCNColors.muted),
                ),
                const SizedBox(width: 3),
                Text(
                  '${change! > 0 ? '+' : ''}${change!}%',
                  style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w500,
                    color: isUp ? MCNColors.green : (isDown ? MCNColors.red : MCNColors.muted),
                  ),
                ),
                if (changeLabel != null) ...[
                  const SizedBox(width: 4),
                  Text(
                    changeLabel!,
                    style: const TextStyle(fontSize: 12, color: MCNColors.muted),
                  ),
                ],
              ],
            ),
          ],
        ],
      ),
    );
  }
}
