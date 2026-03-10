# -*- coding: utf-8 -*-

import unittest

from answer import _is_blocked_page_url, _is_gate_page_data
from services.archive_service import _answer_is_blocked


class AnswerBlockDetectionTests(unittest.TestCase):
    def test_unhuman_url_is_blocked(self):
        self.assertTrue(
            _is_blocked_page_url(
                "https://www.zhihu.com/account/unhuman?type=Q8J2L3",
                "https://www.zhihu.com/question/1/answer/2",
            )
        )

    def test_target_url_is_not_blocked(self):
        target = "https://www.zhihu.com/question/1/answer/2"
        self.assertFalse(_is_blocked_page_url(target, target))

    def test_answer_bundle_with_block_flag_is_blocked(self):
        self.assertTrue(_answer_is_blocked({"blocked": True, "title": "", "content_md": ""}))

    def test_empty_answer_with_redirected_page_url_is_blocked(self):
        self.assertTrue(
            _answer_is_blocked(
                {
                    "blocked": False,
                    "title": "",
                    "content_md": "",
                    "page_url": "https://www.zhihu.com/account/unhuman?type=Q8J2L3",
                }
            )
        )

    def test_gate_page_features_are_detected(self):
        self.assertTrue(
            _is_gate_page_data(
                {
                    "content_html": "",
                    "login_button_visible": True,
                    "password_input_visible": False,
                    "verification_text_detected": False,
                }
            )
        )

    def test_real_content_is_not_treated_as_gate(self):
        self.assertFalse(
            _is_gate_page_data(
                {
                    "content_html": "<p>ok</p>",
                    "login_button_visible": True,
                    "password_input_visible": True,
                    "verification_text_detected": True,
                }
            )
        )
