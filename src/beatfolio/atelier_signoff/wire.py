import csv
import io
import json
from hashlib import sha256
from .contracts import watch_Export


def watch_canonical_json(payload):
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',',':'), allow_nan=False)


def watch_fingerprint(payload):
    return sha256(watch_canonical_json(payload).encode()).hexdigest()


def watch_cell(value):
    if isinstance(value, str) and value.startswith(('=', '+', '-', '@', '\t', '\r')):
        return "'"+value
    return value


def watch_export_plan(plan, reference):
    watch_buffer = io.StringIO(newline='')
    watch_writer = csv.writer(watch_buffer,lineterminator='\r\n')
    watch_writer.writerow(['reference','area','prediction','lower','upper','revision','state','units','resolution'])
    for watch_entry in plan.queue:
        watch_item = watch_entry.candidate
        watch_writer.writerow([watch_cell(watch_item.reference),watch_cell(watch_item.area),watch_item.prediction,*watch_item.band,watch_item.source_revision,
                         watch_entry.state,watch_entry.units,'|'.join(watch_entry.resolution)])
    watch_contents = watch_buffer.getvalue().encode('utf-8-sig')
    return watch_Export(watch_contents,'beatfolio-'+reference[:12]+'.csv',sha256(watch_contents).hexdigest(),len(plan.queue))
