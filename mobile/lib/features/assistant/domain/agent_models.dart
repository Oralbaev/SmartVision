import 'tool_models.dart';

enum ChatRole { user, assistant }

class ChatMessage {
  const ChatMessage({required this.role, required this.text});

  final ChatRole role;
  final String text;
}

class ConversationSession {
  ConversationSession({
    required this.id,
    Iterable<ChatMessage> messages = const [],
  }) : messages = List.unmodifiable(messages);

  final String id;
  final List<ChatMessage> messages;
}

class AgentRequest {
  const AgentRequest({
    required this.session,
    required this.text,
    required this.locale,
  });

  /// The committed conversation before this user message.
  final ConversationSession session;
  final String text;
  final String locale;
}

sealed class AgentResponse {
  const AgentResponse();
}

final class AgentReply extends AgentResponse {
  const AgentReply(this.text);

  final String text;
}

final class AgentToolRequest extends AgentResponse {
  const AgentToolRequest({required this.continuation, required this.call});

  /// Opaque backend token scoped to the pending turn.
  final String continuation;
  final ToolCall call;
}

enum AgentErrorCode {
  unavailable,
  cancelled,
  invalidRequest,
  invalidResponse,
  requestFailed,
}

class AgentError implements Exception {
  const AgentError(this.code, this.message);

  static const unavailable = AgentError(
    AgentErrorCode.unavailable,
    'The assistant backend is unavailable.',
  );

  static const cancelled = AgentError(
    AgentErrorCode.cancelled,
    'The assistant operation was cancelled.',
  );

  final AgentErrorCode code;
  final String message;
}
