import json, statistics, time
from pathlib import Path
import numpy as np
from benchmark_voice_b import SpeechTranscriber, SpeechTranscriptionConfig, DOMAIN_PROMPT, wer
from aura.voice.speech_synthesis import PiperSpeechSynthesizer

def main():
    voice = PiperSpeechSynthesizer()
    prompts = ['Hey AURA, how do I counter Victor?', 'What should I buy against Abrams?',
               'How do I stop Vindicta from flying?', 'I have sixteen hundred souls.',
               'I am nearly dead and two enemies are chasing me.', 'Can I parry a Walker?']
    samples = []
    for prompt in prompts:
        audio, rate = voice.synthesize(prompt)
        if audio.dtype == np.int16:
            audio = audio.astype(np.float32) / 32768
        samples.append(np.interp(np.arange(0, len(audio), rate / 16000),
                                 np.arange(len(audio)), audio).astype('float32'))
    rows = []
    for config in [SpeechTranscriptionConfig(initial_prompt=DOMAIN_PROMPT),
                   SpeechTranscriptionConfig(model_path='models/whisper/small.en', initial_prompt=DOMAIN_PROMPT)]:
        model = SpeechTranscriber(config)
        model.transcribe(samples[0])
        times = []
        for ref, audio in zip(prompts, samples):
            result = model.transcribe(audio)
            if not result.success:
                raise RuntimeError(result.error)
            times.append(result.processing_ms)
            rows.append(dict(model=str(Path(config.model_path).resolve()), reference=ref,
                             text=result.text, ms=result.processing_ms, wer=wer(ref,result.text)))
            print(result.text)
        print(config.model_path, statistics.median(times))
    path = Path('data/validation/synthetic_voice') / str(time.time_ns()) / 'report.json'
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(rows, indent=2))
    print(path)

if __name__ == '__main__':
    main()
