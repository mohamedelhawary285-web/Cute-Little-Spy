"""Write paths shared by the API and the worker: each writes its audit row in
the same transaction as the change it records (membership_service), or, for an
out-of-band record, in a short transaction of its own (session_service)."""
