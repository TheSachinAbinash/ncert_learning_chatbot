"""Render a pinned PPTX with installed LibreOffice; keep the extraction immutable."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from PIL import Image
import pypdfium2 as pdfium

from .adapters import jpeg_preview
from .inspect_pdf import InspectionError, MIB
from .jobs import DEFAULT_DB, JobStore, digest, exclusive, read_source
from .pptx import PptxAdapter


def libreoffice_path():
    candidates=[shutil.which("soffice"),"C:/Program Files/LibreOffice/program/soffice.com",
                "/Applications/LibreOffice.app/Contents/MacOS/soffice"]
    return next((Path(p) for p in candidates if p and Path(p).is_file()),None)


def convert(command,timeout=90):
    options={"stdout":subprocess.PIPE,"stderr":subprocess.PIPE,"stdin":subprocess.DEVNULL}
    if os.name=="nt":options["creationflags"]=subprocess.CREATE_NO_WINDOW|subprocess.CREATE_NEW_PROCESS_GROUP
    else:options["start_new_session"]=True
    process=subprocess.Popen(command,**options)
    try:
        stdout,stderr=process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired as error:
        if process.poll() is None:
            if os.name=="nt":
                subprocess.run(["taskkill","/PID",str(process.pid),"/T","/F"],capture_output=True,timeout=10)
            else:
                import signal
                os.killpg(process.pid,signal.SIGKILL)
        process.communicate(timeout=10)
        raise InspectionError("Slide rendering exceeded its 90-second deadline.") from error
    if process.returncode:
        raise InspectionError(f"LibreOffice conversion failed (exit {process.returncode}).")
    return stdout.decode("utf-8",errors="replace")[:2000]


def render_job(store,job,output,executable=None,*,region_requests=None,max_pages=80,max_source_bytes=16*MIB):
    executable=Path(executable) if executable else libreoffice_path()
    if executable is None or not executable.is_file():raise InspectionError("LibreOffice is unavailable; no slide render was fabricated.")
    with store.connection() as connection:row=store.row(connection,job)
    if row["kind"]!="pptx":raise InspectionError("Slide rendering requires a PPTX job.")
    output=Path(output).resolve()
    if output.exists():raise InspectionError("Rendering output already exists; choose a new folder.")
    with exclusive(store.locks/(job+".lock")):
        data=read_source(row["path"],max_bytes=max_source_bytes)
        if digest(data)!=row["fingerprint"]:raise InspectionError("PPTX source fingerprint changed before rendering.")
        adapter=PptxAdapter(data,{"ocr":"disabled","language":"en-US"},max_pages=max_pages)
        try:
            expected_aspect=adapter.width/adapter.height
            source_size_emu=[adapter.width,adapter.height]
            for name in adapter.package.names:
                if name.lower().startswith("ppt/embeddings/"):
                    raise InspectionError("Embedded active/OLE content is not allowed in the renderer.")
                if name.endswith((".xml",".rels")):
                    tree=adapter.package.xml(name)
                    if name.endswith(".rels"):
                        for relation in tree:
                            if relation.get("TargetMode")=="External" and not relation.get("Type","").endswith("/hyperlink"):
                                raise InspectionError("External resource relationships are not allowed in the renderer.")
            # Validate the full selected source before opening it in a renderer. No linked resource is fetched by this parser.
            for n in range(1,adapter.count+1):adapter.extract(n)
            if adapter.count!=row["source_units"]:raise InspectionError("Slide count differs from the registered job.")
        finally:adapter.close()
        status=store.status(job)
        selected=[u["number"] for u in status["units"]]
        requests=region_requests or [];region_ids=set()
        if not isinstance(requests,list) or len(requests)>16:raise InspectionError('Select at most sixteen original slide regions per conversion.')
        from .region_inputs import bounds
        for request in requests:
            if (not isinstance(request,dict) or set(request)!={'id','unit_number','bbox'} or not isinstance(request['id'],str)
                or not re.fullmatch(r'[0-9a-f]{64}',request['id']) or request['id'] in region_ids
                or type(request['unit_number']) is not int or request['unit_number'] not in selected):
                raise InspectionError('Invalid or duplicate original slide region.')
            bounds(request['bbox']);region_ids.add(request['id'])
        temp_root=Path(os.environ.get("NCERT_WORKER_TEMP","tmp/ingestion-render")).resolve();temp_root.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=temp_root) as directory:
            working=Path(directory).resolve()
            if not working.is_relative_to(temp_root):raise InspectionError("Renderer temporary directory escaped its root.")
            source=working/"source.pptx";source.write_bytes(data)
            profile=working/"profile";profile.mkdir()
            (profile/"user").mkdir()
            (profile/"user"/"registrymodifications.xcu").write_text('''<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry"><item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop></item><item oor:path="/org.openoffice.Office.Common/Load"><prop oor:name="UpdateDocMode" oor:op="fuse"><value>0</value></prop></item></oor:items>''',encoding="utf-8")
            version=subprocess.run([str(executable),"--version"],capture_output=True,timeout=15,check=True).stdout.decode("utf-8",errors="replace").strip()
            options=json.dumps({"ExportHiddenSlides":{"type":"boolean","value":"true"},
                                "ExportNotesPages":{"type":"boolean","value":"false"},
                                "ExportOnlyNotesPages":{"type":"boolean","value":"false"}},separators=(",",":"))
            command=[str(executable),"-env:UserInstallation="+profile.as_uri(),"--headless","--invisible","--nologo",
                "--nodefault","--norestore","--nofirststartwizard","--convert-to","pdf:impress_pdf_Export:"+options,
                "--outdir",str(working),str(source)]
            convert(command)
            pdf=working/"source.pdf"
            if not pdf.is_file() or pdf.stat().st_size>max_source_bytes:raise InspectionError(f"Slide conversion produced no PDF or exceeded {max_source_bytes // MIB} MiB.")
            rendered=pdfium.PdfDocument(str(pdf))
            pages=[];images={};regions=[]
            try:
                if len(rendered)!=row["source_units"]:raise InspectionError("Rendered slide count differs; hidden-slide/source alignment cannot be trusted.")
                for number in selected:
                    page=rendered[number-1]
                    try:
                        width,height=page.get_size()
                        if abs(width/height-expected_aspect)>0.01:raise InspectionError("Rendered slide aspect ratio differs from its source.")
                        bitmap=page.render(scale=min(2,1100/max(width,height)))
                        try:image=bitmap.to_pil().convert("RGB")
                        finally:bitmap.close()
                        try:payload=jpeg_preview(image)
                        finally:image.close()
                    finally:page.close()
                    name=f"render-{number:03d}.jpg";images[name]=payload
                    pages.append({"unit_number":number,"file":name,"sha256":digest(payload),"width_points":width,"height_points":height})
            finally:rendered.close()
            if requests:
                from .adapters import PdfAdapter
                converted=pdf.read_bytes();adapter=PdfAdapter(converted,{'ocr':'disabled','language':'en-US'},max_pages=max_pages)
                try:
                    for request in requests:
                        png,preparation=adapter.vision_region(request['unit_number'],request['bbox'])
                        preparation['source_conversion']={'recipe_id':'pptx-pdf-region-v1','source_document_id':'sha256:'+row['fingerprint'],
                            'converted_pdf_sha256':digest(converted),'engine':version,'source_unit_number':request['unit_number'],
                            'source_size_emu':source_size_emu,'source_units':row['source_units'],'hidden_slides_rendered':True}
                        name=f"region-{request['id']}.png";images[name]=png
                        if sum(len(b) for b in images.values())>8*MIB:raise InspectionError('Rendered slide region assets exceed 8 MiB.')
                        regions.append({'id':request['id'],'unit_number':request['unit_number'],'file':name,'sha256':digest(png),'preparation':preparation})
                finally:adapter.close()
        manifest={"schema_version":1,"kind":"source_slide_renderings","job_id":job,
            "document_id":"sha256:"+row["fingerprint"],"source_units":row["source_units"],"engine":version,
            "hidden_slides_included":True,"pages":pages,"eligible_for_answer_index":False,
            "limitations":["LibreOffice rendering can differ from PowerPoint fonts and effects; compare before verifying.",
                            "A rendered image does not verify scientific content or transcription."]}
        if regions:manifest['regions']=regions
        encoded=json.dumps(manifest,ensure_ascii=False,separators=(",",":"))
        if len(encoded.encode("utf-8"))+sum(len(b) for b in images.values())>8*MIB:raise InspectionError("Selected slide previews exceed 8 MiB.")
        output.mkdir(parents=True,exist_ok=False)
        for name,payload in images.items():(output/name).write_bytes(payload)
        (output/"rendering.json").write_text(encoded,encoding="utf-8")
        return manifest


def load_renderings(root,snapshots,output=None):
    """Validate and copy renderings to an owned new workspace; never trust imported paths."""
    result={};root=Path(root).resolve();output=Path(output).resolve() if output is not None else None
    for job in snapshots:
        folder=(root/job["job_id"]).resolve()
        if not folder.is_relative_to(root):raise InspectionError("Rendering directory escaped its root.")
        path=folder/"rendering.json"
        if not path.exists():continue
        if path.stat().st_size>128*1024:raise InspectionError("Rendering manifest exceeds 128 KiB.")
        manifest=json.loads(path.read_text(encoding="utf-8"))
        if (manifest.get("schema_version")!=1 or manifest.get("kind")!="source_slide_renderings"
            or manifest.get("job_id")!=job["job_id"] or manifest.get("document_id")!=job["document_id"]
            or manifest.get("source_units")!=job["source_units"] or manifest.get("hidden_slides_included") is not True):
            raise InspectionError("Rendering identity or page alignment differs from the source job.")
        selected={u["number"] for u in job["units"]}
        for page in manifest["pages"]:
            number=page["unit_number"];name=page["file"];key=f"{job['job_id']}:{number}"
            if type(number) is not int or number not in selected or key in result or name!=f"render-{number:03d}.jpg":
                raise InspectionError("Invalid or duplicate rendered slide.")
            source=(folder/name).resolve()
            if not source.is_relative_to(folder) or source.stat().st_size>2*MIB:raise InspectionError("Unsafe or oversized slide preview.")
            payload=source.read_bytes()
            if digest(payload)!=page["sha256"]:raise InspectionError("Slide preview checksum failed.")
            with Image.open(source) as image:
                if image.format!="JPEG" or max(image.size)>1100:raise InspectionError("Unexpected slide preview format or dimensions.")
            relative=f"{job['job_id']}/{name}"
            if output is not None:(output/relative).write_bytes(payload)
            result[key]={"job_id":job["job_id"],"document_id":job["document_id"],"unit_number":number,
                         "preview":relative,"sha256":page["sha256"],"engine":manifest["engine"]}
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("job");parser.add_argument("--db",type=Path,default=DEFAULT_DB)
    parser.add_argument("--out",type=Path,required=True);parser.add_argument("--executable",type=Path)
    args=parser.parse_args()
    try:
        result=render_job(JobStore(args.db),args.job,args.out,args.executable)
        print(json.dumps({"job_id":result["job_id"],"rendered_units":len(result["pages"]),"engine":result["engine"]}))
    except (InspectionError,OSError,ValueError,subprocess.SubprocessError) as error:parser.exit(2,f"Slide rendering failed: {error}\n")


if __name__=="__main__":main()
