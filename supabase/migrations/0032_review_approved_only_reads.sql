-- Migration 32 — spec 005 Phase 9 T033: the approved-only read rule.
--
-- roles-and-permissions.md §2 rule 3 is binding architecture: "Viewers see
-- approved data only. Draft, submitted and rejected records are invisible to
-- them." Until now nothing enforced it. Spec 004's base-table select policies
-- are app.is_member(tenant_id) -- a TENANT predicate, not a state one -- so a
-- Viewer could read every row in every review_state, and
-- 280_market_data_isolation asserted exactly that, encoding the gap as
-- expected behaviour.
--
-- Spec 004 deliberately left this to spec 005 (004 contracts/sql-interface.md
-- §4 and §7, 004 plan.md Complexity Tracking): the rule needs a lifecycle to
-- define which states exist and who may preview them, and that lifecycle is
-- this spec. The matching assertion in 280 flips in the same change as the
-- policy -- narrowing first would turn the suite red, and flipping first would
-- turn it red the other way.
--
-- SCOPE OF THIS MIGRATION, precisely:
--
--   * It narrows VIEWERS only. Rule 3 names Viewers and says nothing about
--     Field Supervisors, and a Field Supervisor's read model cannot be settled
--     here: they SUBMIT records, so an approved-only rule would hide their own
--     submissions from them, and the question is entangled with the assigned
--     scope that spec 008 owns. Their visibility is therefore unchanged, and
--     that is the decision recorded in 004's deferral table, not an oversight.
--   * Writers -- Owner, Admin, Analyst -- keep full visibility. The review
--     queue, the transition function's own reads and the correction workflow
--     all depend on seeing non-approved rows; narrowing them would break the
--     lifecycle this spec just built.
--   * fx_rates is excluded. It is review-exempt (spec 004 §4.12) and its rows
--     are consumed regardless of review_state, so filtering it by state would
--     leave a Viewer unable to convert any price -- it would break
--     v_prices_base_currency for exactly the role that reads the dashboard.
--
-- The approved views of 0031 are security_invoker, so they inherit this
-- narrowing automatically: a Viewer querying v_approved_prices now passes
-- through a base-table policy that already agrees with the view's own filter.
-- The two layers say the same thing, which is Principle VI's point -- neither
-- assumes the other has checked.

do $do$
declare t text;
begin
  foreach t in array array['companies','products','features','prices','revenue',
                           'market_share','reviews','messaging','headcount',
                           'locations','store_images']
  loop
    execute pg_catalog.format('drop policy %I on public.%I', t || '_select', t);
    -- is_member first, so a non-member is refused by the same predicate as
    -- before and the narrowing is strictly additional. The second clause reads
    -- "unless you are a Viewer, in which case the row must be approved".
    execute pg_catalog.format($pol$
      create policy %I on public.%I for select to authenticated
        using (
          app.is_member(tenant_id)
          and (
            not app.has_role(tenant_id, array['viewer']::app.member_role[])
            or review_state = 'approved'
          )
        )
    $pol$, t || '_select', t);
  end loop;
end $do$;
