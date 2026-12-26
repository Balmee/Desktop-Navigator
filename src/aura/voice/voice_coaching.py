"""Half-duplex, explicitly started voice coaching. No live screen claims."""
import time

DOMAIN_PROMPT = ('A conversation about the video game Deadlock. Heroes include Infernus, Abrams, Seven, Haze, Wraith, The Doorman, Ivy, Baba, Solomon, Vyper and Vindicta. Items include Superior Cooldown, Transcendent Cooldown, Mystic Reverb, Greater Expansion, Boundless Spirit, Mystic Expansion, Healbane, Mystic Burst, Extended Magazine and Spirit Lifesteal. Gameplay terminology includes souls, laning, farming, cooldowns and objectives.')

class VoiceCoachingSession:
    def __init__(self, listener, transcriber, engine, speaker, *, cooldown=0.5, context=None, emit=print):
        self.listener = listener
        self.transcriber = transcriber
        self.engine = engine
        self.speaker = speaker
        self.cooldown = cooldown
        self.context = dict(context or {})
        self.emit = emit

    def turn(self, timeout=30):
        started = time.perf_counter()
        self.emit('LISTENING')
        stream = self.listener.listen(duration_seconds=timeout)
        try:
            utterance = next(stream, None)
        finally:
            stream.close()
        if utterance is None:
            return {'status': 'idle'}
        end = time.perf_counter()
        report = {'status': 'error', 'capture_wait_ms': (end-started)*1000}
        try:
            self.emit('TRANSCRIBING')
            result = self.transcriber.transcribe(utterance.audio, utterance.sample_rate)
            report['transcription_ms'] = result.processing_ms
            if not result.success or not result.text.strip():
                raise ValueError(result.error or 'Empty transcription')
            report['question'] = result.text
            self.emit('Player: ' + result.text)
            self.emit('THINKING')
            t = time.perf_counter()
            answer = self.engine.ask(result.text, dict(self.context))
            report['reasoning_ms'] = (time.perf_counter()-t)*1000
            if not answer.get('success') or not isinstance(answer.get('text'), str) or not answer['text'].strip():
                raise ValueError(answer.get('error') or 'No validated response')
            report['answer'] = answer['text']
            report['mode'] = answer.get('mode')
            self.emit('AURA: ' + answer['text'])
            self.emit('SPEAKING')
            t = time.perf_counter()
            report['post_capture_to_speak_call_ms'] = (t-end)*1000
            try:
                self.speaker.speak(answer['text'])
            finally:
                self.emit('COOLDOWN')
                time.sleep(self.cooldown)
            report['playback_and_cooldown_ms'] = (time.perf_counter()-t)*1000
            report['status'] = 'success'
        except Exception as exc:
            report['error'] = str(exc)
            self.emit('Turn failed: ' + str(exc))
        report['post_capture_total_ms'] = (time.perf_counter()-end)*1000
        return report
