"""Synthetic format fixtures; unsupported content is never silent success."""

import io
import unittest
from unittest.mock import patch
import zipfile

from PIL import Image

from ingestion.adapters import ImageAdapter, identify, open_adapter
from ingestion.fixtures import png_bytes, pptx_bytes, pptx_parts
from ingestion.inspect_pdf import InspectionError
from ingestion.ocr import OcrUnavailable
from ingestion.pptx import Package

CONFIG = {"ocr":"disabled","language":"en-US"}


class AdapterTests(unittest.TestCase):
    def test_image_preview_keeps_original_dimensions_and_missing_ocr_explicit(self):
        data = png_bytes()
        adapter = ImageAdapter(data,CONFIG)
        try:
            result,assets = adapter.extract(1)
            self.assertEqual((result["width"],result["height"]),(640,360))
            self.assertEqual(result["ocr"]["status"],"not_requested")
            self.assertIn("image_text_not_transcribed_ocr_disabled",result["issues"])
            self.assertEqual(len(assets),1)
            self.assertFalse(result["eligible_for_answer_index"])
            self.assertEqual(data,png_bytes())
        finally: adapter.close()

    def test_exif_orientation_is_applied_once_and_recorded(self):
        image = Image.new("RGB",(80,40),"white")
        exif = image.getexif(); exif[274] = 6
        data = io.BytesIO();image.save(data,format="JPEG",exif=exif);image.close()
        adapter = ImageAdapter(data.getvalue(),CONFIG)
        try:
            result,_ = adapter.extract(1)
            self.assertEqual((result["width"],result["height"]),(40,80))
            self.assertEqual(result["image_metadata"]["original_size"],[80,40])
            self.assertEqual(result["image_metadata"]["exif_orientation"],6)
        finally: adapter.close()

    def test_corrupt_animated_and_oversized_images_fail(self):
        with self.assertRaises(OSError): ImageAdapter(b"not an image",CONFIG)
        im = Image.new("RGB",(10,10),"white"); data = io.BytesIO()
        im.save(data,format="PNG",save_all=True,append_images=[Image.new("RGB",(10,10),"black")]);im.close()
        with self.assertRaisesRegex(InspectionError,"multi-frame"):
            ImageAdapter(data.getvalue(),CONFIG)
        with patch("ingestion.adapters.MAX_PIXELS",1), self.assertRaisesRegex(InspectionError,"megapixel"):
            ImageAdapter(png_bytes(),CONFIG)

    def test_ocr_failure_cannot_turn_into_successful_empty_transcription(self):
        adapter = ImageAdapter(png_bytes(),{"ocr":"windows","language":"en-US"})
        try:
            with patch("ingestion.adapters.WindowsOcr.recognize",side_effect=OcrUnavailable("fixture unavailable")):
                with self.assertRaisesRegex(OcrUnavailable,"unavailable"):
                    adapter.extract(1)
        finally: adapter.close()

    def test_completed_ocr_with_no_or_sparse_text_keeps_the_transcription_gap_visible(self):
        for text,issue in [("", "ocr_returned_no_text"),("S NO x 10", "sparse_ocr_text_requires_review")]:
            adapter=ImageAdapter(png_bytes(),{"ocr":"windows","language":"en-US"})
            try:
                with patch("ingestion.adapters.ocr_image",return_value={"status":"recognized_unverified","text":text}):
                    result,assets=adapter.extract(1)
                self.assertIn(issue,result["issues"]);self.assertEqual(result["ocr"]["text"],text)
                self.assertFalse(result["eligible_for_answer_index"]);self.assertTrue(assets)
            finally:adapter.close()

    def test_slide_order_runs_tables_and_embedded_images_survive(self):
        adapter = open_adapter("pptx",pptx_bytes(),CONFIG)
        try:
            result,assets = adapter.extract(1)
            self.assertEqual(result["source_part"],"ppt/slides/slide2.xml")
            self.assertIn("C≡N",result["blocks"][0]["text"])
            self.assertEqual(result["blocks"][0]["paragraphs"][1]["runs"][1]["baseline"],"-25000")
            table = result["blocks"][1]
            self.assertEqual(table["rows"][1][0]["merge_attributes"]["gridSpan"],"2")
            self.assertIn("table_layout_and_merges_unverified",table["flags"])
            self.assertEqual(len(assets),1)
            self.assertEqual(result["blocks"][2]["preview_scope"],"embedded_image_not_rendered_slide")
            self.assertIn("external_relationship_not_fetched",result["issues"])
            self.assertIsNone(result["preview"])
            self.assertEqual(result["rendering_status"],"not_available")
        finally: adapter.close()

    def test_hidden_grouped_and_chart_content_is_accounted_without_fake_geometry(self):
        adapter = open_adapter("pptx",pptx_bytes(),CONFIG)
        try:
            result,_ = adapter.extract(2)
            self.assertTrue(result["hidden"])
            self.assertIsNone(result["blocks"][0]["bbox"])
            self.assertIn("group_transform_not_resolved",result["issues"])
            self.assertEqual(result["blocks"][1]["kind"],"unsupported_graphic")
        finally: adapter.close()

    def test_slide_ocr_is_explicitly_unsupported_without_a_render(self):
        adapter = open_adapter("pptx",pptx_bytes(),{"ocr":"windows","language":"en-US"})
        try:
            result,_ = adapter.extract(1)
            self.assertIn("slide_ocr_unsupported_without_rendering",result["issues"])
        finally: adapter.close()

    def test_missing_slide_does_not_make_remaining_slides_disappear(self):
        parts = pptx_parts(); del parts["ppt/slides/slide2.xml"]
        adapter = open_adapter("pptx",pptx_bytes(parts),CONFIG)
        try:
            self.assertEqual(adapter.count,2)
            with self.assertRaisesRegex(InspectionError,"missing package part"): adapter.extract(1)
            self.assertTrue(adapter.extract(2)[0]["hidden"])
        finally: adapter.close()

    def test_package_traversal_duplicate_paths_xml_entities_and_macros_are_rejected(self):
        for name in ("../escape","/absolute","C:/wrong"):
            parts = pptx_parts();parts[name]=b"bad"
            with self.assertRaisesRegex(InspectionError,"path"): open_adapter("pptx",pptx_bytes(parts),CONFIG)
        parts = pptx_parts();parts["ppt/wrong"] = b"bad"
        hostile = pptx_bytes(parts).replace(b"ppt/wrong",b"ppt\\wrong")
        with self.assertRaisesRegex(InspectionError,"path"): open_adapter("pptx",hostile,CONFIG)
        parts = pptx_parts();parts["PPT/presentation.xml"]="duplicate on Windows"
        with self.assertRaisesRegex(InspectionError,"duplicate"): open_adapter("pptx",pptx_bytes(parts),CONFIG)
        parts = pptx_parts();parts["ppt/vbaProject.bin"]=b"not executed"
        with self.assertRaisesRegex(InspectionError,"Macro"): open_adapter("pptx",pptx_bytes(parts),CONFIG)
        parts = pptx_parts();parts["ppt/presentation.xml"]='<!DOCTYPE x [<!ENTITY x "bad">]><x>&x;</x>'
        with self.assertRaisesRegex(InspectionError,"declarations"): open_adapter("pptx",pptx_bytes(parts),CONFIG)

    def test_zip_expansion_and_external_slide_relationship_are_rejected(self):
        parts = pptx_parts();parts["ppt/media/bomb.bin"]=b"x"*100000
        with self.assertRaisesRegex(InspectionError,"compression-ratio"):
            Package(pptx_bytes(parts))
        parts = pptx_parts()
        parts["ppt/_rels/presentation.xml.rels"]=parts["ppt/_rels/presentation.xml.rels"].replace('Target="slides/slide2.xml"','Target="https://example.invalid/remote" TargetMode="External"')
        with self.assertRaisesRegex(InspectionError,"internal"): open_adapter("pptx",pptx_bytes(parts),CONFIG)

    def test_legacy_ppt_and_macro_enabled_inputs_are_not_misidentified(self):
        for name in ("sample.ppt","sample.pptm"):
            with self.assertRaisesRegex(InspectionError,"not supported"): identify(name)
        with self.assertRaisesRegex(InspectionError,"signature"):
            open_adapter("pdf",b"wrong format",CONFIG)


if __name__ == "__main__": unittest.main()
