"""The analysis response envelope (spec 010 T019).

Shape per `contracts/http-api.md` §3-§5. These models are the contract the two
routes serialize into; the routes themselves are blocked on spec `001`'s app
factory and `require_role` dependency (T027/T033/T035), which do not exist yet.

Two distinctions carry requirements and are easy to lose in a refactor:

**`None` is not zero (FR-013).** A KPI value of `None` means *no approved data*
and renders a named empty state; `0` means the figure is genuinely zero. Both
are legal and they must not be collapsed — a bare `0` where there is no data
tells the reader something false. So every value field is `float | int | None`
rather than defaulted to 0, and `model_dump` is used with `exclude_none=False`
so a `None` survives into the body as `null`.

**An absent key is not a null (FR-008).** `MarketShareFigure` omits `share_pct`
entirely when no share is approved, rather than sending `null`. The client shows
no share at all rather than inferring one, and the two cases are different:
`null` would mean "we looked and the answer is nothing", absence means "this
question has no approved answer".
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_serializer
from pydantic.json_schema import GetJsonSchemaHandler
from pydantic.functional_serializers import SerializerFunctionWrapHandler

__all__ = [
    "ComparisonFigures",
    "ComparisonResponse",
    "ExecutiveResponse",
    "FeatureRow",
    "KpiItem",
    "MarketShareFigure",
    "PresenceFigure",
    "PriceFigure",
    "ReviewQueueItem",
    "SnapshotState",
]


class SnapshotState(StrEnum):
    """The three states of `data-model.md` §10 and FR-026.

    `stale` is served WITH its figures and its original `as of` time while a
    recomputation proceeds — never a skeleton, never blanked. `computing` is the
    only state with no figures, and is reached on a first-ever request past the
    5-second bound.
    """

    FRESH = "fresh"
    STALE = "stale"
    COMPUTING = "computing"


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class CompanyRef(_Base):
    company_id: UUID
    is_own: bool
    name: str
    # An archived company that was requested keeps its column with empty
    # figures, so the screen can say why rather than silently shrinking
    # (contract §4 rule 5).
    archived: bool = False


class FeatureRow(_Base):
    feature_id: str
    #: company_id -> holds | does_not_hold | not_known. Every company in the
    #: comparison set appears in every row: a missing key is not permitted
    #: (contract §4 rule 1), because an absent cell and a `not_known` cell
    #: would render identically while meaning different things.
    cells: dict[UUID, Literal["holds", "does_not_hold", "not_known"]]
    own_position: Literal["leads", "lags", "level"]


class PriceFigure(_Base):
    min: float | None = None
    avg: float | None = None
    max: float | None = None
    #: Always the tenant's base currency: every amount is converted at the rate
    #: applicable to each record's own effective date (FR-006, D5).
    currency: str
    #: 100 = the comparison set's average.
    index: float | None = None
    records: int = 0
    #: Approved prices that could not be converted (FR-006). Reported, never
    #: silently dropped — a figure that quietly described a smaller population
    #: than the analyst asked about would be the failure this count prevents.
    unconvertible: int = 0


class MarketShareFigure(_Base):
    approved: bool
    #: Absent entirely when `approved` is false — not null, not zero (FR-008).
    share_pct: float | None = Field(default=None, exclude=False)

    @model_serializer(mode="wrap")
    def _omit_share_when_unapproved(
        self, handler: SerializerFunctionWrapHandler
    ) -> dict[str, Any]:
        """Drop `share_pct` entirely when nothing is approved (FR-008).

        This was a `model_dump` override until 2026-12-12, and that override was
        **dead code on the response path**. FastAPI serialises a declared
        `response_model` through pydantic-core's serialiser, which never calls a
        Python-level `model_dump`, so the key survived as `share_pct: null` in
        every HTTP body while `model_dump()` called directly looked correct --
        which is why the unit-level reasoning and the wire disagreed for so long.

        A `model_serializer` is the hook pydantic-core itself invokes, so it
        applies to the HTTP body and to `model_dump()` alike. Deliberately NOT
        fixed by giving the route `response_model=None` and dumping by hand, the
        way the executive-dashboard route omits its ninth tile: that works, but
        it erases the response schema from the OpenAPI document (the dashboard's
        `200` content is `{}` for exactly this reason), and
        `contracts/openapi.foundation.json` is what `packages/api-client` is
        generated from. Keeping `ComparisonResponse` typed on the wire matters
        more than symmetry with the sibling route.

        Also deliberately not `response_model_exclude_none`: every other value
        field here is `| None` precisely so a null can mean "we looked and found
        nothing", and stripping all of them would destroy that distinction. Only
        this one key is conditional, and only when `approved` is false.
        """
        data = handler(self)
        if not self.approved:
            data.pop("share_pct", None)
        return data

    @classmethod
    def __get_pydantic_json_schema__(
        cls, core_schema: Any, handler: GetJsonSchemaHandler
    ) -> dict[str, Any]:
        """Restore the shape the wrap serializer hides from the schema.

        A `model_serializer` returns an unannotated mapping, so pydantic cannot
        infer the output shape and emits a bare open object
        (`{"type": "object", "additionalProperties": true}`) in **serialization**
        mode -- which is the mode FastAPI uses for response schemas. Left alone
        that would silently gut this figure's entry in
        `contracts/openapi.foundation.json`, and `packages/api-client` is
        generated from that document, so the screens would lose the type.

        Validation mode is untouched by the serializer, and for this model the
        two shapes are the same, so it is the honest source to rebuild from. The
        input `default` is dropped: a serialization schema describes a body that
        has already been produced, where a validation default means nothing --
        and the frozen document records none, so this keeps the generated
        document byte-identical rather than quietly rewriting the contract.

        `share_pct` stays OUT of `required` and keeps `number | null`, which is
        what makes the omission contract-valid: the schema permits the key to be
        absent, and FR-008 is the rule that it MUST be when nothing is approved.
        """
        schema = handler(core_schema)
        if "properties" in schema:
            return schema
        restored = dict(cls.model_json_schema(mode="validation"))
        restored.pop("default", None)
        restored["properties"] = {
            name: {k: v for k, v in prop.items() if k != "default"}
            for name, prop in restored.get("properties", {}).items()
        }
        return restored


class PresenceFigure(_Base):
    #: A count. There is no geometry in this response — the locations map is R2
    #: (contract §4 rule 4).
    locations: int = 0
    region_id: UUID | None = None
    includes_descendants: bool = False


class ComparisonFigures(_Base):
    companies: list[CompanyRef] = Field(default_factory=list)
    features: list[FeatureRow] = Field(default_factory=list)
    prices: dict[UUID, PriceFigure] = Field(default_factory=dict)
    market_share: dict[UUID, MarketShareFigure] = Field(default_factory=dict)
    presence: dict[UUID, PresenceFigure] = Field(default_factory=dict)


class _Envelope(_Base):
    """The fields every analysis response carries (contract §3)."""

    state: SnapshotState
    #: The `as of` time every figure must carry (FR-015, FR-026). Null only in
    #: the `computing` state, where nothing has been computed yet.
    computed_at: datetime | None = None
    #: When the figure FIRST went stale, not when it was last invalidated —
    #: `app.invalidate_analysis_snapshots` keeps the earliest via coalesce.
    stale_since: datetime | None = None
    #: The canonical filter set that produced these figures, verbatim (FR-002).
    #: Returned so a screenshot carries its own provenance and a drill-through
    #: can reconstruct the query without reversing a digest.
    filters: dict[str, Any] = Field(default_factory=dict)
    record_counts: dict[str, Any] = Field(default_factory=dict)
    #: FR-006's count, top-level as §3 states it — never silently dropped. The
    #: comparison route takes it from the price figures' own per-company value
    #: (the aggregate emits the tenant-level count on each); the executive
    #: route from its KPI.
    unconvertible_prices: int = 0
    #: Present only when recomputation exhausted its attempts (FR-028). The
    #: figures stay on screen beside it.
    compute_error: str | None = None


class ComparisonResponse(_Envelope):
    #: `null` only in the `computing` state (contract §3: a question with no
    #: prior figure that exceeded the inline bound carries no figures at all).
    figures: ComparisonFigures | None = None


class KpiItem(_Base):
    #: None means NO APPROVED DATA and renders a named empty state; 0 renders
    #: as zero (FR-013).
    value: float | int | None = None
    currency: str | None = None
    period: str | None = None
    #: The view this KPI came from, so every tile is activatable to its source
    #: with the filter set carried.
    href: str | None = None


class ReviewQueueItem(_Base):
    """KPI item 8 — a route, not a count (FR-016a, research R14).

    `count` is `null` BY CONTRACT and populating it is a constitution
    violation rather than a feature: a review-queue size is information about
    non-approved records, and Principle V admits no figure derived from them.
    The type is `None` rather than `int | None` so a future edit that tries to
    put a number here fails at the model instead of shipping.

    Omitted entirely from a Viewer's body, because
    `roles-and-permissions.md` §2 rule 3 makes non-approved work invisible to
    them — a Viewer's dashboard is complete at eight items, with no gap and no
    disabled tile.
    """

    count: None = None
    href: str


class DataFreshnessItem(_Base):
    """The freshness KPI (contract §5): the oldest `as of` on the screen, and
    whether any contributing figure is currently recomputing."""

    #: Null only when nothing on the screen has ever been computed.
    oldest_computed_at: datetime | None = None
    recomputing: bool = False


class ExecutiveResponse(_Envelope):
    competitors_tracked: KpiItem
    features_tracked: KpiItem
    our_price_avg: KpiItem
    our_price_index: KpiItem
    our_market_share: KpiItem
    our_presence: KpiItem
    unconvertible_prices: KpiItem
    data_freshness: DataFreshnessItem
    #: Owner, Admin and Analyst only.
    review_queue: ReviewQueueItem | None = None
