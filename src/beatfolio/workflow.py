from dataclasses import asdict
from datetime import datetime
from pathlib import Path
import json
from .profile import watch_CLASSIFICATION, watch_BASE_CAPACITY
from .movement_slip.service import watch_reconcile_delivery
from .position_book.contracts import watch_Clock
from .position_book.service import watch_for_decision, watch_revision_chain, watch_embargo_audit, watch_clock_diagnostics, watch_cutoff_comparison
from .balance_signals.service import watch_learn_geometry, watch_signal_row, watch_support_check, watch_perturbation_paths, watch_feature_quality, watch_summarize_feature_flags
from .rate_huber.service import watch_fit, watch_paired, watch_local_sensitivity, watch_measurement_uncertainty, watch_grouped_fit_effects, watch_attribution_breakdown, watch_scored_revisions, watch_low_high_accounts
from .bench_replay.service import watch_calibrate, watch_evaluate, watch_benchmark, watch_audit_residuals, watch_reliability_points, watch_choose_operating_threshold
from .jewel_variation.service import watch_watch, watch_conditional_population, watch_isolate_mix, watch_paired_historical_reasons, watch_observable_shift_alerts
from .chronometer_queue.service import watch_build_plan, watch_judge, watch_affected, watch_reserve_sensitivity, watch_availability_impact
from .atelier_signoff.service import watch_fingerprint
from .edition_gate.contracts import watch_Edition
from .edition_gate.service import (
    watch_seal_backtest, watch_verify_seal, watch_gate_rollout,
    watch_active_edition, watch_route_forecast,
)

watch_DATA = Path(__file__).resolve().parents[2]/'sample_data'
watch_DEFAULT_INPUT = watch_DATA/'beatfolio-business-export.csv'
watch_DEFAULT_CLOCK = watch_DATA/'decision-window.json'


class Session:
    def __init__(self, source=watch_DEFAULT_INPUT, specification=watch_DEFAULT_CLOCK):
        payload = Path(source).read_bytes()
        raw_clock = json.loads(Path(specification).read_text(encoding='utf-8'))
        self.clock = watch_Clock(*(datetime.fromisoformat(raw_clock[key]) for key in
                             ('opened','fit_end','calibration_end','scored')), raw_clock['embargo_hours'])
        self.source = watch_reconcile_delivery(payload)
        self.replay = watch_for_decision(self.source.rows,self.clock)
        watch_training = tuple(watch_signal_row(row) for row in self.replay.fit.booked)
        cal_rows = tuple(watch_signal_row(row) for row in self.replay.calibration.booked)
        audit_rows = tuple(watch_signal_row(row) for row in self.replay.audit.booked)
        self.training = watch_training
        self.audit = audit_rows
        self.calibration_rows = cal_rows
        self.by_reference = {row.reference:row for row in self.replay.live}
        self.live_signals = {row.reference:watch_signal_row(row) for row in self.replay.live}
        self.geometry = watch_learn_geometry(watch_training)
        self.model = watch_fit(watch_training)
        self.calibration = watch_calibrate(watch_paired(self.model,cal_rows),watch_CLASSIFICATION)
        baseline = watch_benchmark([row.target for row in watch_training if not row.censored],watch_CLASSIFICATION)
        self.validation = watch_evaluate(watch_paired(self.model,audit_rows),self.calibration,baseline,watch_CLASSIFICATION)
        self.editions = self._build_editions(watch_training, cal_rows)
        self.incumbent_edition = next(item for item in self.editions if item.role == 'incumbent')
        self.candidate_edition = next(item for item in self.editions if item.role == 'candidate')
        self.shift = watch_watch(watch_training,tuple(self.live_signals.values()),self.geometry)
        self.candidates = tuple(watch_judge(ticket,self.live_signals[ticket.reference],self.calibration,
                                      watch_support_check(self.live_signals[ticket.reference],self.geometry,
                                                    {row.area for row in watch_training}),self.model)
                                for ticket in self.replay.live)
        self.data_key = watch_fingerprint({'payload':self.source.digest,'window':raw_clock,
                                     'estimator':self.model.describe(),'policy':'beatfolio-1'})

    def _build_editions(self, training, cal_rows):
        incumbent = watch_Edition(
            'rate-huber-baseline', 'incumbent', self.model, self.calibration,
            frozenset(row.reference for row in training))
        recent = tuple(row for row in cal_rows if not row.censored)
        recent_model = watch_fit(recent)
        recent_calibration = watch_calibrate(watch_paired(recent_model, recent), watch_CLASSIFICATION)
        candidate = watch_Edition(
            'rate-huber-recent', 'candidate', recent_model, recent_calibration,
            frozenset(row.reference for row in recent))
        return (incumbent, candidate)

    def seal_edition_backtest(self, seal_key, at=None):
        cutoff = self.clock.scored if at is None else at
        return watch_seal_backtest(self.source.rows, cutoff, self.candidate_edition,
                                   self.incumbent_edition, seal_key)

    def edition_gate(self, seal, min_coverage=6, tolerance=0.0):
        return watch_gate_rollout(seal, min_coverage, tolerance)

    def verify_edition_seal(self, seal):
        return watch_verify_seal(seal, self.source.rows, self.candidate_edition, self.incumbent_edition)

    def edition_forecast(self, reference, rollouts):
        source = self.by_reference[reference]
        return watch_route_forecast(rollouts, source.area, self.live_signals[reference],
                                    self.editions, self.incumbent_edition.name)

    def active_edition_for(self, area, rollouts):
        return watch_active_edition(rollouts, area, self.incumbent_edition.name)

    def evidence(self):
        return {'source': {'delivered':self.source.delivery_count,'accepted':len(self.source.rows),
                            'rejected':len(self.source.rejected),'digest':self.source.digest},
                'replay':watch_embargo_audit(self.replay),'validation':self.validation.public(),
                'model':self.model.describe(),'calibration':self.calibration.public(),
                'geometry':self.geometry.inspect(),'shift':self.shift.public(),'as_of':self.clock.scored.isoformat()}

    def diagnostics(self):
        incoming = tuple(self.live_signals.values())
        evaluation = watch_paired(self.model,self.audit)
        return {'timeline':watch_clock_diagnostics(self.source.rows,self.replay,self.clock),
                'training_support':watch_feature_quality(self.training,self.geometry),
                'training_residuals':watch_grouped_fit_effects(self.model,self.training),
                'projection_boundaries':watch_low_high_accounts(self.model,incoming),
                'shift_alerts':watch_observable_shift_alerts(incoming,self.training,self.geometry),
                'flagged_signals':watch_summarize_feature_flags(incoming,self.geometry,{row.area for row in self.training}),
                'residuals':watch_audit_residuals(evaluation,self.calibration),
                'reliability':watch_reliability_points(evaluation,self.calibration),
                'operating_threshold':watch_choose_operating_threshold(watch_paired(self.model,self.calibration_rows),self.calibration),
                'outlier_reasons':watch_paired_historical_reasons(incoming,self.geometry,self.training),
                'audited_records':watch_scored_revisions(self.model,self.audit),
                'conditional_drift':watch_conditional_population(self.shift,self.training,incoming),
                'composition':watch_isolate_mix(self.training,incoming),
                'capacity_sensitivity':watch_reserve_sensitivity(self.candidates,watch_BASE_CAPACITY,()),
                'area_impact':watch_availability_impact(self.candidates,watch_BASE_CAPACITY)}

    def preview(self, capacity=watch_BASE_CAPACITY, unavailable=()):
        scenario = {'capacity':capacity,'unavailable':sorted(set(unavailable))}
        plan = watch_build_plan(self.candidates,capacity,scenario['unavailable'])
        key = watch_fingerprint({'source':self.data_key,'scenario':scenario})
        return key, plan, scenario

    def document(self, capacity=watch_BASE_CAPACITY, unavailable=()):
        key,plan,scenario = self.preview(capacity,unavailable)
        return {'scenario':scenario,'fingerprint':key,'summary':plan.summary(),
                'queue':[watch_item.public() for watch_item in plan.queue], 'evidence':self.evidence()}

    def explain(self, reference):
        source = self.by_reference[reference]
        ticket = next(watch_item for watch_item in self.candidates if watch_item.reference==reference)
        return {**ticket.public(),'record':source.public(),
                'revisions':watch_revision_chain(self.source.rows,reference,self.clock.scored),
                'sensitivity':watch_local_sensitivity(self.model,self.live_signals[reference]),
                'measurement_bounds':watch_measurement_uncertainty(self.model,watch_perturbation_paths(source,self.geometry)),
                'importance':watch_attribution_breakdown(self.model,self.live_signals[reference]),
                'cutoff_transition':watch_cutoff_comparison(self.source.rows,reference,self.clock.calibration_end,self.clock.scored)}

    def rejection_manifest(self):
        return [asdict(watch_item) for watch_item in self.source.rejected]

    def difference(self, capacity, unavailable):
        before = self.preview()[1]
        after = self.preview(capacity,unavailable)[1]
        return {'before':before.summary(),'after':after.summary(),'changed':watch_affected(before,after)}
