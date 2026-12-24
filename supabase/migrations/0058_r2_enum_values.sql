-- Migration 58 -- spec 015 T009, reduced by T089: the promotion types
-- (data-model.md §2).
--
-- `app.reviewable_dimension` is deliberately NOT extended here. It is a domain,
-- not an enum, and each reviewable table's own migration registers its
-- dimension when the table lands -- 0066 for campaigns and promotions -- so a
-- dimension can never name a table that does not exist.

-- The closed promotion vocabulary (data-model §7).
create type app.promotion_mechanic as enum ('discount', 'bundle', 'gift', 'other');
create type app.promotion_value_kind as enum ('percent', 'amount');
