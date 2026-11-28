import argparse
import json
from pathlib import Path
from .workflow import Session,watch_DEFAULT_INPUT,watch_DEFAULT_CLOCK
from .profile import watch_BASE_CAPACITY
from .atelier_signoff.service import watch_export_plan


def watch_main(arguments=None):
    watch_command = argparse.ArgumentParser(description='业务单据复演')
    watch_command.add_argument('--source',type=Path,default=watch_DEFAULT_INPUT)
    watch_command.add_argument('--clock',type=Path,default=watch_DEFAULT_CLOCK)
    watch_actions = watch_command.add_subparsers(dest='command',required=True)
    for name in ('evidence','rejections'):
        watch_actions.add_parser(name)
    for name in ('plan','compare','export'):
        watch_task = watch_actions.add_parser(name)
        watch_task.add_argument('--capacity',type=int,default=watch_BASE_CAPACITY)
        watch_task.add_argument('--unavailable',action='append',default=[])
        if name=='export':
            watch_task.add_argument('destination',type=Path)
    watch_detail = watch_actions.add_parser('record')
    watch_detail.add_argument('reference')
    watch_edition = watch_actions.add_parser('edition')
    watch_edition.add_argument('mode', choices=('seal', 'gate', 'verify', 'forecast'))
    watch_edition.add_argument('--seal-key', default='seal-latest')
    watch_edition.add_argument('--min-coverage', type=int, default=6)
    watch_edition.add_argument('--tolerance', type=float, default=0.0)
    watch_edition.add_argument('--reference')
    watch_config = watch_command.parse_args(arguments)
    try:
        session = Session(watch_config.source,watch_config.clock)
        if watch_config.command=='evidence':
            report=session.evidence()
        elif watch_config.command=='rejections':
            report=session.rejection_manifest()
        elif watch_config.command=='record':
            report=session.explain(watch_config.reference)
        elif watch_config.command=='plan':
            report=session.document(watch_config.capacity,watch_config.unavailable)
        elif watch_config.command=='compare':
            report=session.difference(watch_config.capacity,watch_config.unavailable)
        elif watch_config.command=='edition':
            seal=session.seal_edition_backtest(watch_config.seal_key)
            if watch_config.mode=='seal':
                report=seal.public()
            elif watch_config.mode=='gate':
                verdicts, summary = session.edition_gate(seal, watch_config.min_coverage, watch_config.tolerance)
                report={'summary':summary,'verdicts':[verdict.public() for verdict in verdicts]}
            elif watch_config.mode=='verify':
                report=session.verify_edition_seal(seal)
            else:
                if not watch_config.reference:
                    raise ValueError('forecast 模式需要 --reference')
                report=session.edition_forecast(watch_config.reference, {})
        else:
            key,plan,_=session.preview(watch_config.capacity,watch_config.unavailable)
            watch_export=watch_export_plan(plan,key)
            watch_config.destination.write_bytes(watch_export.contents)
            report={'sha256':watch_export.sha256,'rows':watch_export.row_count,'file':str(watch_config.destination)}
    except (ValueError,KeyError,OSError) as watch_error:
        watch_command.exit(2,f'{watch_error}\n')
    print(json.dumps(report,ensure_ascii=False,allow_nan=False,indent=2))

if __name__=='__main__':
    watch_main()
