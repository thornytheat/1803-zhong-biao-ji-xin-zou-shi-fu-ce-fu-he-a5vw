from dataclasses import dataclass, field

watch_EDITION_ROLES = ('incumbent', 'candidate')
watch_ROLLOUT_STATES = ('retained', 'switching', 'active', 'interrupted')


@dataclass(frozen=True, slots=True)
class watch_Edition:
    """一个走时预测版本：模型、校准、训练机芯范围与角色。"""

    name: str
    role: str
    model: object
    calibration: object
    trained_references: frozenset[str]

    def __post_init__(self):
        if self.role not in watch_EDITION_ROLES:
            raise ValueError('版本角色必须是 incumbent 或 candidate')
        if not self.name or len(self.name) > 64:
            raise ValueError('版本名称长度须在 1 至 64 之间')

    def forecast(self, signal):
        raw = self.model.predict(signal.vector())
        return self.calibration.apply(raw)

    def describe(self):
        return {'name': self.name, 'role': self.role,
                'trained_movements': len(self.trained_references),
                'estimator': self.model.describe(), 'calibration': self.calibration.public()}


@dataclass(frozen=True, slots=True)
class watch_StationMetric:
    """单工位在一份封存对照回测上的误差结果。"""

    area: str
    count: int
    candidate_mae: float | None
    incumbent_mae: float | None
    delta: float | None
    covered: int

    def public(self):
        return {'area': self.area, 'count': self.count, 'covered': self.covered,
                'candidate_mae': None if self.candidate_mae is None else round(self.candidate_mae, 6),
                'incumbent_mae': None if self.incumbent_mae is None else round(self.incumbent_mae, 6),
                'delta': None if self.delta is None else round(self.delta, 6)}


@dataclass(frozen=True, slots=True)
class watch_StationVerdict:
    """工位换版裁决。delta = 候选 MAE - 旧版 MAE，为负表示候选更好。"""

    area: str
    eligible: bool
    decision: str
    coverage: int
    min_coverage: int
    metric: watch_StationMetric
    reasons: tuple[str, ...]

    def public(self):
        return {'area': self.area, 'decision': self.decision, 'eligible': self.eligible,
                'coverage': self.coverage, 'min_coverage': self.min_coverage,
                'reasons': list(self.reasons), 'metric': self.metric.public()}


@dataclass(frozen=True, slots=True)
class watch_SealedBacktest:
    """封存的对照回测：任何机芯只要被任一版本训练过都不在面板内。

    cutoff 之后才入账或发生的实测不可见；封存后迟到的实测不改变本对象。
    """

    seal_key: str
    cutoff: str
    panel: tuple[object, ...]
    metrics: tuple[watch_StationMetric, ...]
    excluded: tuple[tuple[str, str], ...]
    candidate: str
    incumbent: str
    fingerprint: str

    def metric_by_area(self):
        return {metric.area: metric for metric in self.metrics}

    def public(self):
        return {'seal_key': self.seal_key, 'cutoff': self.cutoff,
                'candidate': self.candidate, 'incumbent': self.incumbent,
                'fingerprint': self.fingerprint, 'panel_size': len(self.panel),
                'metrics': [metric.public() for metric in self.metrics],
                'excluded': [{'reference': reference, 'reason': reason} for reference, reason in self.excluded],
                'panel_references': [row.reference for row in self.panel]}


@dataclass(frozen=True, slots=True)
class watch_Rollout:
    """单工位换版流程状态。未完成切换时预测仍走旧版。"""

    area: str
    state: str
    seal_key: str
    target_edition: str
    effective_edition: str
    reasons: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self):
        if self.state not in watch_ROLLOUT_STATES:
            raise ValueError('未知换版状态')

    def public(self):
        return {'area': self.area, 'state': self.state, 'seal_key': self.seal_key,
                'target_edition': self.target_edition, 'effective_edition': self.effective_edition,
                'reasons': list(self.reasons)}
