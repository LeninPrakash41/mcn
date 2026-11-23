import 'package:flutter/material.dart';
import '../theme/mcn_colors.dart';

enum MCNButtonVariant { defaultStyle, primary, ghost, destructive, outline, gradient }
enum MCNButtonSize { sm, md, lg }

class MCNButton extends StatelessWidget {
  final String label;
  final VoidCallback? onPressed;
  final MCNButtonVariant variant;
  final MCNButtonSize size;
  final bool isLoading;
  final Widget? leftIcon;
  final Widget? rightIcon;

  const MCNButton({
    Key? key,
    required this.label,
    this.onPressed,
    this.variant = MCNButtonVariant.defaultStyle,
    this.size = MCNButtonSize.md,
    this.isLoading = false,
    this.leftIcon,
    this.rightIcon,
  }) : super(key: key);

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;

    EdgeInsets padding;
    double fontSize;
    double height;

    switch (size) {
      case MCNButtonSize.sm:
        padding = const EdgeInsets.symmetric(horizontal: 10, vertical: 4);
        fontSize = 12;
        height = 30;
        break;
      case MCNButtonSize.lg:
        padding = const EdgeInsets.symmetric(horizontal: 20, vertical: 12);
        fontSize = 15;
        height = 46;
        break;
      case MCNButtonSize.md:
      default:
        padding = const EdgeInsets.symmetric(horizontal: 14, vertical: 8);
        fontSize = 13.5;
        height = 38;
        break;
    }

    Color bgColor = Colors.transparent;
    Color fgColor = isDark ? MCNColors.darkText : MCNColors.text;
    Border? border = Border.all(color: isDark ? MCNColors.darkBorder : MCNColors.border);
    Gradient? gradient;

    switch (variant) {
      case MCNButtonVariant.primary:
        bgColor = MCNColors.accent;
        fgColor = Colors.white;
        border = null;
        break;
      case MCNButtonVariant.destructive:
        bgColor = MCNColors.red;
        fgColor = Colors.white;
        border = null;
        break;
      case MCNButtonVariant.ghost:
        bgColor = Colors.transparent;
        border = null;
        break;
      case MCNButtonVariant.gradient:
        gradient = const LinearGradient(
          colors: [Color(0xFF7C3AED), Color(0xFFA855F7)],
        );
        fgColor = Colors.white;
        border = null;
        break;
      case MCNButtonVariant.outline:
        bgColor = Colors.transparent;
        break;
      case MCNButtonVariant.defaultStyle:
      default:
        bgColor = isDark ? MCNColors.darkSurface : MCNColors.surface;
        break;
    }

    return Material(
      color: Colors.transparent,
      child: InkWell(
        onTap: isLoading ? null : onPressed,
        borderRadius: BorderRadius.circular(7),
        child: Container(
          height: height,
          padding: padding,
          decoration: BoxDecoration(
            color: gradient == null ? bgColor : null,
            gradient: gradient,
            border: border,
            borderRadius: BorderRadius.circular(7),
          ),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              if (isLoading) ...[
                SizedBox(
                  width: 14,
                  height: 14,
                  child: CircularProgressIndicator(
                    strokeWidth: 2,
                    valueColor: AlwaysStoppedAnimation<Color>(fgColor),
                  ),
                ),
                const SizedBox(width: 8),
              ] else if (leftIcon != null) ...[
                leftIcon!,
                const SizedBox(width: 6),
              ],
              Text(
                label,
                style: TextStyle(
                  color: fgColor,
                  fontSize: fontSize,
                  fontWeight: FontWeight.w500,
                ),
              ),
              if (!isLoading && rightIcon != null) ...[
                const SizedBox(width: 6),
                rightIcon!,
              ],
            ],
          ),
        ),
      ),
    );
  }
}
