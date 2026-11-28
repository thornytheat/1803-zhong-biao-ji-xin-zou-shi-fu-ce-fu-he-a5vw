from statistics import mean, median
from .service import watch_paired


def watch_error_band(model, rows):
    watch_guesses = watch_paired(model,rows)
    watch_errors = sorted(abs(prediction-watch_record.target) for prediction,watch_record in watch_guesses if watch_record.target is not None and not watch_record.censored)
    if not watch_errors:
        return {'count':0,'mean':None,'median':None,'maximum':None}
    return {'count':len(watch_errors),'mean':mean(watch_errors),'median':median(watch_errors),'maximum':watch_errors[-1]}


def watch_stable_slice(model, rows):
    watch_bulk = watch_paired(model,rows)
    watch_worst = max((abs(prediction-model.predict(watch_item.number)) for prediction,watch_item in watch_bulk),default=0.)
    return {'samples':len(watch_bulk),'singleton_delta':watch_worst,'passed':watch_worst<=1e-8}
