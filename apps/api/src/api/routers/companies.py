"""Companies -- the tenant's own company and its competitors (spec 004 T033).

`GET`/`POST /companies`, `GET`/`PATCH`/`DELETE /companies/{id}` per
`contracts/http-api.md` §Companies, on the same generic CRUD shape as the
dimensions (`records.register_crud`): read = any member, write =
Owner/Admin/Analyst through `require_role`, every row created at `draft`, the
table's own trigger as the sole audit writer.

The two refusals the contract names are the database's, mapped by constraint
name in `problems.map_sqlstate` -- nothing is pre-checked here, so a
concurrent writer cannot slip between a check and the write:

* a second `kind='own'` company violates the partial unique index
  `companies_own_unique_per_tenant` -> `own_company_exists` 409 (on create,
  and on a PATCH turning a competitor into the own company);
* deleting a company that still has products trips the RESTRICT key
  `products_tenant_company_fkey` -> `company_in_use` 409.

The list takes no filter: http-api.md names none for companies. It returns
archived companies too, with `archived_at` set.
"""

from fastapi import APIRouter
from py_core.domain.market_data import COMPANIES

from api.routers.records import register_crud

__all__ = ["router"]

router = APIRouter(tags=["companies"])

register_crud(router, COMPANIES)
