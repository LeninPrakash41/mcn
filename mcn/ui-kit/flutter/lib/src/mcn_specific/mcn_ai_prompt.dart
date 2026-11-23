import 'package:flutter/material.dart';
import '../theme/mcn_colors.dart';
import '../primitives/mcn_button.dart';

class MCNAIPrompt extends StatefulWidget {
  final String placeholder;
  final bool isStreaming;
  final ValueChanged<String> onSubmit;
  final VoidCallback? onCancel;

  const MCNAIPrompt({
    Key? key,
    this.placeholder = 'Describe what to build...',
    this.isStreaming = false,
    required this.onSubmit,
    this.onCancel,
  }) : super(key: key);

  @override
  State<MCNAIPrompt> createState() => _MCNAIPromptState();
}

class _MCNAIPromptState extends State<MCNAIPrompt> {
  final TextEditingController _controller = TextEditingController();

  void _submit() {
    final text = _controller.text.trim();
    if (text.isNotEmpty && !widget.isStreaming) {
      widget.onSubmit(text);
      _controller.clear();
    }
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: MCNColors.border),
      ),
      clipBehavior: Clip.antiAlias,
      child: Column(
        children: [
          TextField(
            controller: _controller,
            maxLines: 4,
            minLines: 2,
            enabled: !widget.isStreaming,
            style: const TextStyle(fontSize: 13.5, color: MCNColors.text),
            decoration: InputDecoration(
              hintText: widget.placeholder,
              hintStyle: const TextStyle(color: Color(0xFFA1A1AA), fontSize: 13.5),
              border: InputBorder.none,
              enabledBorder: InputBorder.none,
              focusedBorder: InputBorder.none,
              contentPadding: const EdgeInsets.all(14),
            ),
          ),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
            decoration: const BoxDecoration(
              border: Border(top: BorderSide(color: MCNColors.surface)),
            ),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                const Row(
                  children: [
                    Icon(Icons.auto_awesome, size: 14, color: MCNColors.accent),
                    SizedBox(width: 4),
                    Text('MCN AI', style: TextStyle(fontSize: 11.5, color: MCNColors.muted)),
                  ],
                ),
                if (widget.isStreaming)
                  MCNButton(
                    label: 'Stop',
                    size: MCNButtonSize.sm,
                    variant: MCNButtonVariant.destructive,
                    onPressed: widget.onCancel,
                  )
                else
                  MCNButton(
                    label: 'Send',
                    size: MCNButtonSize.sm,
                    variant: MCNButtonVariant.primary,
                    rightIcon: const Icon(Icons.send, size: 12, color: Colors.white),
                    onPressed: _submit,
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
