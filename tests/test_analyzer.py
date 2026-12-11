import unittest

from bot.analyzer import COMMON_TYPOS, analyze_message, compute_sin_score


class TestAnalyzer(unittest.TestCase):
    def test_typo_dictionary_size_and_integrity(self) -> None:
        self.assertGreaterEqual(len(COMMON_TYPOS), 1100)
        for typo, fix in COMMON_TYPOS.items():
            self.assertEqual(typo, typo.lower())
            self.assertNotEqual(typo, fix.lower())

    def test_detects_typos_across_ua_ru_en(self) -> None:
        res_ua = analyze_message("Нажаль будьласка зроби це")
        self.assertEqual(
            [(t.word.lower(), t.suggestion) for t in res_ua.typos],
            [("нажаль", "на жаль"), ("будьласка", "будь ласка")],
        )

        res_ru = analyze_message("Извени, я не успел зделать вообщем")
        self.assertEqual(len(res_ru.typos), 3)

        res_ru_ext = analyze_message("Поздровляю, дешовый милион и сумашедший празник")
        self.assertEqual(len(res_ru_ext.typos), 5)

        # Valid Ukrainian words must NOT be falsely flagged as Russian typos
        res_ua_valid = analyze_message(
            "Ти можеш і будеш говорити чесно, пишеш програму, сонце і серце, молодець, екзамен здати"
        )
        self.assertEqual(res_ua_valid.typos, [])

        res_en = analyze_message("I will definately recieve it tommorow")
        self.assertEqual(len(res_en.typos), 3)

    def test_detects_mixed_script_and_repeated_consonants(self) -> None:
        res = analyze_message("привet всім, кккак справи аааааа")
        typo_words = [t.word for t in res.typos]
        self.assertIn("привet", typo_words)
        self.assertIn("кккак", typo_words)
        # Elongated vowels ("аааааа") should NOT be flagged as typos
        self.assertNotIn("аааааа", typo_words)

    def test_detects_swears_and_caps(self) -> None:
        res = analyze_message("БЛЯТЬ ЩО ЦЕ ВЗАГАЛІ ТАКЕ FUCK")
        self.assertGreaterEqual(len(res.swears), 2)
        self.assertTrue(res.is_caps)

        res_more = analyze_message("проебал пздц ніхуя роз'єбав срака wtf stfu asshole")
        self.assertGreaterEqual(len(res_more.swears), 8)

        # Plain normal swear should NOT be flagged as a bypass attempt
        plain_swear = analyze_message("блять що за день")
        self.assertEqual(len(plain_swear.swears), 1)
        self.assertEqual(plain_swear.bypassed_swears, [])

        # Bypass tricks: dots, slashes, hashtags, leading/inner symbols, Latin translit, homoglyphs
        for bypass_text in (
            "!Блядина",
            "?сука",
            "$пиздец",
            "х+у+й",
            "б!л!я",
            "/nihuya",
            "Pizda",
            "/aipidor",
            "п.и.з.д.а",
            "х/у/й",
            "#пиздец",
            "б.л.я.т.ь.",
            "cука",
            "п1зда",
            "suka blyat",
            "х у й",
        ):
            res_bypass = analyze_message(bypass_text)
            self.assertGreaterEqual(
                len(res_bypass.swears), 1, f"Failed to detect swear bypass: {bypass_text!r}"
            )
            self.assertGreaterEqual(
                len(res_bypass.bypassed_swears),
                1,
                f"Failed to flag bypass attempt: {bypass_text!r}",
            )

        # Innocent words must NOT trigger swear detector
        res_clean = analyze_message(
            "Тебе себе себя веб вебинар просрочка схуднути похудеть хлеб мебель учебник cocktail class assistant употреблять оскорблять web rebel celebrate"
        )
        self.assertEqual(res_clean.swears, [])

    def test_favorite_words_exclude_stop_words(self) -> None:
        res = analyze_message("Це просто дуже смачна піца і піца для мене")
        self.assertIn("піца", res.favorite_candidates)
        self.assertNotIn("просто", res.favorite_candidates)
        self.assertNotIn("дуже", res.favorite_candidates)

    def test_sin_score_scales_with_behavior(self) -> None:
        clean = compute_sin_score(messages_count=20, swear_count=0, typo_count=0, caps_count=0)
        chaotic = compute_sin_score(messages_count=20, swear_count=15, typo_count=10, caps_count=5)
        self.assertLess(clean, 10)
        self.assertGreater(chaotic, 80)


if __name__ == "__main__":
    unittest.main()
