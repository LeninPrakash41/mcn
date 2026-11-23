import 'package:flutter/material.dart';
import '../theme/mcn_colors.dart';

enum MCNLogLevel { info, success, error, warn, dim }

class MCNLogEntry {
  final String text;
  final MCNLogLevel level;
  final DateTime timestamp;

  MCNLogEntry(this.text, {this.level = MCNLogLevel.info, DateTime? timestamp})
      : timestamp = timestamp ?? DateTime.now();
}

class MCNOutputLog extends StatelessWidget {
  final List<MCNLogEntry> entries;
  final double maxHeight;

  const MCNOutputLog({
    Key? key,
    required this.entries,
    this.maxHeight = 250,
  }) : super(key: key);

  Color _getColor(MCNLogLevel level) {
    switch (level) {
      case MCNLogLevel.success:
        return MCNColors.termSuccess;
      case MCNLogLevel.error:
        return MCNColors.termError;
      case MCNLogLevel.warn:
        return MCNColors.termWarn;
      case MCNLogLevel.dim:
        return MCNColors.termDim;
      case MCNLogLevel.info:
      default:
        return MCNColors.termInfo;
    }
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      constraints: BoxConstraints(maxHeight: maxHeight),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: MCNColors.termBg,
        borderRadius: BorderRadius.circular(10),
      ),
      child: ListView.builder(
        shrinkWrap: true,
        itemCount: entries.isEmpty ? 1 : entries.length,
        itemBuilder: (context, index) {
          if (entries.isEmpty) {
            return const Text(
              '// No output yet',
              style: TextStyle(color: MCNColors.termDim, fontFamily: 'monospace', fontSize: 11.5),
            );
          }
          final entry = entries[index];
          return Padding(
            padding: const EdgeInsets.symmetric(vertical: 2),
            child: Text(
              entry.text,
              style: TextStyle(
                color: _getColor(entry.level),
                fontFamily: 'monospace',
                fontSize: 11.5,
                height: 1.4,
              ),
            ),
          );
        },
      ),
    );
  }
}
