"""Source pixels, PDF viewport alignment, bounds, and deterministic crop provenance."""

import hashlib
import io
import math
import random
import unittest
from unittest.mock import patch

from PIL import Image,ImageChops,ImageDraw,ImageOps
from pypdf import PdfReader,PdfWriter
from pypdf.generic import RectangleObject,NumberObject,NameObject
from reportlab.pdfgen import canvas

from ingestion.adapters import ImageAdapter,PdfAdapter,runtime_signature
from ingestion.inspect_pdf import InspectionError
from ingestion.region_inputs import image_region,transform,pixel_box

CONFIG={'ocr':'disabled','language':'en-US'}


def image_bytes(image,**options):
    stream=io.BytesIO();image.save(stream,format='PNG',**options);return stream.getvalue()


def vector_pdf(rotation=0,offset=False,crop=(60,70,510,330),size=(600,400)):
    stream=io.BytesIO();pdf=canvas.Canvas(stream,pagesize=size,invariant=1)
    pdf.setFillColorRGB(1,0,0);pdf.rect(80,90,50,40,fill=1,stroke=0)
    pdf.setFillColorRGB(0,0,1);pdf.rect(400,260,50,40,fill=1,stroke=0)
    pdf.setFillColorRGB(0,0,0);pdf.setFont('Helvetica',20);pdf.drawString(200,200,'A')
    pdf.drawString(10,380,'OUTSIDE')
    pdf.setFont('Helvetica',3);pdf.drawString(200,180,'F = q E ; C=C')
    pdf.line(220,140,360,140);pdf.line(230,130,350,150);pdf.save()
    page=PdfReader(io.BytesIO(stream.getvalue())).pages[0]
    if offset:page.mediabox=RectangleObject((10,20,size[0]+10,size[1]+20))
    page.cropbox=RectangleObject(crop);page.rotate(rotation)
    writer=PdfWriter();writer.add_page(page);output=io.BytesIO();writer.write(output);return output.getvalue()


class RegionInputTests(unittest.TestCase):
    def test_small_image_region_preserves_original_pixels_and_improves_over_old_route(self):
        image=Image.new('RGB',(4800,3000),'white');draw=ImageDraw.Draw(image)
        draw.text((490,610),'NaCl H₂O C=C ρ',fill='black',font_size=18)
        data=image_bytes(image);image.close();adapter=ImageAdapter(data,CONFIG)
        try:
            rect=[.1,.2,.2,.3];png,meta=adapter.vision_region(1,rect)
            with Image.open(io.BytesIO(png)) as actual:
                expected=adapter.image.crop((480,600,960,900))
                self.assertEqual(actual.size,(480,300));self.assertIsNone(ImageChops.difference(actual,expected).getbbox());expected.close()
            legacy=adapter.vision_pixels(1)
            try:
                box=pixel_box(rect,*legacy.size);self.assertEqual((box[2]-box[0],box[3]-box[1]),(240,150))
            finally:legacy.close()
            self.assertEqual(meta['input_png_sha256'],hashlib.sha256(png).hexdigest())
            self.assertEqual(adapter.vision_region(1,rect),(png,meta))
            preview,assets=adapter.extract(1)
            with Image.open(io.BytesIO(assets[preview['preview']])) as thumbnail:self.assertLessEqual(max(thumbnail.size),1100)
        finally:adapter.close()

    def test_all_exif_transforms_map_pixel_centres_to_the_original_exactly(self):
        source=Image.new('RGB',(80,48));pixels=source.load()
        for y in range(48):
            for x in range(80):pixels[x,y]=(x*3,y*5,(x+y)%256)
        for orientation in range(1,9):
            exif=source.getexif();exif[274]=orientation
            adapter=ImageAdapter(image_bytes(source,exif=exif),CONFIG)
            try:
                png,meta=adapter.vision_region(1,[.13,.21,.91,.88])
                with Image.open(io.BytesIO(png)) as crop:
                    for x,y in [(0,0),(crop.width-1,0),(0,crop.height-1),(crop.width-1,crop.height-1)]:
                        oriented=transform(meta['input_to_source'],x+.5,y+.5)
                        original=transform(meta['source_geometry']['oriented_to_original'],*oriented)
                        self.assertEqual(crop.getpixel((x,y)),source.getpixel((math.floor(original[0]),math.floor(original[1]))))
            finally:adapter.close()
        source.close()

    def test_alpha_white_background_and_edge_rounding_are_preserved(self):
        image=Image.new('RGBA',(101,63),(255,0,0,0));adapter=ImageAdapter(image_bytes(image),CONFIG);image.close()
        try:
            png,meta=adapter.vision_region(1,[.999,.001,1,1])
            self.assertEqual(meta['crop_pixels'],[100,0,101,63]);self.assertEqual(meta['bbox'],[100/101,0,1,1])
            with Image.open(io.BytesIO(png)) as pixels:
                self.assertEqual(pixels.mode,'RGB');self.assertEqual(pixels.getpixel((0,0)),(255,255,255))
            self.assertEqual(meta['source_geometry']['alpha_background'],'white')
        finally:adapter.close()

    def test_large_region_is_resized_after_cropping_without_upscaling(self):
        image=Image.new('RGB',(4800,3000),'white');adapter=ImageAdapter(image_bytes(image),CONFIG);image.close()
        try:
            _,meta=adapter.vision_region(1,[.1,.1,.9,.9])
            self.assertEqual(meta['input_size'],[2400,1500]);self.assertFalse(meta['renderer']['upscaled'])
            self.assertEqual(transform(meta['input_to_source'],0,0),[480,300])
            self.assertEqual(transform(meta['input_to_source'],2400,1500),[4320,2700])
        finally:adapter.close()

    def test_pdf_rotations_cropbox_and_mediabox_offsets_match_full_render_oracle(self):
        for offset in [False,True]:
            for rotation in [0,90,180,270]:
                with self.subTest(offset=offset,rotation=rotation):
                    adapter=PdfAdapter(vector_pdf(rotation,offset),CONFIG)
                    try:
                        rect=[.123,.231,.812,.913];png,meta=adapter.vision_region(1,rect)
                        page=adapter.rendered[0]
                        try:
                            bitmap=page.render(scale=meta['render_scale'],fill_color=(255,255,255,255),draw_annots=True)
                            try:
                                whole=bitmap.to_pil().convert('RGB');expected=whole.crop(meta['crop_pixels']);whole.close()
                                conv=bitmap.get_posconv(page)
                                for x,y in [(0,0),tuple(meta['input_size'])]:
                                    actual_pdf=transform(meta['input_to_pdf'],x,y)
                                    expected_pdf=conv.to_page(x+meta['crop_pixels'][0],y+meta['crop_pixels'][1])
                                    # PDFium's device converter rounds through float precision.
                                    for a,b in zip(actual_pdf,expected_pdf):self.assertAlmostEqual(a,b,delta=.00005)
                            finally:bitmap.close()
                        finally:page.close()
                        with Image.open(io.BytesIO(png)) as actual:
                            # PDFium's clipped diagonal strokes can differ by one RGB
                            # level from a full bitmap (245 pixels in the 180° control).
                            # Coordinates and ink extent must still agree exactly.
                            difference=ImageChops.difference(actual,expected)
                            self.assertLessEqual(max(v[1] for v in difference.getextrema()),1)
                            self.assertEqual(ImageOps.invert(actual).getbbox(),ImageOps.invert(expected).getbbox())
                            difference.close();expected.close()
                        result,assets=adapter.extract(1)
                        self.assertEqual(result['source_geometry']['rotation_cw'],rotation)
                        self.assertEqual(result['source_geometry']['crop_box_pdf'],[60,70,510,330])
                        self.assertNotIn('OUTSIDE',result['native']['native_text'])
                        letter=next(c for c in result['native']['characters'] if c['text']=='A')
                        with Image.open(io.BytesIO(assets[result['preview']])) as preview:
                            x0,y0,x1,y1=letter['bbox'];w,h=result['width'],result['height']
                            source_area=preview.crop((math.floor(x0/w*preview.width),math.floor(y0/h*preview.height),
                                math.ceil(x1/w*preview.width),math.ceil(y1/h*preview.height)))
                            self.assertIsNotNone(ImageOps.invert(source_area.convert('RGB')).getbbox());source_area.close()
                        for item in result['native']['characters']:
                            x0,y0,x1,y1=item['bbox'];self.assertTrue(0<=x0<=x1<=result['width']+.001 and 0<=y0<=y1<=result['height']+.001)
                        self.assertEqual(adapter.vision_region(1,rect),(png,meta))
                    finally:adapter.close()

    def test_fractional_pdf_dimensions_and_edge_rectangles_preserve_source_affines(self):
        adapter=PdfAdapter(vector_pdf(90,crop=(60.25,70.5,510.75,330.25),size=(600.5,400.25)),CONFIG)
        try:
            for rect in [[0,0,.001,1],[.999,.999,1,1],[0,0,1,1]]:
                png,meta=adapter.vision_region(1,rect)
                with Image.open(io.BytesIO(png)) as actual:self.assertEqual(list(actual.size),meta['input_size'])
                self.assertTrue(all(0<=v<=1 for v in meta['bbox']))
                page=adapter.rendered[0]
                try:
                    bitmap=page.render(scale=meta['render_scale'])
                    try:
                        conv=bitmap.get_posconv(page)
                        for x,y in [(0,0),tuple(meta['input_size'])]:
                            expected=conv.to_page(x+meta['crop_pixels'][0],y+meta['crop_pixels'][1])
                            for a,b in zip(transform(meta['input_to_pdf'],x,y),expected):self.assertAlmostEqual(a,b,delta=.00005)
                    finally:bitmap.close()
                finally:page.close()
        finally:adapter.close()

    def test_pdf_allocates_only_region_pixels_at_higher_scale_than_legacy(self):
        adapter=PdfAdapter(vector_pdf(),CONFIG)
        try:
            with patch('pypdfium2.PdfBitmap.new_native',wraps=__import__('pypdfium2').PdfBitmap.new_native) as allocate:
                png,meta=adapter.vision_region(1,[.4,.4,.6,.6])
            self.assertEqual(meta['render_scale'],6)
            self.assertEqual(allocate.call_args.args[:2],tuple(meta['input_size']))
            self.assertFalse(meta['renderer']['full_canvas_allocated'])
            legacy=adapter.vision_pixels(1)
            try:self.assertGreater(meta['input_size'][0],(legacy.width*.2))
            finally:legacy.close()
        finally:adapter.close()

    def test_cropbox_outside_media_uses_the_intersection(self):
        adapter=PdfAdapter(vector_pdf(crop=(-50,-50,650,450)),CONFIG)
        try:
            _,meta=adapter.vision_region(1,[0,0,1,1]);self.assertEqual(meta['source_geometry']['effective_box_pdf'],[0,0,600,400])
            self.assertEqual(adapter.extract(1)[0]['width'],600)
        finally:adapter.close()

    def test_invalid_bounds_pixel_budget_and_cooperative_deadline_fail_before_crop(self):
        image=Image.new('RGB',(80,48),'white');metadata={'original_size':[80,48],'exif_orientation':1,'oriented_size':[80,48],'alpha_background':None}
        try:
            for rect in [[0,0,0,1],[0,0,2,1],[0,0,float('nan'),1]]:
                with self.assertRaises(InspectionError):image_region(image,metadata,rect)
            with patch('ingestion.region_inputs.MAX_INPUT_PIXELS',1),patch.object(image,'crop') as crop,self.assertRaisesRegex(InspectionError,'pixel budget'):
                image_region(image,metadata,[0,0,1,1])
            crop.assert_not_called()
            with patch('ingestion.region_inputs.PREPARATION_SECONDS',-1),patch.object(image,'crop') as crop,self.assertRaisesRegex(InspectionError,'cooperative'):
                image_region(image,metadata,[0,0,1,1])
            crop.assert_not_called()
        finally:image.close()

    def test_pdf_virtual_budget_and_userunit_fail_explicitly(self):
        adapter=PdfAdapter(vector_pdf(size=(200000,2000),crop=(0,0,200000,2000)),CONFIG)
        try:
            with patch('pypdfium2.PdfPage.render') as render,self.assertRaisesRegex(InspectionError,'virtual-canvas'):
                adapter.vision_region(1,[0,0,.0001,.001])
            render.assert_not_called()
        finally:adapter.close()
        reader=PdfReader(io.BytesIO(vector_pdf()));reader.pages[0][NameObject('/UserUnit')]=NumberObject(2)
        writer=PdfWriter();writer.add_page(reader.pages[0]);stream=io.BytesIO();writer.write(stream)
        adapter=PdfAdapter(stream.getvalue(),CONFIG)
        try:
            with self.assertRaisesRegex(InspectionError,'UserUnit'):adapter.vision_region(1,[0,0,1,1])
        finally:adapter.close()

    def test_encoding_byte_cap_and_changed_recipe_signature(self):
        image=Image.frombytes('RGB',(1200,1200),random.Random(42).randbytes(1200*1200*3))
        adapter=ImageAdapter(image_bytes(image),CONFIG);image.close()
        try:
            with self.assertRaisesRegex(InspectionError,'PNG exceeds'):adapter.vision_region(1,[0,0,1,1])
        finally:adapter.close()
        config={**CONFIG,'vision':{'test':'signature-only'}};old=runtime_signature(config)
        with patch('ingestion.region_inputs.PDF_SCALE',5):self.assertNotEqual(runtime_signature(config),old)


if __name__=='__main__':unittest.main()
