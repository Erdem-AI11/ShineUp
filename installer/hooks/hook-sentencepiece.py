"""PyInstaller misses the C++ runtime that SentencePiece keeps beside itself (sentencepiece.libs); without it the
translation of the captions does not start."""
from PyInstaller.utils.hooks import collect_delvewheel_libs_directory

datas, binaries = collect_delvewheel_libs_directory("sentencepiece")
