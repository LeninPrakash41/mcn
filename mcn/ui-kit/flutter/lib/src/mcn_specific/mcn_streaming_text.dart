import 'package:flutter/material.dart';
import '../theme/mcn_colors.dart';

class MCNStreamingText extends StatelessWidget {
  final String text;
  final bool isStreaming;
  final TextStyle? style;

  const MCNStreamingText({
    Key? key,
    required this.text,
    this.isStreaming = false,
    this.style,
  }) : super(key: key);

  @override
  Widget build(BuildContext context) {
    return RichText(
      text: TextSpan(
        style: style ?? const TextStyle(color: MCNColors.text, fontSize: 13.5, height: 1.5),
        children: [
          TextSpan(text: text),
          if (isStreaming)
            const WidgetSpan(
              alignment: PlaceholderAlignment.middle,
              child: Padding(
                padding: EdgeInsets.only(left: 2),
                child: SizedBox(
                  width: 2,
                  height: 14,
                  child: DecoratedBox(
                    decoration: BoxDecoration(color: MCNColors.accent),
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}
