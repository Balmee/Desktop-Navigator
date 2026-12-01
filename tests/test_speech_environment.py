
import importlib
import platform
import time
import traceback
import sys


results = {}


def run_test(name, function):
    print("\n" + "=" * 60)
    print(name)
    print("=" * 60)

    start = time.perf_counter()

    try:
        function()
        elapsed = (time.perf_counter() - start) * 1000

        results[name] = True

        print(f"PASS ({elapsed:.2f} ms)")

    except Exception:
        results[name] = False
        traceback.print_exc()
        print("FAIL")


def test_ctranslate2():
    import ctranslate2

    print("Version:", ctranslate2.__version__)

    print(
        "CPU compute types:",
        ctranslate2.get_supported_compute_types("cpu")
    )


def test_faster_whisper():
    from faster_whisper import WhisperModel

    print("WhisperModel imported successfully")


def test_torch():
    import torch

    print("Version:", torch.__version__)
    print("CUDA available:", torch.cuda.is_available())

    if torch.cuda.is_available():
        print("GPU:", torch.cuda.get_device_name(0))


def test_silero():
    import torch
    from silero_vad import load_silero_vad

    model = load_silero_vad()

    audio = torch.zeros(
        512,
        dtype=torch.float32
    )

    with torch.inference_mode():
        probability = model(audio, 16000).item()

    print("Silence probability:", probability)

    assert 0.0 <= probability <= 1.0
    assert probability < 0.5

    model.reset_states()


def test_microphone():
    import sounddevice as sd

    print("Available audio devices:")
    print(sd.query_devices())

    print("\nDefault devices:", sd.default.device)

    sd.check_input_settings(
        channels=1,
        dtype="float32",
        samplerate=16000,
    )

    print("16 kHz mono audio supported")


def test_microphone_capture():
    import numpy as np
    import sounddevice as sd

    print("Recording two seconds. Please speak.")

    audio = sd.rec(
        32000,
        samplerate=16000,
        channels=1,
        dtype="float32",
    )

    sd.wait()

    peak = float(np.max(np.abs(audio)))
    rms = float(np.sqrt(np.mean(audio ** 2)))

    print("Audio shape:", audio.shape)
    print("Peak amplitude:", peak)
    print("RMS amplitude:", rms)

    assert audio.shape == (32000, 1)
    assert np.isfinite(audio).all()
    assert peak > 0.0, "No microphone signal"


def main():
    print("AURA LOCAL SPEECH DIAGNOSTIC")
    print("Python:", sys.version)
    print("Platform:", platform.platform())

    run_test("CTranslate2", test_ctranslate2)
    run_test("Faster-Whisper", test_faster_whisper)
    run_test("PyTorch", test_torch)
    run_test("Silero VAD", test_silero)
    run_test("Microphone compatibility", test_microphone)
    run_test("Microphone capture", test_microphone_capture)

    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)

    for name, passed in results.items():
        print(f"{name}: {'PASS' if passed else 'FAIL'}")

    passed = sum(results.values())

    print(f"\nPassed: {passed}/{len(results)}")

    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
