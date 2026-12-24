"""Separate bounded OCR candidates; recognition never repairs legal wording automatically."""
import csv
import io
import json
import os
import shutil
import subprocess
import tempfile
import re
import importlib.util
from pathlib import Path

from .extract import normalize, quality
from .policy import VERSION, atomic, contained, digest, now, stable_id


def confidence(tsv):
    values, weights = [], []
    for row in csv.DictReader(io.StringIO(tsv), delimiter='\t'):
        try:
            c=float(row['conf'])
            text=row['text'].strip()
            if text and 0<=c<=100:
                values.append(c*len(text));weights.append(len(text))
        except (ValueError,KeyError,TypeError):
            raise ValueError('invalid_ocr_tsv')
    return sum(values)/sum(weights) if weights else None


def capabilities():
    if not shutil.which('tesseract') or not shutil.which('pdftoppm'):
        return dict(available=False,reason='tesseract_and_pdftoppm_required',languages=[])
    result=subprocess.run(['tesseract','--list-langs'],capture_output=True,text=True,timeout=10)
    languages=[x.strip() for x in result.stdout.splitlines()[1:] if x.strip()]
    pillow=importlib.util.find_spec('PIL') is not None
    return dict(available=result.returncode==0 and {'ben','eng'}.issubset(languages) and pillow,languages=languages,pillow=pillow,
                reason=None if {'ben','eng'}.issubset(languages) and pillow else 'bangla_english_data_and_pillow_required')


def preprocess(image,output,orientation=0,deskew=True):
    """Reversible geometric candidate transform: preserve original image and exact settings."""
    from PIL import Image,ImageStat
    with Image.open(image,formats=['PNG']) as src:
        if src.width*src.height>10000000:raise ValueError('ocr_pixel_limit')
        src.load()
        transformed=src.convert('RGB').rotate(-orientation,expand=True,fillcolor='white')
        angle=0.0
        if deskew:
            probe=transformed.convert('L');probe.thumbnail((600,900))
            def score(a):
                candidate=probe.rotate(a,resample=Image.Resampling.BILINEAR,fillcolor=255)
                projections=[255-ImageStat.Stat(candidate.crop((0,y,candidate.width,y+1))).mean[0] for y in range(candidate.height)]
                return sum((projections[i]-projections[i-1])**2 for i in range(1,len(projections)))
            scores=[(score(a/2),a/2) for a in range(-6,7)]
            baseline=next(s for s,a in scores if a==0);best=max(scores,key=lambda x:x[0])
            if best[0]>baseline*1.1:angle=best[1]
            if angle:transformed=transformed.rotate(angle,resample=Image.Resampling.BICUBIC,expand=True,fillcolor='white')
        transformed.save(output,format='PNG')
    return dict(orientation_clockwise=orientation,deskew_counterclockwise_degrees=angle,
                original_sha256=digest(Path(image).read_bytes()),processed_sha256=digest(Path(output).read_bytes()),
                inverse_operations=[dict(rotate_clockwise=angle),dict(rotate_counterclockwise=orientation)],
                original_is_authoritative=True)


def run_ocr(store,artifact_id,page,threshold=90,correct_geometry=True):
    if type(page) is not int or not 1<=page<=1000 or not 0<=threshold<=100:
        raise ValueError('invalid_ocr_page_or_threshold')
    caps=capabilities()
    if not caps['available']:
        raise ValueError('ocr_dependencies_or_languages_missing')
    a=store.db.execute('SELECT * FROM artifacts WHERE id=?',(artifact_id,)).fetchone()
    if not a or a['mime']!='application/pdf':
        raise ValueError('ocr_requires_pdf_artifact')
    store.artifact_bytes(a)
    oid=stable_id('ocr',artifact_id,page,VERSION,'geometry-v2' if correct_geometry else 'native-v1')
    path=store.root/'staging/ocr'/oid
    if (path/'candidate.json').exists():
        candidate=json.loads((path/'candidate.json').read_text())
        for filename,key in [('original.txt','original_sha256'),('normalized.txt','normalized_sha256'),('words.tsv','tsv_sha256')]:
            if digest((path/filename).read_bytes())!=candidate[key]:
                raise ValueError('ocr_candidate_integrity_failure')
        transform=candidate.get('settings',{}).get('transform')
        if transform:
            for filename,key in [('original.png','original_sha256'),('processed.png','processed_sha256')]:
                if digest((path/filename).read_bytes())!=transform[key]:raise ValueError('ocr_image_integrity_failure')
        return dict(status='existing_candidate',candidate_id=oid,confidence=candidate['confidence'])
    if shutil.disk_usage(store.root).free<200000000:
        raise ValueError('ocr_insufficient_disk')
    with tempfile.TemporaryDirectory(dir=store.root/'staging') as work:
        stem=Path(work)/'page'
        raster=subprocess.run(['pdftoppm','-f',str(page),'-l',str(page),'-singlefile','-scale-to','2400','-png',
                               str(contained(store.root,a['path'])),str(stem)],capture_output=True,timeout=45)
        image=stem.with_suffix('.png')
        if raster.returncode or not image.exists() or image.stat().st_size>10000000:
            raise ValueError('ocr_raster_failed_or_oversized')
        output=Path(work)/'recognized'
        settings=dict(psm=3,max_image_dimension=2400,orientation_correction='not_applied',deskew='not_applied')
        chosen=image
        if correct_geometry:
            osd=subprocess.run(['tesseract',str(image),'stdout','-l','osd','--psm','0'],capture_output=True,text=True,timeout=20,
                               env={**os.environ,'OMP_THREAD_LIMIT':'1'})
            rotation=re.search(r'Rotate:\s*(0|90|180|270)\b',osd.stdout)
            certainty=re.search(r'Orientation confidence:\s*([0-9.]+)',osd.stdout)
            rotate=int(rotation[1]) if osd.returncode==0 and rotation and certainty and float(certainty[1])>=10 else 0
            chosen=Path(work)/'processed.png'
            transform=preprocess(image,chosen,rotate)
            settings.update(orientation_correction='geometric_candidate',deskew='projection_candidate',transform=transform,
                            orientation_confidence=float(certainty[1]) if certainty else None)
        from .resources import check_disk
        check_disk(store.root)
        # Single CPU worker and no shell, user text or source filename interpolation.
        recognized=subprocess.run(['tesseract',str(chosen),str(output),'-l','ben+eng','--psm','3','txt','tsv'],
                                  capture_output=True,timeout=60,env={**os.environ,'OMP_THREAD_LIMIT':'1'})
        txt=output.with_suffix('.txt');tsv=output.with_suffix('.tsv')
        if recognized.returncode or not txt.exists() or not tsv.exists() or txt.stat().st_size+tsv.stat().st_size>10000000:
            raise ValueError('ocr_failed_or_oversized')
        original=txt.read_text(encoding='utf-8');normalized=normalize(original);table=tsv.read_text(encoding='utf-8')
        score=confidence(table)
        flags=quality(normalized)+['ocr_unverified','legal_numbers_and_citations_require_source_review']
        if score is None or score<threshold:flags.append('low_ocr_confidence')
        candidate=dict(schema_version=VERSION,id=oid,artifact_id=artifact_id,source_id=a['source_id'],page=page,
                       locator=f'page:{page}',source_sha256=a['sha256'],created_at=now(),engine='tesseract',languages=['ben','eng'],
                       settings=settings,
                       confidence=score,threshold=threshold,original_sha256=digest(original),normalized_sha256=digest(normalized),
                       tsv_sha256=digest(table),quality_flags=flags,excluded_from_training=True,review_status='pending',
                       uncertain_character_policy='No reconstruction or guessing; consult original page.')
        path.mkdir(parents=True,mode=0o700)
        # Keep both page images so geometric operations are auditable/reversible through the original.
        for src,name in [(image,'original.png'),(chosen,'processed.png')]:
            target=path/name;target.write_bytes(src.read_bytes());os.chmod(target,0o600)
        atomic(path/'original.txt',original);atomic(path/'normalized.txt',normalized);atomic(path/'words.tsv',table)
        atomic(path/'candidate.json',candidate)
    store.event('ocr','ocr_candidate_created',a['source_id'],oid)
    return dict(status='review_candidate',candidate_id=oid,page=page,confidence=score,quality_flags=flags,excluded_from_training=True)
