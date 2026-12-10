"""Tenant-scoped data access. Every repository takes `tenant_id` explicitly:
on the request path RLS is the backstop, on the worker path it does not filter
at all, so the argument is the isolation there (spec 010 research R3).
"""
