enum ToolTarget { mobile, backend }

enum ToolStatus { success, unavailable, invalidArguments, rejected, failed }

class ToolDefinition {
  ToolDefinition({
    required this.name,
    required this.description,
    this.target = ToolTarget.mobile,
    this.requiresConfirmation = false,
    Map<String, ToolArgument> parameters = const {},
  }) : parameters = Map.unmodifiable(parameters);

  final String name;
  final String description;
  final ToolTarget target;
  final bool requiresConfirmation;
  final Map<String, ToolArgument> parameters;

  Map<String, Object?> get parametersSchema => {
    'type': 'object',
    'properties': {
      for (final entry in parameters.entries) entry.key: entry.value.schema,
    },
    'required': parameters.keys.toList(),
    'additionalProperties': false,
  };

  ToolArguments? validate(Map<String, Object?> raw) {
    if (raw.length != parameters.length) return null;
    final values = <String, Object>{};
    for (final entry in parameters.entries) {
      final value = entry.value.validate(raw[entry.key]);
      if (value == null) return null;
      values[entry.key] = value;
    }
    return ToolArguments._(values);
  }
}

/// The supported schema subset consists of required scalar arguments.
class ToolArgument {
  ToolArgument.text({Iterable<String> choices = const []})
    : choices = List.unmodifiable(choices),
      minimum = null,
      maximum = null,
      multipleOf = null;

  const ToolArgument.integer({
    required int this.minimum,
    required int this.maximum,
    this.multipleOf = 1,
  }) : choices = const [],
       assert(minimum <= maximum),
       assert(multipleOf != null && multipleOf > 0);

  final List<String> choices;
  final int? minimum;
  final int? maximum;
  final int? multipleOf;

  Map<String, Object?> get schema => minimum == null
      ? {
          'type': 'string',
          'pattern': r'\S',
          if (choices.isNotEmpty) 'enum': choices,
        }
      : {
          'type': 'integer',
          'minimum': minimum,
          'maximum': maximum,
          'multipleOf': multipleOf,
        };

  Object? validate(Object? value) {
    final min = minimum;
    if (min == null) {
      return value is String &&
              RegExp(r'\S').hasMatch(value) &&
              (choices.isEmpty || choices.contains(value))
          ? value
          : null;
    }
    if (value is! num ||
        !value.isFinite ||
        value < min ||
        value > maximum! ||
        (value is double && value != value.truncateToDouble()) ||
        value % multipleOf! != 0) {
      return null;
    }
    return value.toInt();
  }
}

class ToolArguments {
  ToolArguments._(this._values);

  final Map<String, Object> _values;

  String string(String name) => _values[name] as String;
  int integer(String name) => _values[name] as int;
}

class ToolCall {
  ToolCall({
    required this.id,
    required this.name,
    Map<String, Object?> arguments = const {},
  }) : arguments = Map.unmodifiable(arguments);

  final String id;
  final String name;
  final Map<String, Object?> arguments;
}

class ToolResult {
  ToolResult.success(Map<String, Object?> data)
    : status = ToolStatus.success,
      data = Map.unmodifiable(data),
      message = null;

  const ToolResult.unavailable(String this.message)
    : status = ToolStatus.unavailable,
      data = const {};

  const ToolResult.invalidArguments(String this.message)
    : status = ToolStatus.invalidArguments,
      data = const {};

  const ToolResult.rejected(String this.message)
    : status = ToolStatus.rejected,
      data = const {};

  const ToolResult.failed(String this.message)
    : status = ToolStatus.failed,
      data = const {};

  final ToolStatus status;
  final Map<String, Object?> data;
  final String? message;
}
