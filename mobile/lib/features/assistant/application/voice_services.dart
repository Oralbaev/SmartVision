import '../domain/agent_models.dart';
import 'agent_cancellation.dart';

abstract interface class SpeechRecognitionService {
  bool get isAvailable;

  /// Completes after one utterance or when the operation is cancelled.
  Future<String> listen({
    required String locale,
    required AgentCancellation cancellation,
  });
}

abstract interface class TextToSpeechService {
  bool get isAvailable;

  /// Completes when playback finishes or when the operation is cancelled.
  Future<void> speak(
    String text, {
    required String locale,
    required AgentCancellation cancellation,
  });
}

class UnavailableSpeechRecognitionService implements SpeechRecognitionService {
  const UnavailableSpeechRecognitionService();

  @override
  bool get isAvailable => false;

  @override
  Future<String> listen({
    required String locale,
    required AgentCancellation cancellation,
  }) async {
    cancellation.throwIfCancelled();
    throw const AgentError(
      AgentErrorCode.unavailable,
      'Speech recognition is unavailable.',
    );
  }
}

class UnavailableTextToSpeechService implements TextToSpeechService {
  const UnavailableTextToSpeechService();

  @override
  bool get isAvailable => false;

  @override
  Future<void> speak(
    String text, {
    required String locale,
    required AgentCancellation cancellation,
  }) async {
    cancellation.throwIfCancelled();
    throw const AgentError(
      AgentErrorCode.unavailable,
      'Assistant speech playback is unavailable.',
    );
  }
}
