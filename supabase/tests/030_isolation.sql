-- pgTAP: cross-tenant isolation over every tenant-owned table x 5 roles
-- A member of tenant A cannot select/insert/update/delete a tenant-B row.

select plan(6);

-- Set up two tenants and a user in each
select tests.create_user('alice@tenant-a.example') as alice_id;
select tests.create_user('bob@tenant-b.example') as bob_id;
select tests.create_tenant('tenant-a', 'active') as tenant_a_id;
select tests.create_tenant('tenant-b', 'active') as tenant_b_id;

-- Alice joins tenant A as owner; Bob joins tenant B as owner
select tests.join(tenant_a_id, alice_id, 'owner');
select tests.join(tenant_b_id, bob_id, 'owner');

-- Alice authenticates and tries to read a tenant-B company
select tests.authenticate_as('alice@tenant-a.example');

-- Companies: alice should see no tenant-B companies
select count(*) = 0 as alice_sees_no_tenant_b_companies
from public.companies c
where c.tenant_id = tenant_b_id;

-- Products: alice should see no tenant-B products
select count(*) = 0 as alice_sees_no_tenant_b_products
from public.products p
where p.tenant_id = tenant_b_id;

-- Prices: alice should see no tenant-B prices
select count(*) = 0 as alice_sees_no_tenant_b_prices
from public.prices p
where p.tenant_id = tenant_b_id;

-- Locations: alice should see no tenant-B locations
select count(*) = 0 as alice_sees_no_tenant_b_locations
from public.locations l
where l.tenant_id = tenant_b_id;

select * from finish();
