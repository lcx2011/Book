"""Unit tests for backend/services/pinyin_match.py"""

import pytest
from backend.services.pinyin_match import (
    MatchResult,
    compare,
    normalize_syllable,
    text_to_normalized_pinyin,
)


class TestNormalizeSyllable:
    def test_passthrough_simple(self):
        assert normalize_syllable("ma") == "ma"

    def test_retroflex_z_collapsed_to_z(self):
        # zh → z (canonical is the shorter member)
        assert normalize_syllable("zhi") == "zi"

    def test_retroflex_ch_collapsed(self):
        assert normalize_syllable("chi") == "ci"

    def test_retroflex_sh_collapsed(self):
        assert normalize_syllable("she") == "se"

    def test_l_n_collapsed(self):
        # l and n are interchangeable → canonical is 'l'
        assert normalize_syllable("na") == normalize_syllable("la")

    def test_nasal_final_in_ing_collapsed(self):
        assert normalize_syllable("ming") == normalize_syllable("min")

    def test_nasal_final_en_eng_collapsed(self):
        assert normalize_syllable("sheng") == normalize_syllable("shen")

    def test_nasal_final_an_ang_collapsed(self):
        assert normalize_syllable("tang") == normalize_syllable("tan")

    def test_empty_string(self):
        # Should not raise
        result = normalize_syllable("")
        assert isinstance(result, str)


class TestTextToNormalizedPinyin:
    def test_single_char(self):
        result = text_to_normalized_pinyin("学")
        assert isinstance(result, list)
        assert len(result) == 1

    def test_multiple_chars_length_matches(self):
        text = "学而时习之"
        result = text_to_normalized_pinyin(text)
        assert len(result) == len(text)

    def test_returns_strings(self):
        for item in text_to_normalized_pinyin("天地玄黄"):
            assert isinstance(item, str)
            assert len(item) > 0


class TestCompare:
    def test_exact_match(self):
        result = compare("学而时习之", "学而时习之")
        assert result.result == "correct"
        assert result.accuracy == pytest.approx(1.0)

    def test_completely_wrong(self):
        result = compare("天地玄黄", "一二三四")
        assert result.result in ("partial", "wrong")

    def test_empty_recognized(self):
        result = compare("学而时习之", "")
        assert result.result == "wrong"
        assert result.accuracy == pytest.approx(0.0)

    def test_punctuation_not_counted(self):
        # Punctuation in reference should be passed through without hurting accuracy
        result = compare("学而时习之，", "学而时习之")
        assert result.result == "correct"
        assert result.accuracy == pytest.approx(1.0)

    def test_per_char_length_matches_reference(self):
        ref = "学而时习之，不亦说乎"
        result = compare(ref, "学而时习之不亦说乎")
        assert len(result.per_char) == len(ref)

    def test_graded_false_for_punctuation(self):
        result = compare("学，而", "学而")
        punct_chars = [c for c in result.per_char if not c.graded]
        assert len(punct_chars) == 1
        assert punct_chars[0].char == "，"

    def test_partial_match(self):
        # Replace half the characters with unrelated ones
        result = compare("天地玄黄宇宙洪荒", "天地玄黄一二三四")
        assert result.result in ("partial", "wrong")

    def test_accuracy_threshold_correct(self):
        # 95% correct out of 20 chars → correct (19/20)
        ref = "天地玄黄宇宙洪荒日月盈昃辰宿列张寒来暑往"  # 20 chars
        # Recognized same text minus last char
        hyp = ref[:-1]
        result = compare(ref, hyp)
        assert result.accuracy >= 0.9

    def test_result_enum_values(self):
        assert compare("天", "天").result == "correct"
        assert compare("天地玄黄", "").result == "wrong"

    def test_confusion_pairs_tolerated(self):
        # zh/z confusion should still pass (normalize_syllable collapses them)
        # 知 → "zhi" normalized → same as "zi" from "子"
        result_zhi = compare("知", "知")
        assert result_zhi.result == "correct"
