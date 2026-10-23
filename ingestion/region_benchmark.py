"""Author original development controls for an old/new pixel preparation comparison.

This prepares sources and checksummed inputs only. Run vision_benchmark separately
with an explicitly started local model; references never enter model requests.
"""

import argparse
import hashlib
import io
from pathlib import Path
import time

from PIL import Image,ImageDraw,ImageFont
from reportlab.pdfgen import canvas

from .adapters import ImageAdapter,PdfAdapter,runtime_signature
from .region_inputs import pixel_box
from .unit_review import canonical,require

CONFIG={'ocr':'disabled','language':'en-US'}


def digest(data):return hashlib.sha256(data).hexdigest()


def prepare(output,font_path):
    output=Path(output).resolve();font_path=Path(font_path).resolve()
    font=ImageFont.truetype(str(font_path),18)
    missing=bytes(font.getmask(chr(0x10ffff)))
    require(all(bytes(font.getmask(c))!=missing for c in ['₂','ρ']),
            'The font lacks a required scientific glyph; do not benchmark a replacement box against that symbol.')
    output.mkdir(parents=True,exist_ok=False)
    image=Image.new('RGB',(4800,3000),'white');draw=ImageDraw.Draw(image)
    image_reference='NaCl  H₂O  C=C\nρ = 1.25   F = qE'
    draw.multiline_text((490,610),image_reference,font=font,fill='black',spacing=12)
    stream=io.BytesIO();image.save(stream,format='PNG');image.close()
    image_source=stream.getvalue()
    pdf_reference='F = qE ; E = V/d ; x = 1.25'
    stream=io.BytesIO();pdf=canvas.Canvas(stream,pagesize=(1200,800),invariant=1)
    pdf.setFont('Helvetica',3);pdf.drawString(150,580,pdf_reference)
    # Original vector rule exercises direct vector rendering without inventing
    # an interpretation or including a non-text object in the text reference.
    pdf.line(150,575,195,575);pdf.save();pdf_source=stream.getvalue()
    controls=[('image-notation','image',image_source,[.1,.2,.2,.3],image_reference),
              ('pdf-equation','pdf',pdf_source,[.1,.2,.25,.4],pdf_reference),
              ('image-blank','image',image_source,[.8,.8,.9,.9],'')]
    cases=[];pairs=[]
    for name,kind,data,rect,reference in controls:
        source_path=output/(name+('.png' if kind=='image' else '.pdf'))
        source_path.write_bytes(data)
        adapter=(ImageAdapter if kind=='image' else PdfAdapter)(data,CONFIG)
        pair={'id':name,'source':source_path.name,'source_sha256':digest(data),'requested_bbox':rect,
              'reference_text':reference,'reference_provenance':'Original authored drawing strings; development control, not independent review.',
              'routes':{},'eligible_for_answer_index':False}
        try:
            for route in ['old','new']:
                started=time.perf_counter()
                if route=='new':png,metadata=adapter.vision_region(1,rect)
                else:
                    pixels=adapter.vision_pixels(1)
                    try:
                        box=pixel_box(rect,*pixels.size);crop=pixels.crop(box)
                        try:
                            stream=io.BytesIO();crop.save(stream,format='PNG')
                            png=stream.getvalue()
                            metadata={'recipe_id':'historical-whole-page-2400-first','render_size':list(pixels.size),
                                      'crop_pixels':box,'input_size':list(crop.size),'input_png_sha256':digest(png)}
                        finally:crop.close()
                    finally:pixels.close()
                elapsed=round(time.perf_counter()-started,6)
                filename=f'{name}-{route}.png';(output/filename).write_bytes(png)
                pair['routes'][route]={'preparation':metadata,'preparation_wall_seconds':elapsed,'png_bytes':len(png)}
                cases.append({'id':f'{name}-{route}','image':filename,'image_sha256':digest(png),'expected_text':reference})
        finally:adapter.close()
        pairs.append(pair)
    challenge={'schema_version':1,'kind':'vision_transcription_challenge','split':'development_diagnostic','cases':cases}
    manifest={'schema_version':1,'kind':'source_region_preparation_comparison','pairs':pairs,
              'font_sha256':digest(font_path.read_bytes()),'font_name':font_path.name,
              'runtime':runtime_signature(CONFIG),'challenge_sha256':digest(canonical(challenge).encode()),
              'held_out':False,'eligible_for_answer_index':False,
              'limitations':['Three authored controls, one old/new pair each; no textbook or handwriting fidelity claim.',
                             'Single preparation timings include warm-cache/order effects, not production throughput.',
                             'Compare each model against itself with the same prompt/settings; no aggregate model ranking.']}
    (output/'challenge.json').write_text(canonical(challenge),encoding='utf-8')
    (output/'preparation.json').write_text(canonical(manifest),encoding='utf-8')
    return manifest


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True);parser.add_argument('--font',type=Path,required=True)
    args=parser.parse_args()
    try:
        require(args.font.is_file(),'Supply a local TrueType font with Greek/subscript glyphs.')
        result=prepare(args.out,args.font)
    except (ValueError,OSError) as error:parser.exit(2,f'Region comparison preparation failed: {error}\n')
    for pair in result['pairs']:
        print(canonical({'case':pair['id'],'sizes':{route:entry['preparation']['input_size'] for route,entry in pair['routes'].items()}}))


if __name__=='__main__':main()
