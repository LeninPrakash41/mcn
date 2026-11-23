import 'package:flutter/material.dart';
import '../theme/mcn_colors.dart';

class MCNCard extends StatelessWidget {
  final Widget? header;
  final String? title;
  final String? description;
  final Widget? footer;
  final Widget child;
  final EdgeInsets padding;

  const MCNCard({
    Key? key,
    this.header,
    this.title,
    this.description,
    this.footer,
    required this.child,
    this.padding = const EdgeInsets.all(16),
  }) : super(key: key);

  @override
  Widget build(BuildContext context) {
    final hasHeader = header != null || title != null || description != null;

    return Container(
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: MCNColors.border),
      ),
      clipBehavior: Clip.antiAlias,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        mainAxisSize: MainAxisSize.min,
        children: [
          if (hasHeader) ...[
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
              decoration: const BoxDecoration(
                border: Border(bottom: BorderSide(color: MCNColors.surface2)),
              ),
              child: header ??
                  Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      if (title != null)
                        Text(
                          title!,
                          style: const TextStyle(
                            fontSize: 15,
                            fontWeight: FontWeight.w600,
                            color: MCNColors.text,
                          ),
                        ),
                      if (description != null) ...[
                        const SizedBox(height: 2),
                        Text(
                          description!,
                          style: const TextStyle(
                            fontSize: 12.5,
                            color: MCNColors.muted,
                          ),
                        ),
                      ],
                    ],
                  ),
            ),
          ],
          Padding(
            padding: padding,
            child: child,
          ),
          if (footer != null) ...[
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
              decoration: const BoxDecoration(
                border: Border(top: BorderSide(color: MCNColors.surface2)),
              ),
              child: footer!,
            ),
          ],
        ],
      ),
    );
  }
}
