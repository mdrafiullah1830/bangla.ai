"""Private PDF parser process. Invoked with an integrity-checked local path."""
import json
import resource
import sys
import re


def main():
    resource.setrlimit(resource.RLIMIT_CPU, (30, 30))
    # Darwin rejects RLIMIT_AS; RLIMIT_DATA is the supported heap limit there.
    memory_limit = resource.RLIMIT_DATA if sys.platform == 'darwin' else resource.RLIMIT_AS
    memory_cap = True
    try:
        resource.setrlimit(memory_limit, (1024 ** 3, 1024 ** 3))
    except (ValueError, OSError):
        memory_cap = False
    resource.setrlimit(resource.RLIMIT_FSIZE, (50000000, 50000000))
    from pypdf import PdfReader
    from importlib.metadata import version
    installed = version('pypdf')
    if tuple(int(x) for x in installed.split('.')[:3]) < (7, 4, 2):
        raise ValueError('pdf_dependency_security_update_required')
    reader = PdfReader(sys.argv[1], strict=True)
    if reader.is_encrypted or len(reader.pages) > 1000:
        raise ValueError('encrypted_or_page_limit')
    pages, length = [], 0
    for i, page in enumerate(reader.pages, 1):
        # Layout extraction retains column spacing. It still needs source-layout sampling.
        layout = page.extract_text(extraction_mode='layout') or ''
        from .layout import order_columns
        ordered=order_columns(layout);text=ordered['text']
        fonts=[]
        resources=page.get('/Resources',{})
        if hasattr(resources,'get_object'):resources=resources.get_object()
        font_dict=resources.get('/Font',{})
        if hasattr(font_dict,'get_object'):font_dict=font_dict.get_object()
        for font in font_dict.values():
            f=font.get_object();fonts.append(str(f.get('/BaseFont','')))
        legacy=any(re.search(r'(?i)(sutonny|bijoy|bangsee|siyamrupaliansi)',f) for f in fonts)
        length += len(text)
        if length > 10000000:
            raise ValueError('text_limit')
        pages.append(dict(number=i, text=text, rotation=int(page.get('/Rotate', 0)),requires_ocr=len(text.strip())<40 or legacy,
                          legacy_font_suspected=legacy,legacy_conversion='not_applied_no_verified_mapping',fonts=fonts,
                          reading_order=ordered['reading_order'],layout_text=layout,column_gutter=ordered['gutter']))
    print(json.dumps(dict(pages=pages, memory_cap_enforced=memory_cap, parser_dependency_version=installed), ensure_ascii=False))


if __name__ == '__main__':
    main()
