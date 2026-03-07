# -*- coding: utf-8 -*-

import unittest

from services.url_service import (
    extract_answer_id,
    extract_article_id,
    is_valid_answer_url,
    is_valid_article_url,
    is_valid_zhihu_url,
    parse_answer_url,
    parse_article_url,
    parse_zhihu_url,
)


class UrlValidationTests(unittest.TestCase):
    def test_valid_answer_url(self):
        url = "https://www.zhihu.com/question/123456/answer/987654"
        self.assertTrue(is_valid_answer_url(url))
        parsed = parse_answer_url(url)
        self.assertEqual(parsed["question_id"], "123456")
        self.assertEqual(parsed["answer_id"], "987654")
        self.assertEqual(extract_answer_id(url), "987654")

    def test_invalid_answer_url(self):
        url = "https://www.zhihu.com/question/123456"
        self.assertFalse(is_valid_answer_url(url))
        self.assertIsNone(parse_answer_url(url))
        with self.assertRaises(ValueError):
            extract_answer_id(url)

    def test_valid_article_url(self):
        url = "https://zhuanlan.zhihu.com/p/1990378803617371940?share_code=abc"
        self.assertTrue(is_valid_article_url(url))
        self.assertTrue(is_valid_zhihu_url(url))
        parsed = parse_article_url(url)
        self.assertEqual(parsed["kind"], "article")
        self.assertEqual(parsed["article_id"], "1990378803617371940")
        self.assertEqual(parse_zhihu_url(url)["kind"], "article")
        self.assertEqual(extract_article_id(url), "1990378803617371940")


if __name__ == "__main__":
    unittest.main()
