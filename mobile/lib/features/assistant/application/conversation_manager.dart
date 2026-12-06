import '../domain/agent_models.dart';

/// Owns the current in-memory conversation and commits whole turns.
class ConversationManager {
  ConversationManager() {
    startSession();
  }

  static int _nextId = 0;

  late ConversationSession _session;

  ConversationSession get session => _session;

  void startSession() {
    final time = DateTime.now().microsecondsSinceEpoch;
    final sequence = _nextId++;
    _session = ConversationSession(id: '$time-$sequence');
  }

  void recordTurn(AgentRequest request, AgentReply reply) {
    if (!identical(request.session, _session)) {
      throw StateError('The conversation changed during the turn.');
    }
    _session = ConversationSession(
      id: _session.id,
      messages: [
        ..._session.messages,
        ChatMessage(role: ChatRole.user, text: request.text),
        ChatMessage(role: ChatRole.assistant, text: reply.text),
      ],
    );
  }
}
