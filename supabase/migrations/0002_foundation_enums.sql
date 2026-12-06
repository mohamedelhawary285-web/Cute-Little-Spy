-- Migration 2 — P0.3b Foundation enums (five-value membership role, etc.)

create type app.tenant_status as enum ('active','suspended');
create type app.member_role as enum ('owner','admin','analyst','field_supervisor','viewer');
create type app.assignment_scope as enum ('region','location');
create type app.actor_type as enum ('user','service','system');
create type app.approved_edit_policy as enum ('reopen_review','allow_with_audit');