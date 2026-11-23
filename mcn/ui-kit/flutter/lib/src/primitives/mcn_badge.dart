import 'package:flutter/material.dart';
import '../theme/mcn_colors.dart';

enum MCNBadgeVariant { defaultStyle, primary, success, warning, error, outline, solid }

class MCNBadge extends StatelessWidget {
  final String label;
  final MCNBadgeVariant variant;
  final bool dot;

  const MCNBadge({
    Key? key,
    required this.label,
    this.variant = MCNBadgeVariant.defaultStyle,
    this.dot = false,
  }) : super(key: key);

  @override
  Widget build(BuildContext context) {
    Color bgColor = MCNColors.surface;
    Color fgColor = MCNColors.text;
    Border? border = Border.all(color: MCNColors.surface2);
    Color dotColor = MCNColors.muted;

    switch (variant) {
      case MCNBadgeVariant.primary:
        bgColor = const Color(0x1A3B82F6);
        fgColor = MCNColors.accent;
        border = Border.all(color: const Color(0x403B82F6));
        dotColor = MCNColors.accent;
        break;
      case MCNBadgeVariant.success:
        bgColor = const Color(0x1A16A34A);
        fgColor = MCNColors.green;
        border = Border.all(color: const Color(0x4016A34A));
        dotColor = MCNColors.green;
        break;
      case MCNBadgeVariant.warning:
        bgColor = const Color(0x1AEAB308);
        fgColor = MCNColors.yellow;
        border = Border.all(color: const Color(0x40EAB308));
        dotColor = MCNColors.yellow;
        break;
      case MCNBadgeVariant.error:
        bgColor = const Color(0x1ADC2626);
        fgColor = MCNColors.red;
        border = Border.all(color: const Color(0x40DC2626));
        dotColor = MCNColors.red;
        break;
      case MCNBadgeVariant.outline:
        bgColor = Colors.transparent;
        border = Border.all(color: MCNColors.border);
        break;
      case MCNBadgeVariant.solid:
        bgColor = MCNColors.text;
        fgColor = Colors.white;
        border = null;
        break;
      case MCNBadgeVariant.defaultStyle:
      default:
        break;
    }

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
      decoration: BoxDecoration(
        color: bgColor,
        border: border,
        borderRadius: BorderRadius.circular(12),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (dot) ...[
            Container(
              width: 6,
              height: 6,
              decoration: BoxDecoration(
                color: dotColor,
                shape: BoxShape.circle,
              ),
            ),
            const SizedBox(width: 5),
          ],
          Text(
            label,
            style: TextStyle(
              color: fgColor,
              fontSize: 11,
              fontWeight: FontWeight.w500,
            ),
          ),
        ],
      ),
    );
  }
}
