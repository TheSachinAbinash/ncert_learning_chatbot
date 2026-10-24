"""Bounded local source adapters. Output is extraction, never approved evidence."""

import hashlib
import io
import os
import tempfile
import warnings
from importlib.metadata import version
from pathlib import Path

from PIL import Image, ImageOps

from .inspect_pdf import InspectionError, MAX_PAGES, MAX_SOURCE_BYTES, inspect_page
from .ocr import OcrUnavailable, WindowsOcr, map_candidate
from .region_inputs import image_region,pdf_geometry,pdf_region,signature as region_signature

ADAPTER_VERSION = "local-units-v1"
MAX_PIXELS = 24_000_000


def image_pixels(data):
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with Image.open(io.BytesIO(data)) as image:
            if image.format not in {"PNG", "JPEG"}:
                raise InspectionError("Only PNG and JPEG images are supported by this adapter.")
            if getattr(image, "n_frames", 1) != 1:
                raise InspectionError("Animated or multi-frame images need a separate adapter.")
            if image.width * image.height > MAX_PIXELS:
                raise InspectionError("Image exceeds the 24 megapixel decoded-image limit.")
            original_size = image.size
            orientation = image.getexif().get(274, 1)
            oriented = ImageOps.exif_transpose(image)
            alpha = "A" in oriented.getbands() or "transparency" in oriented.info
            if alpha:
                rgba = oriented.convert("RGBA")
                background = Image.new("RGBA",rgba.size,"white")
                pixels = Image.alpha_composite(background,rgba).convert("RGB")
                rgba.close();background.close()
            else:
                pixels = oriented.convert("RGB")
            oriented.close()
    return pixels, {"original_size": list(original_size), "exif_orientation": orientation,
                    "oriented_size": list(pixels.size), "alpha_background": "white" if alpha else None}


def jpeg_preview(image):
    preview = image.copy()
    preview.thumbnail((1100, 1100))
    output = io.BytesIO()
    preview.save(output, format="JPEG", quality=85)
    preview.close()
    return output.getvalue()


def unit(number, kind, width, height):
    return {"schema_version": 1, "unit_number": number, "kind": kind, "status": "needs_review",
            "width": width, "height": height, "coordinate_system": "normalized_top_left",
            "blocks": [], "issues": [], "preview": None, "eligible_for_answer_index": False}


def ocr_image(image, config):
    if config["ocr"] == "disabled":
        return {"status": "not_requested", "text": None, "eligible_for_answer_index": False}
    temporary_root = Path(os.environ.get("NCERT_WORKER_TEMP", "tmp/ingestion-jobs/ocr")).resolve()
    temporary_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=temporary_root) as directory:
        workspace = Path(directory).resolve()
        if not workspace.is_relative_to(temporary_root):
            raise InspectionError("OCR temporary directory escaped its root.")
        pixels = image.copy()
        pixels.thumbnail((2400, 2400))
        image_path = workspace / "source.png"
        pixels.save(image_path)
        if image_path.stat().st_size > 8 * 1024 * 1024:
            raise InspectionError("OCR input exceeds 8 MiB.")
        candidate = {"id": "whole-unit", "path": str(image_path), "method": "full_page",
                     "width": pixels.width, "height": pixels.height, "bbox": [0, 0, 1, 1], "flags": []}
        pixels.close()
        adapter = WindowsOcr(language=config["language"])
        response = adapter.recognize([candidate], workspace)
        result = map_candidate(response["results"][0], candidate)
        if result["status"] == "failed":
            raise OcrUnavailable(result.get("error", "Local OCR failed."))
        result["engine"] = {k: response[k] for k in ("engine", "language", "platform_version") if k in response}
        return result


def ocr_gap_issues(result):
    """A completed OCR call can still leave the source entirely untranscribed."""
    if result.get("status")!="recognized_unverified":
        return []
    text=result.get("text") or ""
    if not text.strip():
        return ["ocr_returned_no_text"]
    return ["sparse_ocr_text_requires_review"] if len(text.split())<25 else []


class ImageAdapter:
    def __init__(self, data, config):
        self.image, self.metadata = image_pixels(data)
        self.config, self.count = config, 1

    def extract(self, number):
        if number != 1:
            raise InspectionError("Image unit is outside the source.")
        result = unit(1, "image", self.image.width, self.image.height)
        result["native_units"] = "oriented_pixels"
        result["image_metadata"] = self.metadata
        result["preview"] = "unit-001.jpg"
        result["ocr"] = ocr_image(self.image, self.config)
        result["issues"].extend(ocr_gap_issues(result["ocr"]))
        result["blocks"] = [{"id": "image", "kind": "image", "bbox": [0, 0, 1, 1],
                             "role": "unclassified", "eligible_for_answer_index": False}]
        if self.config["ocr"] == "disabled":
            result["issues"].append("image_text_not_transcribed_ocr_disabled")
        result["issues"].extend(["scientific_content_unverified", "ocr_language_not_auto_detected"])
        return result, {result["preview"]: jpeg_preview(self.image)}

    def close(self):
        self.image.close()

    def vision_pixels(self, number):
        """Historical whole-page preparation, retained only for comparison."""
        if number!=1:raise InspectionError("Image unit is outside the source.")
        pixels=self.image.copy();pixels.thumbnail((2400,2400));return pixels

    def vision_region(self,number,bounds):
        if number!=1:raise InspectionError('Image unit is outside the source.')
        return image_region(self.image,self.metadata,bounds)


class PdfAdapter:
    def __init__(self, data, config, *, max_pages=MAX_PAGES):
        import pdfplumber
        import pypdfium2 as pdfium
        from pypdf import PdfReader
        self.config = config
        self.reference = PdfReader(io.BytesIO(data))
        if self.reference.is_encrypted:
            raise InspectionError("Encrypted PDF is not supported.")
        self.count = len(self.reference.pages)
        if not 1 <= self.count <= max_pages:
            raise InspectionError(f"PDF exceeds the {max_pages}-page limit or is empty.")
        self.native = pdfplumber.open(io.BytesIO(data))
        try:
            self.rendered = pdfium.PdfDocument(data)
        except Exception:
            self.native.close()
            raise
        if len(self.native.pages) != self.count or len(self.rendered) != self.count:
            self.close()
            raise InspectionError("PDF extractors disagree on page count.")

    def extract(self, number):
        if not 1 <= number <= self.count:
            raise InspectionError("PDF unit is outside the source.")
        page = self.native.pages[number - 1]
        try:
            rendered = self.rendered[number - 1]
            try:
                geometry=pdf_geometry(rendered,self.reference.pages[number-1],page)
                viewport=geometry['native_viewport']
                visible=page if list(page.bbox)==viewport else page.crop(tuple(viewport),strict=False)
                native = inspect_page(visible, self.reference.pages[number - 1].extract_text() or "",origin=viewport[:2])
                width, height = rendered.get_size()
                if abs(width - visible.width) > .5 or abs(height - visible.height) > .5:
                    raise InspectionError("PDF renderer/extractor geometry differs.")
                bitmap = rendered.render(scale=min(3, 2400 / max(width, height)))
                try:
                    image = bitmap.to_pil().convert("RGB")
                finally:
                    bitmap.close()
            finally:
                rendered.close()
            try:
                result = unit(number, "pdf_page", width, height)
                result["native_units"] = "PDF_points"
                result["native"] = native  # Original PDF-point geometry stays explicitly labeled.
                result["native_coordinate_system"] = "PDF points, displayed CropBox top-left"
                result['source_geometry']=geometry
                native['coordinate_system']=result['native_coordinate_system']
                native['reference_text_scope']='full MediaBox; may include content outside displayed CropBox'
                result["blocks"] = [{"id": "native-page", "kind": "text", "bbox": [0, 0, 1, 1],
                                     "text": native["native_text"], "eligible_for_answer_index": False}]
                result["ocr"] = ocr_image(image, self.config)
                result["issues"] = list(native["flags"])
                result["issues"].extend(ocr_gap_issues(result["ocr"]))
                if native["raster_regions"] and self.config["ocr"] == "disabled":
                    result["issues"].append("raster_text_not_transcribed_ocr_disabled")
                result["preview"] = f"unit-{number:03d}.jpg"
                return result, {result["preview"]: jpeg_preview(image)}
            finally:
                image.close()
        finally:
            page.close()

    def close(self):
        self.native.close()
        self.rendered.close()

    def vision_pixels(self, number):
        """Historical whole-page preparation, retained only for comparison."""
        if not 1<=number<=self.count:raise InspectionError("PDF unit is outside the source.")
        page=self.rendered[number-1]
        try:
            width,height=page.get_size();bitmap=page.render(scale=min(3,2400/max(width,height)))
            try:return bitmap.to_pil().convert('RGB')
            finally:bitmap.close()
        finally:page.close()

    def vision_region(self,number,bounds):
        if not 1<=number<=self.count:raise InspectionError('PDF unit is outside the source.')
        page=self.rendered[number-1]
        try:return pdf_region(page,pdf_geometry(page,self.reference.pages[number-1],self.native.pages[number-1]),bounds)
        finally:page.close()


def identify(path):
    suffix = Path(path).suffix.lower()
    if suffix in {".png", ".jpg", ".jpeg"}:
        return "image"
    if suffix == ".pdf":
        return "pdf"
    if suffix == ".pptx":
        return "pptx"
    if suffix in {".ppt", ".pptm"}:
        raise InspectionError("Legacy PPT and macro-enabled PPTM are not supported. Export a macro-free PPTX first.")
    raise InspectionError("Supported inputs are PDF, PNG, JPEG, and macro-free PPTX.")


def runtime_signature(config):
    names=["adapters.py", "pptx.py", "windows_ocr.ps1",'inspect_pdf.py','ocr.py','region_inputs.py']
    if config.get('vision'):names.extend(['vision_adapter.py','vision_protocol.py','jobs.py','unit_review.py'])
    paths={name:Path(__file__).with_name(name) for name in names}
    if config.get('vision'):
        paths['review_contract.py']=Path(__file__).with_name('review_contract.py')
        paths['contracts/review-v2.schema.json']=Path(__file__).resolve().parents[1]/'contracts/review-v2.schema.json'
    import pypdfium2 as pdfium
    return {"adapter": ADAPTER_VERSION, "packages": {p: version(p) for p in ("Pillow", "pdfplumber", "pdfminer.six", "pypdf", "pypdfium2")},
            'pdfium_version':pdfium.PDFIUM_INFO.version,'vision_preparation':region_signature() if config.get('vision') else None,
            "code_sha256": {name: hashlib.sha256(path.read_bytes()).hexdigest() for name,path in paths.items()}, "config": config}


def open_adapter(kind, data, config, *, max_pages=MAX_PAGES, max_source_bytes=MAX_SOURCE_BYTES):
    if len(data) > max_source_bytes:
        raise InspectionError(f"Source exceeds {max_source_bytes // (1024 * 1024)} MiB.")
    try:
        if kind == "image":
            return ImageAdapter(data, config)
        if kind == "pdf":
            if not data.startswith(b"%PDF-"):
                raise InspectionError("Input does not have a PDF signature.")
            return PdfAdapter(data, config, max_pages=max_pages)
        if kind == "pptx":
            from .pptx import PptxAdapter
            return PptxAdapter(data, config, max_pages=max_pages)
        raise InspectionError("Unknown adapter.")
    except InspectionError:
        raise
    except Exception as error:
        raise InspectionError(f"Source adapter could not open input ({type(error).__name__}): {str(error)[:300]}") from error
