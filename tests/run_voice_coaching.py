import argparse
import json
from datetime import datetime
from pathlib import Path
from aura.voice.voice_coaching import VoiceCoachingSession, DOMAIN_PROMPT

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--database', default='data/knowledge/deadlock.sqlite3')
    p.add_argument('--microphone', type=int, default=1)
    p.add_argument('--turns', type=int, default=6)
    p.add_argument('--player-hero')
    p.add_argument('--opponent-hero')
    p.add_argument('--text-only', action='store_true')
    a = p.parse_args()
    if a.turns < 1: p.error('--turns must be positive')
    if not Path(a.database).is_file(): p.error('Database not found')
    from ollama import Client
    from aura.knowledge.retrieval import KnowledgeRetriever
    from aura.knowledge.grounded_knowledge import EntityGrounder, SemanticItemSearch
    from aura.knowledge.mechanics_ranker import MechanicsRanker
    from aura.knowledge.query_planner import QueryPlanner
    from aura.knowledge.query_executor import QueryExecutor
    from aura.knowledge.reliable_reasoner import ReliableReasoner
    from aura.knowledge.coaching_engine import CoachingEngine
    from aura.voice.speech_listener import SpeechListener, SpeechListenerConfig
    from aura.voice.speech_transcription import SpeechTranscriber, SpeechTranscriptionConfig
    r = KnowledgeRetriever(a.database)
    g = EntityGrounder(r)
    client = Client(host='http://127.0.0.1:11434', trust_env=False, follow_redirects=False, timeout=120)
    engine = CoachingEngine(QueryPlanner(client=client, grounder=g), g, QueryExecutor(r, semantic_search=MechanicsRanker(r, SemanticItemSearch(r, client))), ReliableReasoner(client))
    listener = SpeechListener(SpeechListenerConfig(device=a.microphone, silence_ms=896))
    transcriber = SpeechTranscriber(SpeechTranscriptionConfig(initial_prompt=DOMAIN_PROMPT))
    if a.text_only:
        class SilentSpeaker:
            def speak(self, text): pass
        speaker = SilentSpeaker()
    else:
        from aura.voice.speech_synthesis import PiperSpeechSynthesizer
        speaker = PiperSpeechSynthesizer()
    context = {k:v for k,v in {'player_hero':a.player_hero,'opponent_heroes':[a.opponent_hero] if a.opponent_hero else None}.items() if v is not None}
    session = VoiceCoachingSession(listener, transcriber, engine, speaker, context=context)
    reports = []
    print('Microphone active only during LISTENING. Ctrl+C stops. Transcripts saved locally.')
    try:
        for _ in range(a.turns):
            report = session.turn()
            reports.append(report)
            print(json.dumps(report, ensure_ascii=False))
    except KeyboardInterrupt:
        print('Stopping.')
    finally:
        listener.stop()
        if hasattr(speaker, 'stop'): speaker.stop()
        out = Path('data/validation/voice_coaching') / datetime.now().strftime('%Y%m%d_%H%M%S_%f') / 'report.json'
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({'configuration':vars(a),'turns':reports,'listener':listener.get_status()},indent=2,ensure_ascii=False),encoding='utf-8')
        print('Report:', out)

if __name__ == '__main__': main()
