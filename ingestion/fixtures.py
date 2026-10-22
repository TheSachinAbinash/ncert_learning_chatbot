"""Tiny original parser fixtures, not a presentation or learning-content release."""

import io
from pathlib import Path
import zipfile

from PIL import Image, ImageDraw
from reportlab.pdfgen import canvas

from .pptx import NS, REL_NS


def png_bytes():
    image = Image.new("RGB", (640, 360), "white")
    drawing = ImageDraw.Draw(image)
    drawing.text((45, 60), "OWN INGESTION FIXTURE\n\nNaCl    C=C\n\nUnit 1", fill="black", font_size=28)
    output = io.BytesIO(); image.save(output, format="PNG"); image.close()
    return output.getvalue()


def pptx_parts():
    presentation = f'''<p:presentation xmlns:p="{NS['p']}" xmlns:r="{NS['r']}">
      <p:sldIdLst><p:sldId id="256" r:id="rB"/><p:sldId id="257" r:id="rA"/></p:sldIdLst>
      <p:sldSz cx="9144000" cy="5143500"/></p:presentation>'''
    text = '''<p:sp><p:spPr><a:xfrm><a:off x="500000" y="500000"/><a:ext cx="7000000" cy="1000000"/></a:xfrm></p:spPr>
      <p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:t>First in presentation order: C≡N</a:t></a:r></a:p>
      <a:p><a:r><a:t>H</a:t></a:r><a:r><a:rPr baseline="-25000"/><a:t>2</a:t></a:r><a:r><a:t>O</a:t></a:r></a:p></p:txBody></p:sp>'''
    table = '''<p:graphicFrame><p:xfrm><a:off x="500000" y="1700000"/><a:ext cx="7000000" cy="1200000"/></p:xfrm>
      <a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table"><a:tbl>
      <a:tblPr/><a:tblGrid><a:gridCol w="3500000"/><a:gridCol w="3500000"/></a:tblGrid>
      <a:tr h="600000"><a:tc><a:txBody><a:p><a:r><a:t>Label</a:t></a:r></a:p></a:txBody></a:tc>
      <a:tc><a:txBody><a:p><a:r><a:t>Value</a:t></a:r></a:p></a:txBody></a:tc></a:tr>
      <a:tr h="600000"><a:tc gridSpan="2"><a:txBody><a:p><a:r><a:t>Own sample</a:t></a:r></a:p></a:txBody></a:tc>
      <a:tc hMerge="1"><a:txBody><a:p/></a:txBody></a:tc></a:tr></a:tbl></a:graphicData></a:graphic></p:graphicFrame>'''
    picture = '''<p:pic><p:nvPicPr><p:cNvPr id="3" name="Fixture image"/></p:nvPicPr>
      <p:blipFill><a:blip r:embed="image"/><a:srcRect l="10000"/></p:blipFill>
      <p:spPr><a:xfrm><a:off x="500000" y="3100000"/><a:ext cx="2000000" cy="1200000"/></a:xfrm></p:spPr></p:pic>'''
    def slide(body, hidden=False):
        return f'<p:sld xmlns:p="{NS["p"]}" xmlns:a="{NS["a"]}" xmlns:r="{NS["r"]}" show="{0 if hidden else 1}"><p:cSld><p:spTree><p:nvGrpSpPr/><p:grpSpPr/>{body}</p:spTree></p:cSld></p:sld>'
    second = '''<p:grpSp><p:nvGrpSpPr><p:cNvPr id="4" name="Fixture group"/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="500000" y="500000"/><a:ext cx="7000000" cy="2500000"/><a:chOff x="0" y="0"/><a:chExt cx="7000000" cy="2500000"/></a:xfrm></p:grpSpPr><p:sp><p:nvSpPr><p:cNvPr id="5" name="Grouped text"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="7000000" cy="1000000"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr sz="2400"/><a:t>Grouped text, geometry unresolved</a:t></a:r></a:p></p:txBody></p:sp></p:grpSp>
      <p:graphicFrame><a:graphic><a:graphicData uri="chart"><a:chart/></a:graphicData></a:graphic></p:graphicFrame>'''
    return {
        "[Content_Types].xml": '''<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
          <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
          <Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/>
          <Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>
          <Override PartName="/ppt/slides/slide1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>
          <Override PartName="/ppt/slides/slide2.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/></Types>''',
        "_rels/.rels": f'<Relationships xmlns="{REL_NS}"><Relationship Id="root" Type="{NS["r"]}/officeDocument" Target="ppt/presentation.xml"/></Relationships>',
        "ppt/presentation.xml": presentation,
        "ppt/_rels/presentation.xml.rels": f'<Relationships xmlns="{REL_NS}"><Relationship Id="rA" Type="{NS["r"]}/slide" Target="slides/slide1.xml"/><Relationship Id="rB" Type="{NS["r"]}/slide" Target="slides/slide2.xml"/></Relationships>',
        "ppt/slides/slide2.xml": slide(text + table + picture),
        "ppt/slides/slide1.xml": slide(second,True),
        "ppt/slides/_rels/slide2.xml.rels": f'<Relationships xmlns="{REL_NS}"><Relationship Id="image" Type="{NS["r"]}/image" Target="../media/image.png"/><Relationship Id="remote" Type="{NS["r"]}/hyperlink" Target="https://example.invalid/not-fetched" TargetMode="External"/></Relationships>',
        "ppt/media/image.png": png_bytes()}


def pptx_bytes(parts=None):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, value in (pptx_parts() if parts is None else parts).items():
            archive.writestr(name, value)
    return output.getvalue()


def write_fixtures(root):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=False)
    (root / "sample.png").write_bytes(png_bytes())
    (root / "sample.pptx").write_bytes(pptx_bytes())
    pdf = canvas.Canvas(str(root / "sample.pdf"), pagesize=(300, 400), invariant=1)
    for number in range(1,4):
        pdf.drawString(35, 330, f"Own ingestion fixture page {number}")
        pdf.drawString(35, 300, "Text is a candidate, not approved evidence.")
        pdf.showPage()
    pdf.save()
    return [root / name for name in ("sample.png","sample.pptx","sample.pdf")]
