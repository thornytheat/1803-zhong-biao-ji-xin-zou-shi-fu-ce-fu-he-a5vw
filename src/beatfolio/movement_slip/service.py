from collections import defaultdict
from hashlib import sha256
from .contracts import watch_ImportBatch, watch_Rejection
from .parser import watch_InvalidRow, watch_parse_rows, watch_parse_ticket


def watch_reconcile_delivery(payload):
    watch_indexed = defaultdict(list)
    watch_quarantine = []
    watch_delivery_count = 0
    for row, header, values in watch_parse_rows(payload):
        watch_delivery_count += 1
        if tuple(values) == header:
            watch_quarantine.append(watch_Rejection(row, '', 'REPEATED_HEADER', '交付文件分段表头'))
            continue
        watch_candidate = values[header.index('reference')] if len(values) == len(header) else ''
        try:
            watch_record = watch_parse_ticket(row, header, values)
        except watch_InvalidRow as watch_error:
            watch_quarantine.append(watch_Rejection(row, watch_candidate[:48], watch_error.code, str(watch_error)))
        else:
            watch_indexed[watch_record.identity()].append(watch_record)
    watch_accepted = []
    for key, watch_versions in sorted(watch_indexed.items()):
        watch_branches = {watch_item.payload() for watch_item in watch_versions}
        if len(watch_branches) == 1:
            watch_accepted.append(watch_versions[0])
            watch_rejected = watch_versions[1:]
            code = 'REDELIVERY'
        else:
            watch_rejected = watch_versions
            code = 'REVISION_CONFLICT'
        for watch_record in watch_rejected:
            watch_quarantine.append(watch_Rejection(watch_record.row, key[0], code, f'修订 {key[1]}'))
    watch_result = watch_ImportBatch(tuple(watch_accepted), tuple(sorted(watch_quarantine, key=lambda watch_item: watch_item.row)),
                         watch_delivery_count, sha256(payload).hexdigest())
    if not watch_result.reconciles:
        raise ValueError('导入笔数未对平')
    return watch_result
