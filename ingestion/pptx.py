"""Read bounded PresentationML parts without Office, macros, or external fetches."""

import io
import posixpath
import stat
import zipfile
from pathlib import PurePosixPath
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET

from .adapters import image_pixels, jpeg_preview, unit
from .inspect_pdf import InspectionError, MIB

NS = {"p": "http://schemas.openxmlformats.org/presentationml/2006/main",
      "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
SLIDE_REL = NS["r"] + "/slide"


def require(condition, message):
    if not condition:
        raise InspectionError(message)


class Package:
    def __init__(self, data):
        self.zip = zipfile.ZipFile(io.BytesIO(data))
        try:
            infos = self.zip.infolist()
            require(1 <= len(infos) <= 1000, "PPTX exceeds its 1,000-entry budget.")
            names = set()
            for info in infos:
                name = info.filename
                require(name and name == info.orig_filename and not name.startswith("/") and "\\" not in name and ":" not in name
                        and ".." not in PurePosixPath(name).parts and name.casefold() not in names,
                        "Unsafe or duplicate PPTX package path.")
                names.add(name.casefold())
                require(not (info.flag_bits & 1) and not stat.S_ISLNK(info.external_attr >> 16),
                        "Encrypted or symbolic-link PPTX entries are unsupported.")
                require(info.file_size <= 8 * MIB and info.file_size / max(1, info.compress_size) <= 200,
                        "PPTX entry exceeds size or compression-ratio limits.")
            require(sum(i.file_size for i in infos) <= 32 * MIB, "PPTX expanded content exceeds 32 MiB.")
            require(not any("vbaproject" in name for name in names), "Macro content is unsupported.")
            self.names = {i.filename for i in infos}
        except Exception:
            self.zip.close()
            raise

    def read(self, name):
        require(name in self.names, f"PPTX references a missing package part: {name}")
        return self.zip.read(name)

    def xml(self, name):
        data = self.read(name)
        require(len(data) <= 2 * MIB and b"\x00" not in data and b"<!DOCTYPE" not in data.upper()
                and b"<!ENTITY" not in data.upper(), "PPTX XML exceeds limits or uses unsupported declarations/encoding.")
        return ET.fromstring(data)

    def relationships(self, part):
        path = PurePosixPath(part)
        rel_path = str(path.parent / "_rels" / (path.name + ".rels")) if part else "_rels/.rels"
        if rel_path not in self.names:
            return {}
        root = self.xml(rel_path)
        require(root.tag == f"{{{REL_NS}}}Relationships", "Unsupported relationship namespace.")
        result = {}
        for item in root:
            identity, target = item.get("Id"), item.get("Target", "")
            require(identity and identity not in result, "Duplicate or missing relationship ID.")
            external = item.get("TargetMode") == "External"
            if not external:
                decoded = unquote(target)
                require(not urlsplit(decoded).scheme and not urlsplit(decoded).netloc and "\\" not in decoded
                        and not urlsplit(decoded).query and not urlsplit(decoded).fragment,
                        "Unsafe internal PPTX relationship target.")
                target = posixpath.normpath(decoded.lstrip("/") if decoded.startswith("/")
                                          else posixpath.join(str(path.parent) if part else "", decoded))
                require(target not in {".", ".."} and not target.startswith("../"), "Relationship escapes package root.")
            result[identity] = {"target": target, "external": external, "type": item.get("Type", "")}
        return result

    def close(self):
        self.zip.close()


def paragraphs(element):
    output = []
    for paragraph in element.findall(".//a:p", NS):
        text, runs = [], []
        for child in paragraph:
            local = child.tag.split("}")[-1]
            if local == "br":
                text.append("\n")
                runs.append({"text": "\n", "baseline": None})
            elif local in {"r", "fld"}:
                value = child.find("a:t", NS)
                content = value.text or "" if value is not None else ""
                properties = child.find("a:rPr", NS)
                runs.append({"text": content, "baseline": properties.get("baseline") if properties is not None else None})
                text.append(content)
        output.append({"text": "".join(text), "runs": runs})
    return output


class PptxAdapter:
    def __init__(self, data, config, *, max_pages=80):
        self.package = Package(data)
        self.config = config
        try:
            content_types = self.package.xml("[Content_Types].xml")
            types = [e.get("ContentType", "") for e in content_types]
            require(not any("macroenabled" in t.lower() for t in types), "Macro-enabled content is unsupported.")
            require("application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml" in types,
                    "Package is not a macro-free PresentationML presentation.")
            roots = [r for r in self.package.relationships("").values() if r["type"] == NS["r"] + "/officeDocument"]
            require(len(roots) == 1 and not roots[0]["external"], "PPTX needs one internal presentation root.")
            self.presentation_part = roots[0]["target"]
            presentation = self.package.xml(self.presentation_part)
            require(presentation.tag == f"{{{NS['p']}}}presentation", "Unsupported presentation namespace.")
            size = presentation.find("p:sldSz", NS)
            require(size is not None, "PPTX slide dimensions are missing.")
            self.width, self.height = int(size.get("cx", "0")), int(size.get("cy", "0"))
            require(0 < self.width <= 100_000_000 and 0 < self.height <= 100_000_000, "Invalid PPTX slide dimensions.")
            relationships = self.package.relationships(self.presentation_part)
            self.slides = []
            seen = set()
            for node in presentation.findall("p:sldIdLst/p:sldId", NS):
                rid = node.get(f"{{{NS['r']}}}id")
                require(rid in relationships and rid not in seen, "Missing or duplicate slide relationship.")
                seen.add(rid)
                relation = relationships[rid]
                require(not relation["external"] and relation["type"] == SLIDE_REL, "Slide relationship must be internal.")
                self.slides.append(relation["target"])
            self.count = len(self.slides)
            require(1 <= self.count <= max_pages, f"PPTX must contain between 1 and {max_pages} slides.")
        except Exception:
            self.close()
            raise

    def geometry(self, element, grouped):
        transform = element.find("p:spPr/a:xfrm", NS)
        if transform is None:
            transform = element.find("p:xfrm", NS)
        if grouped or transform is None:
            return None
        if any(transform.get(k) not in (None, "0", "false") for k in ("rot", "flipH", "flipV")):
            return None
        offset, extent = transform.find("a:off", NS), transform.find("a:ext", NS)
        if offset is None or extent is None:
            return None
        x, y, w, h = (int(offset.get("x", "0")), int(offset.get("y", "0")),
                       int(extent.get("cx", "0")), int(extent.get("cy", "0")))
        if not (0 <= x < x + w <= self.width and 0 <= y < y + h <= self.height):
            return None
        return [x / self.width, y / self.height, (x + w) / self.width, (y + h) / self.height]

    def extract(self, number):
        require(1 <= number <= self.count, "Slide unit is outside the source.")
        part = self.slides[number - 1]
        slide = self.package.xml(part)
        require(slide.tag == f"{{{NS['p']}}}sld", "Unsupported slide namespace.")
        relations = self.package.relationships(part)
        tree = slide.find("p:cSld/p:spTree", NS)
        require(tree is not None, "Slide shape tree is missing.")
        result = unit(number, "slide", self.width, self.height)
        result.update(source_part=part, native_units="EMU", hidden=slide.get("show") in {"0", "false"},
                      rendering_status="not_available", ocr={"status": "not_requested_for_slides"})
        issues = result["issues"]
        issues.extend(["slide_render_unavailable", "reading_order_unverified", "master_layout_and_theme_not_resolved",
                       "scientific_content_unverified"])
        if self.config["ocr"] != "disabled":
            issues.append("slide_ocr_unsupported_without_rendering")
        if slide.find("p:timing",NS) is not None or slide.find("p:transition",NS) is not None:
            issues.append("animations_transitions_not_rendered")
        for relation in relations.values():
            if relation["external"]:
                issues.append("external_relationship_not_fetched")
            if relation["type"].endswith("/notesSlide"):
                issues.append("speaker_notes_not_ingested")
        assets, identities = {}, set()

        def visit(parent, prefix="", grouped=False):
            require(prefix.count("/") <= 16, "Slide group nesting exceeds 16 levels.")
            for order, element in enumerate(parent):
                local = element.tag.split("}")[-1]
                if local in {"nvGrpSpPr", "grpSpPr", "extLst"}:
                    continue
                identity = f"{prefix}{order}"
                if local == "grpSp":
                    issues.append("group_transform_not_resolved")
                    visit(element, identity + "/", True)
                    continue
                require(len(result["blocks"]) < 250, "Slide exceeds 250 extraction blocks.")
                require(identity not in identities, "Duplicate slide block identity.")
                identities.add(identity)
                block = {"id": identity, "kind": local, "bbox": self.geometry(element, grouped),
                         "eligible_for_answer_index": False, "flags": []}
                if block["bbox"] is None:
                    block["flags"].append("geometry_unresolved")
                if local == "sp":
                    block.update(kind="text_or_shape", paragraphs=paragraphs(element))
                    block["text"] = "\n".join(p["text"] for p in block["paragraphs"])
                    block["flags"].append("shape_drawing_not_rendered")
                    if any("officeDocument/2006/math" in n.tag for n in element.iter()):
                        block["flags"].append("equation_markup_not_interpreted")
                elif local == "pic":
                    block["kind"] = "image"
                    blip = element.find(".//a:blip", NS)
                    rid = blip.get(f"{{{NS['r']}}}embed") if blip is not None else None
                    relation = relations.get(rid)
                    if relation and not relation["external"] and relation["type"].endswith("/image"):
                        block["source_part"] = relation["target"]
                        if len(assets) >= 8:
                            block["flags"].append("embedded_preview_budget_exceeded")
                        else:
                            try:
                                pixels, metadata = image_pixels(self.package.read(relation["target"]))
                                try:
                                    name = f"unit-{number:03d}-image-{len(assets):02d}.jpg"
                                    assets[name] = jpeg_preview(pixels)
                                finally:
                                    pixels.close()
                                block.update(preview=name, image_metadata=metadata,
                                             preview_scope="embedded_image_not_rendered_slide")
                            except (OSError, ValueError) as error:
                                block["flags"].append("embedded_image_preview_unavailable:" + type(error).__name__)
                    else:
                        block["flags"].append("linked_or_missing_image_not_fetched")
                    if element.find(".//a:srcRect", NS) is not None:
                        block["flags"].append("slide_image_crop_not_applied_to_embedded_preview")
                elif local == "graphicFrame":
                    table = element.find(".//a:tbl", NS)
                    if table is None:
                        block["kind"] = "unsupported_graphic"
                        block["flags"].append("chart_smartart_or_graphic_not_interpreted")
                    else:
                        rows = table.findall("a:tr", NS)
                        require(len(rows) <= 64, "Slide table exceeds 64 rows.")
                        block.update(kind="table", rows=[])
                        for row in rows:
                            cells = row.findall("a:tc", NS)
                            require(len(cells) <= 32, "Slide table exceeds 32 columns.")
                            block["rows"].append([{"paragraphs": paragraphs(c), "merge_attributes": dict(c.attrib),
                                "eligible_for_answer_index": False} for c in cells])
                        block["flags"].append("table_layout_and_merges_unverified")
                else:
                    block["flags"].append("unsupported_slide_object_not_rendered")
                result["blocks"].append(block)
        visit(tree)
        result["issues"] = sorted(set(issues))
        return result, assets

    def close(self):
        self.package.close()
