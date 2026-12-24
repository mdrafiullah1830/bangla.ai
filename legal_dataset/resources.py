"""Non-identifying capacity checks and conservative work/storage budgets."""
import os
import shutil
import subprocess
from pathlib import Path

DEFAULTS = dict(output_formats=['jsonl','text'], languages=['bn','en','mixed','und'], shard_segments=1000,
                extraction_workers=1, worker_memory_mb=512, min_free_bytes=200000000,
                log_retention_days=30, max_log_events=10000,
                quality_thresholds={'default':{'min_chars':80,'max_symbol_ratio':.4,'min_ocr_confidence':90},
                                    'judgment':{'min_chars':150,'max_symbol_ratio':.35,'min_ocr_confidence':95}})


def memory_capacity():
    try:
        return int(os.sysconf('SC_PHYS_PAGES'))*int(os.sysconf('SC_PAGE_SIZE'))
    except (ValueError,OSError,KeyError):
        if os.uname().sysname=='Darwin':
            try:
                p=subprocess.run(['/usr/sbin/sysctl','-n','hw.memsize'],capture_output=True,text=True,timeout=3)
                if p.returncode==0 and p.stdout.strip().isdigit():return int(p.stdout.strip())
            except OSError:pass
    return None


def summary(path):
    return dict(cpu_count=os.cpu_count() or 1,memory_capacity_bytes=memory_capacity(),
                free_disk_bytes=shutil.disk_usage(path).free,memory_measure='physical_capacity_not_current_free_memory')


def check_disk(path,minimum=200000000,reserve=0):
    free=shutil.disk_usage(path).free
    if free<minimum+reserve:raise ValueError('minimum_free_disk_reached')
    return free


def worker_count(path,settings,requested=None):
    cap=summary(path);wanted=requested or settings['extraction_workers']
    if type(wanted) is not int or not 1<=wanted<=4:raise ValueError('invalid_worker_count')
    per_worker=settings['worker_memory_mb']*1024**2
    # At most 25% of physical memory is budgeted; unknown capacity disables parallel work.
    memory_workers=max(1,cap['memory_capacity_bytes']//(4*per_worker)) if cap['memory_capacity_bytes'] else 1
    disk_workers=max(0,(cap['free_disk_bytes']-settings['min_free_bytes'])//per_worker)
    if not disk_workers:raise ValueError('minimum_free_disk_reached')
    return min(wanted,cap['cpu_count'],memory_workers,disk_workers)


def storage_estimate(artifact_bytes,documents,settings):
    if artifact_bytes<0 or documents<0:raise ValueError('invalid_estimate_inputs')
    working=settings['extraction_workers']*settings['worker_memory_mb']*1024**2
    return dict(measured_raw_bytes=artifact_bytes,documents=documents,
                estimated_final_bytes=artifact_bytes*2,estimated_peak_disk_bytes=artifact_bytes*5+working,
                estimated_worker_memory_bytes=working,assumptions=['Normalized UTF-8 plus sidecars estimated at twice raw size.',
                'Five raw-size copies allow private transformation history, release and temporary work.',
                'Worker working-set allowance is conservative; no training-volume sufficiency is implied.'],
                unknown_inventory_total=True)
