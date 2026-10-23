"""Bounded source-region preparation, independent of model inference."""

import hashlib
import io
import math
import time
from importlib.metadata import version

from PIL import Image

from .inspect_pdf import InspectionError

RECIPE_ID = 'source-region-v2'
MAX_INPUT_EDGE = 2400
MAX_INPUT_PIXELS = 2400 * 2400
MAX_PNG_BYTES = 2 * 1024 * 1024
MAX_VIRTUAL_EDGE = 1_000_000
PDF_SCALE = 6.0
PREPARATION_SECONDS = 30.0


def require(condition,message):
    if not condition:raise InspectionError(message)


def signature():
    return {'recipe_id':RECIPE_ID,'max_input_edge':MAX_INPUT_EDGE,'max_input_pixels':MAX_INPUT_PIXELS,
            'max_png_bytes':MAX_PNG_BYTES,'max_virtual_edge':MAX_VIRTUAL_EDGE,
            'pdf_scale':PDF_SCALE,'cooperative_seconds':PREPARATION_SECONDS}


def bounds(value):
    require(isinstance(value,list) and len(value)==4 and all(type(v) in (int,float) and math.isfinite(v) for v in value),
            'Invalid source-region rectangle.')
    require(0<=value[0]<value[2]<=1 and 0<=value[1]<value[3]<=1,'Source-region rectangle lies outside its unit.')
    return list(value)


def pixel_box(rect,width,height):
    x0,y0,x1,y1=bounds(rect)
    return [math.floor(x0*width),math.floor(y0*height),math.ceil(x1*width),math.ceil(y1*height)]


def check_size(width,height):
    require(type(width) is int and type(height) is int and 1<=width<=MAX_INPUT_EDGE and 1<=height<=MAX_INPUT_EDGE
            and width*height<=MAX_INPUT_PIXELS,'Source region exceeds its model pixel budget.')


def check_time(started):
    require(time.perf_counter()-started<=PREPARATION_SECONDS,'Source-region preparation exceeded its cooperative time budget.')


def encode(pixels,metadata,started):
    class LimitedBuffer(io.BytesIO):
        def write(self,data):
            require(self.tell()+len(data)<=MAX_PNG_BYTES,'Vision region PNG exceeds 2 MiB; select a smaller source crop.')
            check_time(started)
            return super().write(data)
    check_size(*pixels.size);check_time(started)
    with LimitedBuffer() as buffer:
        pixels.save(buffer,format='PNG',compress_level=6)
        image=buffer.getvalue()
    check_time(started)
    return image,{**metadata,'recipe_id':RECIPE_ID,'limits':signature(),'input_size':list(pixels.size),
                  'rounding':'floor left/top, ceil right/bottom on render_size; pixel-edge affine coordinates',
                  'input_png_sha256':hashlib.sha256(image).hexdigest(),'encoding':'PNG/RGB/compress_level=6'}


def image_region(image,image_metadata,rect):
    started=time.perf_counter();rect=bounds(rect)
    box=pixel_box(rect,*image.size);left,top,right,bottom=box
    crop_width,crop_height=right-left,bottom-top
    ratio=min(1,MAX_INPUT_EDGE/max(crop_width,crop_height))
    size=(max(1,math.floor(crop_width*ratio)),max(1,math.floor(crop_height*ratio)))
    check_size(*size);check_time(started)
    original_width,original_height=image_metadata['original_size']
    orientation=image_metadata['exif_orientation']
    transforms={1:[1,0,0,1,0,0],2:[-1,0,0,1,original_width,0],3:[-1,0,0,-1,original_width,original_height],
        4:[1,0,0,-1,0,original_height],5:[0,1,1,0,0,0],6:[0,-1,1,0,0,original_height],
        7:[0,-1,-1,0,original_width,original_height],8:[0,1,-1,0,original_width,0]}
    applied=orientation if type(orientation) is int and orientation in transforms else 1
    metadata={'source_kind':'image','requested_bbox':rect,'bbox':[left/image.width,top/image.height,right/image.width,bottom/image.height],
        'source_size':list(image.size),'render_size':list(image.size),'crop_pixels':box,
        'input_to_source':[crop_width/size[0],0,0,crop_height/size[1],left,top],
        'source_geometry':{**image_metadata,'coordinate_system':'oriented_pixels_top_left',
                           'orientation_applied':applied,'oriented_to_original':transforms[applied]},
        'renderer':{'name':'Pillow','version':version('Pillow'),'resampling':'LANCZOS','upscaled':False}}
    cropped=image.crop(box)
    try:
        check_time(started)
        if cropped.size!=size:
            resized=cropped.resize(size,Image.Resampling.LANCZOS)
            cropped.close();cropped=resized
        return encode(cropped,metadata,started)
    finally:cropped.close()


def transform(matrix,x,y):
    a,b,c,d,e,f=matrix
    return [a*x+c*y+e,b*x+d*y+f]


def pdf_geometry(page,reference,native):
    media=[float(v) for v in reference.mediabox];crop=[float(v) for v in reference.cropbox]
    effective=list(page.get_bbox());width,height=page.get_size();rotation=page.get_rotation()
    unit=float(reference.get('/UserUnit',1))
    require(unit==1,'PDF UserUnit scaling is unsupported; source geometry cannot be certified.')
    require(rotation in (0,90,180,270) and native.rotation==rotation,'PDF page rotations disagree.')
    require(all(math.isfinite(v) for v in [*media,*crop,*effective,width,height]) and width>0 and height>0,
            'Invalid PDF source geometry.')
    left,bottom,right,top=effective
    expected=(right-left,top-bottom) if rotation in (0,180) else (top-bottom,right-left)
    require(all(v>0 for v in expected) and abs(width-expected[0])<.01 and abs(height-expected[1])<.01,
            'PDF viewport dimensions disagree with its source boxes.')
    matrices={0:[1,0,0,-1,left,top],90:[0,1,1,0,left,bottom],
              180:[-1,0,0,1,right,bottom],270:[0,-1,-1,0,right,top]}
    # pdfminer rotates relative to MediaBox; pdfplumber adds its own box origin.
    ml,mb,mr,mt=media;nx,ny=native.mediabox[:2]
    def plumber_point(x,y):
        return {0:(x-ml+nx,mt-y+ny),90:(y-mb+nx,x-ml+ny),
                180:(mr-x+nx,y-mb+ny),270:(mt-y+nx,mr-x+ny)}[rotation]
    points=[plumber_point(x,y) for x,y in [(left,bottom),(left,top),(right,bottom),(right,top)]]
    viewport=[min(p[0] for p in points),min(p[1] for p in points),max(p[0] for p in points),max(p[1] for p in points)]
    return {'coordinate_system':'displayed_cropbox_top_left','display_size':[width,height],
        'media_box_pdf':media,'crop_box_pdf':crop,'effective_box_pdf':effective,'rotation_cw':rotation,
        'pdf_user_unit':unit,'display_to_pdf':matrices[rotation],'native_viewport':viewport}


def pdf_region(page,geometry,rect):
    import pypdfium2 as pdfium
    started=time.perf_counter();rect=bounds(rect);width,height=geometry['display_size']
    region_width=(rect[2]-rect[0])*width;region_height=(rect[3]-rect[1])*height
    scale=min(PDF_SCALE,(MAX_INPUT_EDGE-2)/max(region_width,region_height))
    require(math.isfinite(scale) and scale>0,'Invalid PDF region scale.')
    full_width,full_height=math.ceil(width*scale),math.ceil(height*scale)
    require(max(full_width,full_height)<=MAX_VIRTUAL_EDGE,'PDF region exceeds its virtual-canvas budget.')
    box=pixel_box(rect,full_width,full_height);left,top,right,bottom=box
    check_size(right-left,bottom-top);check_time(started)
    cuts=[left,full_height-bottom,full_width-right,top]
    crop=[]
    for cut in cuts:
        amount=math.nextafter(cut/scale,-math.inf) if cut else 0
        require(math.ceil(amount*scale)==cut,'PDF crop rounding cannot preserve the requested source pixels.')
        crop.append(amount)
    bitmap=page.render(scale=scale,crop=tuple(crop),fill_color=(255,255,255,255),draw_annots=True,
                       bitmap_maker=pdfium.PdfBitmap.new_native)
    try:
        require((bitmap.width,bitmap.height)==(right-left,bottom-top),'PDF region dimensions changed during rendering.')
        pixels=bitmap.to_pil().convert('RGB')
    finally:bitmap.close()
    try:
        a,b,c,d,e,f=geometry['display_to_pdf']
        sx,sy=width/full_width,height/full_height
        metadata={'source_kind':'pdf','requested_bbox':rect,'bbox':[left/full_width,top/full_height,right/full_width,bottom/full_height],
            'source_size':[width,height],'render_size':[full_width,full_height],'crop_pixels':box,
            'render_scale':scale,'effective_scale':[full_width/width,full_height/height],
            'input_to_source':[sx,0,0,sy,left*sx,top*sy],
            'input_to_pdf':[a*sx,b*sx,c*sy,d*sy,a*left*sx+c*top*sy+e,b*left*sx+d*top*sy+f],
            'source_geometry':geometry,'renderer':{'name':'PDFium','wrapper_version':version('pypdfium2'),
                'version':pdfium.PDFIUM_INFO.version,'annotations':True,'forms_initialized':False,'full_canvas_allocated':False}}
        return encode(pixels,metadata,started)
    finally:pixels.close()
