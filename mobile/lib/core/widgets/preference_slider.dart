import 'package:flutter/material.dart';

class PreferenceSlider extends StatefulWidget {
  const PreferenceSlider({
    super.key,
    required this.label,
    required this.value,
    required this.min,
    required this.max,
    required this.step,
    required this.format,
    required this.onChanged,
  });

  final String label;
  final int value;
  final int min;
  final int max;
  final int step;
  final String Function(int value) format;
  final Future<bool> Function(int value)? onChanged;

  @override
  State<PreferenceSlider> createState() => _PreferenceSliderState();
}

class _PreferenceSliderState extends State<PreferenceSlider> {
  int? _draft;

  @override
  Widget build(BuildContext context) {
    final widget = this.widget;
    final value = _draft ?? widget.value;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (widget.onChanged == null && _draft == null)
          Text('${widget.label}. ${widget.format(value)}')
        else
          ExcludeSemantics(
            child: Text('${widget.label}. ${widget.format(value)}'),
          ),
        Semantics(
          label: widget.onChanged == null ? null : widget.label,
          child: ExcludeSemantics(
            excluding: widget.onChanged == null,
            child: Slider(
              value: value.toDouble(),
              min: widget.min.toDouble(),
              max: widget.max.toDouble(),
              divisions: (widget.max - widget.min) ~/ widget.step,
              semanticFormatterCallback: (value) =>
                  widget.format(value.round()),
              onChanged: widget.onChanged == null
                  ? null
                  : (value) => setState(() => _draft = value.round()),
              onChangeEnd: widget.onChanged == null ? null : _commit,
            ),
          ),
        ),
      ],
    );
  }

  Future<void> _commit(double value) async {
    if (value.round() != widget.value) {
      await widget.onChanged?.call(value.round());
    }
    if (mounted) setState(() => _draft = null);
  }
}
