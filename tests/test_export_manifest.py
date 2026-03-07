# -*- coding: utf-8 -*-

import os
import tempfile
import unittest

from services.storage_service import (
    build_artifact,
    build_manifest,
    build_output_dir,
    write_json_file,
    write_text_file,
)


class ExportManifestTests(unittest.TestCase):
    def test_build_output_dir_and_manifest(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output_dir, folder_name = build_output_dir(temp_dir, "作者", "标题")
            self.assertTrue(os.path.isdir(output_dir))
            self.assertIn("作者", folder_name)

            answer_path = write_text_file(os.path.join(output_dir, "answer.md"), "# test")
            answer_json_path = write_json_file(os.path.join(output_dir, "answer.json"), {"title": "test"})
            artifacts = [
                build_artifact("answer_markdown", answer_path, "回答 Markdown"),
                build_artifact("answer_json", answer_json_path, "回答 JSON"),
            ]
            manifest = build_manifest(
                target={"url": "https://www.zhihu.com/question/1/answer/2", "answer_id": "2", "question_id": "1"},
                mode="all",
                order="both",
                output_dir=output_dir,
                title="标题",
                author="作者",
                artifacts=artifacts,
                stats={"total_seconds": 1.23},
                warnings=[],
            )
            manifest_path = write_json_file(os.path.join(output_dir, "manifest.json"), manifest)
            self.assertTrue(os.path.isfile(manifest_path))
            self.assertEqual(manifest["files"], [answer_path, answer_json_path])
            self.assertEqual(manifest["artifacts"][0]["kind"], "answer_markdown")


if __name__ == "__main__":
    unittest.main()
