"""The models behind the live captions, all run on this computer. Speech: Moonshine for the languages it has a model
for, NVIDIA Nemotron 3.5 through sherpa-onnx for the others. Translation through CTranslate2: quickmt, for Dutch OPUS-MT."""
import ctypes
import importlib.util
import os
import time
from ctypes import POINTER, c_char_p, c_float, c_int8, c_int32, c_size_t, c_uint32, c_uint64, c_void_p
from pathlib import Path

KEPT = .8                                       # seconds; less than the pause that ends a sentence


def libraries(translating, own=False):
    """What `prepare` has to load, one after another. `own`: the spoken language has a model of its own."""
    return ["numpy", *([] if own else ["sherpa_onnx"]), *(["ctranslate2", "sentencepiece"] if translating else [])]


def threads():
    """Enough to keep up with speech, and the rest of the computer stays free for the slides."""
    return 2 if (os.cpu_count() or 2) > 2 else 1


class Speech:
    def __init__(self, folder, language):
        import sherpa_onnx
        self.recognizer = sherpa_onnx.OnlineRecognizer.from_transducer(
            tokens=str(folder / "tokens.txt"), encoder=str(folder / "encoder.int8.onnx"),
            decoder=str(folder / "decoder.int8.onnx"), joiner=str(folder / "joiner.int8.onnx"),
            num_threads=threads(), sample_rate=16000, feature_dim=80, decoding_method="greedy_search",
            enable_endpoint_detection=True, rule1_min_trailing_silence=2.4, rule2_min_trailing_silence=1.0,
            rule3_min_utterance_length=300)
        self.language, self.last = language, []
        self.begin()

    def begin(self):
        self.stream = self.recognizer.create_stream()
        self.stream.set_option("language", self.language)

    def hear(self, data, rate, channels, kind):
        """One more piece of sound. Returns the text since the last pause, and whether a pause ends it here."""
        piece = samples(data, channels, kind)
        self.stream.accept_waveform(rate, piece)
        self.last.append(piece)
        while sum(map(len, self.last[1:])) >= rate * KEPT:
            del self.last[0]
        while self.recognizer.is_ready(self.stream):
            self.recognizer.decode_stream(self.stream)
        text = " ".join(self.recognizer.get_result(self.stream).split())
        ended = self.recognizer.is_endpoint(self.stream)
        if ended:
            self.begin()                        # reset() makes it miss the first word after a pause; so does
            for piece in self.last:             # beginning in the middle of nothing
                self.stream.accept_waveform(rate, piece)
        return text, ended


class Option(ctypes.Structure):
    _fields_ = [("name", c_char_p), ("value", c_char_p)]


class Line(ctypes.Structure):
    _fields_ = [("text", c_char_p), ("audio", c_void_p), ("audio_count", c_size_t), ("start", c_float), ("duration", c_float),
                ("id", c_uint64), ("complete", c_int8), ("updated", c_int8), ("new", c_int8), ("changed", c_int8),
                ("speakers_changed", c_int8), ("spans", c_void_p), ("span_count", c_uint64), ("latency", c_uint32),
                ("words", c_void_p), ("word_count", c_uint64)]


class Lines(ctypes.Structure):
    _fields_ = [("lines", POINTER(Line)), ("count", c_uint64)]


def runtime(folder):
    """Both speech libraries look for an "onnxruntime.dll", and Windows gives the second one whichever is there already.
    Sherpa's is the newer and suits both; Moonshine's own is too old for sherpa."""
    found = importlib.util.find_spec("sherpa_onnx")
    newer = Path(found.origin).with_name("lib") / "onnxruntime.dll" if found and found.origin else None
    return newer if newer is not None and newer.exists() else folder / "onnxruntime.dll"


def again(before, words):
    """`words` without what they repeat of the end of `before`: where a long sentence is cut, a word may come twice."""
    if before[-1:] in tuple(".!?…"):
        return words
    old, new = before.split(), words.split()
    for count in range(min(3, len(old), len(new)), 0, -1):
        if [word.strip(",;:").casefold() for word in old[-count:]] == [word.strip(",;:").casefold() for word in new[:count]]:
            return " ".join(new[count:])
    return words


class Moonshine:
    """Speech in one language, by its own library: the same `hear` as Speech."""
    SIZES = {"en": 5}                           # medium; the others are small
    HEADER = 30000
    EVERY = .5                                  # seconds of new sound before the next look at it
    LONGEST = 5                                 # not even a slow computer waits longer
    FRESH = 60                                  # after so many seconds a pause is used to begin anew: it keeps all lines

    def __init__(self, library, folder, language):
        self.lib = self.load(library)
        given = {"return_audio_data": "false", "vad_threshold": "0.3"}      # fewer cuts in the middle of a sentence
        options = (Option * len(given))(*[Option(name.encode(), value.encode()) for name, value in given.items()])
        self.model = self.right(self.lib.moonshine_load_transcriber_from_files(
            str(folder).encode("utf-8"), self.SIZES.get(language, 4), options, len(options), self.HEADER))
        self.last, self.took, self.before = [], 0.0, ""
        self.stream = None
        self.begin()

    @staticmethod
    def load(folder):
        ctypes.CDLL(str(runtime(folder)))
        lib = ctypes.CDLL(str(folder / "moonshine.dll"))
        lib.moonshine_error_to_string.argtypes, lib.moonshine_error_to_string.restype = [c_int32], c_char_p
        lib.moonshine_load_transcriber_from_files.argtypes = [c_char_p, c_uint32, POINTER(Option), c_uint64, c_int32]
        lib.moonshine_free_transcriber.argtypes, lib.moonshine_free_transcriber.restype = [c_int32], None
        lib.moonshine_create_stream.argtypes = [c_int32, c_uint32]
        lib.moonshine_start_stream.argtypes = lib.moonshine_free_stream.argtypes = [c_int32, c_int32]
        lib.moonshine_transcribe_add_audio_to_stream.argtypes = [c_int32, c_int32, c_void_p, c_uint64, c_int32, c_uint32]
        lib.moonshine_transcribe_stream.argtypes = [c_int32, c_int32, c_uint32, POINTER(POINTER(Lines))]
        return lib

    def right(self, code):
        if code < 0:
            raise RuntimeError((self.lib.moonshine_error_to_string(code) or b"").decode("utf-8", "replace"))
        return code

    def begin(self):
        if self.stream is not None:
            self.lib.moonshine_free_stream(self.model, self.stream)
        self.stream = self.right(self.lib.moonshine_create_stream(self.model, 0))
        self.right(self.lib.moonshine_start_stream(self.model, self.stream))
        self.told, self.fresh, self.age, self.text = set(), 0.0, 0.0, ""

    def add(self, piece, rate):
        self.right(self.lib.moonshine_transcribe_add_audio_to_stream(
            self.model, self.stream, piece.ctypes.data, len(piece), rate, 0))
        self.fresh += len(piece) / rate
        self.age += len(piece) / rate

    def look(self):
        """The lines not told yet: [(number, words, whether it is finished)]."""
        lines, began = POINTER(Lines)(), time.perf_counter()
        self.right(self.lib.moonshine_transcribe_stream(self.model, self.stream, 0, ctypes.byref(lines)))
        self.took, self.fresh = time.perf_counter() - began, 0.0
        return [(line.id, " ".join((line.text or b"").decode("utf-8", "ignore").split()), bool(line.complete))
                for line in lines.contents.lines[:lines.contents.count] if line.id not in self.told]

    def hear(self, data, rate, channels, kind):
        piece = samples(data, channels, kind)
        self.add(piece, rate)
        self.last.append(piece)
        while sum(map(len, self.last[1:])) >= rate * KEPT:
            del self.last[0]
        if self.fresh < max(self.EVERY, min(self.took * 1.5, self.LONGEST)):
            return self.text, False
        lines = self.look()
        while lines and lines[0][2]:
            number, words, _finished = lines.pop(0)
            self.told.add(number)
            words, self.before = again(self.before, words), words
            if words:
                self.text = again(self.before, lines[0][1]) if lines else ""
                if not lines and self.age > self.FRESH:
                    self.begin()
                    for kept in self.last:
                        self.add(kept, rate)
                return words, True
        self.text = again(self.before, lines[0][1]) if lines else ""
        return self.text, False

    def __del__(self):
        if getattr(self, "model", None) is not None:
            if self.stream is not None:
                self.lib.moonshine_free_stream(self.model, self.stream)
            self.lib.moonshine_free_transcriber(self.model)


def samples(data, channels, kind):
    import numpy as np
    dtype, full = {"Int16": (np.int16, 32768.0), "Int32": (np.int32, 2147483648.0), "Float": (np.float32, 1.0)}.get(kind, (np.uint8, 128.0))
    values = np.frombuffer(data[:len(data) // np.dtype(dtype).itemsize * np.dtype(dtype).itemsize], dtype).astype(np.float32)
    if dtype is np.uint8:
        values = values - 128.0
    if channels > 1:
        values = values[:len(values) // channels * channels].reshape(-1, channels).mean(axis=1)
    return values / full


class Translator:
    """One way (Turkish to English), or two one after the other (Turkish to English to German)."""

    def __init__(self, folders):
        import ctranslate2
        import sentencepiece
        self.steps = []
        for folder in folders:
            pieces = [sentencepiece.SentencePieceProcessor(model_file=str(next(
                folder / name for name in names if (folder / name).exists())))
                for names in (("src.spm.model", "source.spm", "joint.spm.model"), ("tgt.spm.model", "target.spm", "joint.spm.model"))]
            self.steps.append((ctranslate2.Translator(str(folder), device="cpu", compute_type="int8", intra_threads=threads()), *pieces))

    def __call__(self, words):
        for model, source, target in self.steps:
            tokens = source.encode(words, out_type=str) + ["</s>"]
            words = target.decode(model.translate_batch([tokens], beam_size=2, max_decoding_length=200)[0].hypotheses[0])
        return words
