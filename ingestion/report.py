"""Small self-contained inspection report; source content is always escaped."""

from html import escape


def render_html(report: dict) -> str:
    source = report["source"]
    summary = report["summary"]
    sections = []
    navigation = []
    for page in report["pages"]:
        number = page["page_number"]
        navigation.append(f'<a href="#page-{number}">{number:02}</a>')
        flags = "".join(f'<li>{escape(f.replace("_", " "))}</li>' for f in page["flags"])
        preview = page.get("preview")
        image = (f'<a href="{escape(preview, quote=True)}"><img '
                 f'src="{escape(preview, quote=True)}" alt="Original PDF page {number}"></a>'
                 if preview else '<div class="no-preview">Preview not generated for this page.</div>')
        tables = page.get("tables", [])
        table_html = []
        for table in tables:
            if "rows" not in table:
                continue
            rows = "".join('<tr>' + ''.join(f'<td>{escape(str(cell or ""))}</td>' for cell in row)
                           + '</tr>' for row in table["rows"])
            table_html.append(f'<div class="table-scroll"><table>{rows}</table></div>')
        sections.append(f'''<section id="page-{number}" class="page">
          <div class="page-title"><h2>Page {number:02}</h2><span>{escape(page["status"].replace("_", " "))}</span></div>
          <div class="comparison"><div class="original"><h3>Original page</h3>{image}</div>
          <div class="extracted"><h3>Native extraction</h3>
          <p class="metrics">{page.get("body_word_count", 0)} body words · {len(page.get("raster_regions", []))} raster regions · {len(tables)} candidate tables</p>
          <ul class="flags">{flags}</ul><pre>{escape(page.get("native_text", "Extraction failed; see flags."))}</pre>
          <details><summary>Candidate tables · unverified</summary>{''.join(table_html) or '<p>No native table candidates.</p>'}</details>
          <details><summary>Independent pypdf extraction</summary><pre>{escape(page.get("reference_text", ""))}</pre></details>
          </div></div></section>''')
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' file:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
    <title>Ingestion inspection · {escape(source["name"])}</title>
    <style>
    :root{{color-scheme:light;--paper:#f7f7f2;--ink:#1f302d;--muted:#697773;--line:#dde3dd;--accent:#355c50}}
    *{{box-sizing:border-box}}html{{scroll-behavior:smooth;scroll-padding-top:18px}}
    body{{margin:0;background:var(--paper);color:var(--ink);font:15px/1.65 system-ui,-apple-system,"Segoe UI",sans-serif}}
    main{{max-width:1440px;margin:auto;padding:52px 40px}}.eyebrow{{font-size:11px;font-weight:700;letter-spacing:2px;text-transform:uppercase;color:var(--accent)}}
    h1{{font-size:clamp(29px,4vw,46px);line-height:1.15;letter-spacing:-1.6px;margin:14px 0}}h2{{font-size:23px;margin:0}}h3{{font-size:12px;text-transform:uppercase;letter-spacing:1.4px;color:var(--muted);margin:0 0 16px}}
    .description{{color:var(--muted);max-width:760px}}.source{{overflow-wrap:anywhere}}a{{color:var(--accent);text-underline-offset:4px}}a:focus-visible,summary:focus-visible{{outline:3px solid #a1711b;outline-offset:4px}}
    .stats{{display:flex;gap:40px;border-top:1px solid var(--line);border-bottom:1px solid var(--line);padding:22px 0;margin:28px 0}}.stats strong{{font-size:30px;line-height:1.2;display:block}}.stats small{{color:var(--muted)}}
    .notice{{background:#f0eadb;border-left:3px solid #997132;padding:15px 20px;font-size:14px}}nav{{display:flex;flex-wrap:wrap;gap:7px;margin:24px 0 42px}}nav a{{padding:5px 11px;text-decoration:none;border:1px solid var(--line);border-radius:5px}}
    .page{{margin:0 0 42px;background:#fff;border:1px solid var(--line);border-radius:12px;overflow:hidden}}.page-title{{padding:22px 26px;border-bottom:1px solid var(--line);display:flex;align-items:center;justify-content:space-between;gap:10px}}.page-title span{{font-size:12px;color:#75551e;background:#f5eddb;border-radius:20px;padding:4px 12px}}
    .comparison{{display:grid;grid-template-columns:1fr 1fr}}.original,.extracted{{padding:26px;min-width:0}}.original{{background:#f0f2ee;border-right:1px solid var(--line)}}img{{width:100%;height:auto;display:block;box-shadow:0 5px 20px #20302512}}.no-preview{{min-height:150px;display:grid;place-items:center;color:var(--muted);border:1px dashed #c6d0c8;padding:20px;text-align:center}}
    .metrics{{font-size:12px;color:var(--muted)}}.flags{{font-size:12px;padding-left:18px;color:#835e22}}pre{{font:13px/1.8 ui-monospace,Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere;max-height:530px;overflow:auto;background:#f8f9f6;padding:16px;border-radius:6px}}
    details{{border-top:1px solid var(--line);padding:12px 0;font-size:13px}}summary{{cursor:pointer;font-weight:600}}.table-scroll{{overflow-x:auto}}table{{border-collapse:collapse;font-size:12px;margin-top:14px}}td{{border:1px solid var(--line);padding:7px;vertical-align:top;white-space:pre-wrap}}footer{{font-size:12px;color:var(--muted);overflow-wrap:anywhere}}
    @media(max-width:760px){{main{{padding:28px 16px}}.comparison{{grid-template-columns:1fr}}.original{{border-right:0;border-bottom:1px solid var(--line)}}.original,.extracted{{padding:18px}}.stats{{gap:24px;flex-wrap:wrap}}}}
    @media(prefers-reduced-motion:reduce){{html{{scroll-behavior:auto}}}}
    </style></head><body><main>
    <div class="eyebrow">NCERT Learning Companion · Ingestion lab</div>
    <h1>Inspect the source.<br>Account for every page.</h1>
    <p class="description source">{escape(source["name"])}<br><a href="{escape(source["url"], quote=True)}">View original in Google Drive</a></p>
    <div class="stats"><div><strong>{summary["accounted_pages"]}/{summary["page_count"]}</strong><small>Pages accounted for</small></div>
    <div><strong>{summary["failed_pages"]}</strong><small>Extraction failures</small></div><div><strong>{summary["eligible_pages"]}</strong><small>Approved for answers</small></div></div>
    <p class="notice">Native-text baseline. Every page requires review. Images and chemical structures have not been transcribed; nonempty extracted text does not mean complete ingestion. Only four source previews are retained to limit storage.</p>
    <nav aria-label="Jump to page">{''.join(navigation)}</nav>{''.join(sections)}
    <footer>Source fingerprint: {escape(report["document_id"])}<br>Extraction tools: {escape(str(report["extractors"]))}<br>Word and character coordinates are in the accompanying inspection.json. Printed page labels and reading order remain unverified.</footer>
    </main></body></html>'''
