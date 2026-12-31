"""`GET /branches` and the pictures of branches and products -- spec 015 T108.

US13, quickstart V25 and V27 to V29, contracts/http-api.md §3. Files are really
stored and opened, in the local storage service.
"""

from __future__ import annotations

import io
from datetime import timedelta
from typing import Any
from uuid import uuid4

import httpx
import pytest
from _market_data_fixtures import READ_ONLY, ROLES, WRITERS, client, world
from _picture_storage import URL, files_of, remove_all, storage_env
from PIL import Image

from api import picture_files


@pytest.fixture
async def api(jwks, monkeypatch):
    storage_env(monkeypatch)
    async with client(jwks) as ac:
        yield ac


@pytest.fixture
async def w(token_factory):
    async with world(token_factory) as made:
        made["today"] = await made["op"].fetchval(
            "select (now() at time zone timezone)::date from public.tenants where id = $1",
            made["a"],
        )
        try:
            yield made
        finally:
            for side in ("a", "b"):
                await remove_all(await files_of(made["op"], made[side]))


def picture(fmt: str = "JPEG", *, gps: bool = False) -> bytes:
    img = Image.new("RGB", (60, 40), (90, 80, 92))
    exif = Image.Exif()
    if gps:
        exif[0x010F] = "SecretPhone"
        exif.get_ifd(0x8825).update(
            {1: "N", 2: (24.0, 42.0, 49.0), 3: "E", 4: (46.0, 40.0, 31.0)}
        )
    buf = io.BytesIO()
    img.save(buf, fmt, exif=exif)
    return buf.getvalue()


async def _upload(api, w, role="analyst", *, data=None, name="front.jpg", **fields):
    fields.setdefault("alt_text", "Front of the shop")
    return await api.post(
        "/store-images/upload",
        headers=w["h"][role],
        files={"file": (name, picture() if data is None else data, "image/jpeg")},
        data={k: str(v) for k, v in fields.items() if v is not None},
    )


async def _added(api, w, role="analyst", **kw) -> dict[str, Any]:
    r = await _upload(api, w, role, **kw)
    assert r.status_code == 201, r.text
    return r.json()


async def _branch(w, name, lng, *, company=None, state="approved", side="a"):
    """A branch on the equator, where 0.01 degree is 1113.19 m; or nowhere."""
    refs = w["refs"] if side == "a" else w["b_refs"]
    return await w["op"].fetchval(
        "insert into public.locations (tenant_id, region_id, company_id, name, country,"
        " geom, method, review_state) values ($1, $2, $3, $4, 'SA',"
        " case when $5::float8 is not null then extensions.st_setsrid("
        "extensions.st_makepoint($5::float8, 0), 4326)::extensions.geography end,"
        " 'manual', $6::app.review_state) returning id",
        w[side],
        refs["region"],
        company or refs["company"],
        name,
        lng,
        state,
    )


async def _company(w, name, kind="competitor", *, archived=False):
    return await w["op"].fetchval(
        "insert into public.companies (tenant_id, kind, name, country, method,"
        " review_state, archived_at) values ($1, $2, $3, 'SA', 'manual', 'approved',"
        " case when $4 then now() end) returning id",
        w["a"],
        kind,
        name,
        archived,
    )


async def _approve(w, table, row_id) -> None:
    await w["op"].execute(
        f"update public.{table} set review_state = 'approved' where id = $1", row_id
    )


async def _give_region(w) -> None:
    """Assign the Field Supervisor the region this world's branches are in."""
    await w["op"].execute(
        "insert into public.user_assignments (tenant_id, user_id, scope_type,"
        " region_id) values ($1, $2, 'region', $3)",
        w["a"],
        w["users"]["field_supervisor"],
        w["refs"]["region"],
    )


async def _branches(api, w, company, role="analyst") -> dict[str, Any]:
    r = await api.get(
        "/branches", params={"company_id": str(company)}, headers=w["h"][role]
    )
    assert r.status_code == 200, r.text
    return r.json()


def _slug(r) -> str:
    return r.json()["type"].removeprefix("/problems/")


# ---------------------------------------------------------------------------
# GET /branches
# ---------------------------------------------------------------------------


async def test_v25_each_branch_with_its_distance_and_the_count_not_on_the_map(
    api, w
) -> None:
    ours, rival = await _company(w, "Ours", "own"), await _company(w, "Rival")
    own = await _branch(w, "Main", 40.0, company=ours)
    await _branch(w, "Nowhere", None, company=ours)
    await _branch(w, "Too early", 40.011, company=ours, state="draft")
    near = await _branch(w, "Olaya", 40.01, company=rival)
    unplaced = await _branch(w, "Rawdah", None, company=rival)
    draft = await _branch(w, "Zahra", 40.02, company=rival, state="draft")
    first = await _added(api, w, location_id=near, taken_on="2026-11-22")
    await _approve(w, "store_images", first["id"])
    await _added(api, w, location_id=near, taken_on="2026-11-30")

    body = await _branches(api, w, rival)
    assert body["own"] == [{"id": str(own), "name": "Main", "lat": 0.0, "lng": 40.0}]
    assert body["unplaced"] == 1
    olaya, rawdah, zahra = body["items"]
    assert olaya == {
        "id": str(near),
        "name": "Olaya",
        "address": None,
        "lat": 0.0,
        "lng": 40.01,
        "review_state": "approved",
        "nearest": {"branch_id": str(own), "name": "Main", "metres": 1113.2},
        "pictures": 2,
        "latest_picture_on": "2026-11-30",
    }
    assert rawdah["id"] == str(unplaced)
    assert (rawdah["lat"], rawdah["lng"], rawdah["nearest"]) == (None, None, None)
    # Its distance is a figure, and figures come from approved records.
    assert zahra["id"] == str(draft)
    assert (zahra["review_state"], zahra["nearest"]) == ("draft", None)

    # ADR 0020: a Field Supervisor sees them once the region is theirs.
    assert (await _branches(api, w, rival, "field_supervisor"))["items"] == []
    await _give_region(w)
    for role in READ_ONLY:
        seen = await _branches(api, w, rival, role)
        assert [i["name"] for i in seen["items"]] == ["Olaya", "Rawdah"], role
        assert seen["items"][0]["pictures"] == 1, role
        assert seen["items"][0]["latest_picture_on"] == "2026-11-22", role
        assert seen["items"][0]["nearest"]["metres"] == 1113.2, role


async def test_our_own_archived_unknown_and_foreign_companies(api, w) -> None:
    ours = await _company(w, "Ours", "own")
    gone = await _company(w, "Gone", archived=True)
    await _branch(w, "Main", 40.0, company=ours)
    await _branch(w, "Closed", 40.0, company=gone)
    mine = await _branches(api, w, ours)
    assert [i["nearest"] for i in mine["items"]] == [None] and mine["own"] == []
    for company in (gone, uuid4(), w["b_refs"]["company"]):
        assert (await _branches(api, w, company))["items"] == []


@pytest.mark.parametrize("role", ROLES)
async def test_every_member_reads_branches(role, api, w) -> None:
    await _branches(api, w, w["refs"]["company"], role)


# ---------------------------------------------------------------------------
# Adding a picture
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("role", WRITERS)
async def test_an_editor_adds_a_picture_and_opens_it(role, api, w) -> None:
    made = await _added(
        api, w, role, location_id=w["refs"]["location"], taken_on=w["today"]
    )
    assert made["review_state"] == "draft" and made["method"] == "manual"
    assert made["url"] is None and made["product_id"] is None
    assert made["location_id"] == str(w["refs"]["location"])
    assert made["taken_on"] == w["today"].isoformat()
    assert await files_of(w["op"], w["a"]) == {f"{w['a']}/{made['id']}.jpg"}
    async with httpx.AsyncClient() as http:
        opened = await http.get(made["src"])
    assert opened.status_code == 200
    assert opened.headers["content-type"] == "image/jpeg"
    assert Image.open(io.BytesIO(opened.content)).size == (60, 40)


@pytest.mark.parametrize("role", READ_ONLY)
async def test_the_other_roles_add_none(role, api, w) -> None:
    r = await _upload(api, w, role, location_id=w["refs"]["location"])
    slug = "out_of_scope" if role == "field_supervisor" else "forbidden"
    assert (r.status_code, _slug(r)) == (403, slug)
    assert await files_of(w["op"], w["a"]) == set()


async def test_a_field_supervisor_adds_one_of_a_branch_in_their_region(api, w) -> None:
    """ADR 0020: it enters review, and a picture of a product is refused."""
    await _give_region(w)
    made = await _added(api, w, "field_supervisor", location_id=w["refs"]["location"])
    assert made["review_state"] == "submitted"
    r = await _upload(api, w, "field_supervisor", product_id=w["refs"]["product"])
    assert (r.status_code, _slug(r)) == (403, "out_of_scope")
    assert await files_of(w["op"], w["a"]) == {f"{w['a']}/{made['id']}.jpg"}


async def test_v27_a_text_file_and_a_file_over_10_mb_leave_nothing(api, w) -> None:
    before = await w["count"]("store-images")
    where = {"location_id": w["refs"]["location"]}
    text = await _upload(api, w, data=b"not a picture", name="shop.jpg", **where)
    assert (text.status_code, _slug(text)) == (415, "picture_type_unsupported")
    for size in (picture_files.MAX_BYTES + 1, 11 * 1024 * 1024, 41 * 1024 * 1024):
        big = await _upload(api, w, data=picture().ljust(size, b"\0"), **where)
        assert (big.status_code, _slug(big)) == (413, "picture_too_large"), size
    assert await w["count"]("store-images") == before
    assert await files_of(w["op"], w["a"]) == set()


async def test_a_file_of_exactly_10_mb_is_accepted(api, w) -> None:
    data = picture().ljust(picture_files.MAX_BYTES, b"\0")
    await _added(api, w, data=data, location_id=w["refs"]["location"])


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP"])
async def test_v28_the_stored_file_has_no_gps(fmt, api, w) -> None:
    made = await _added(
        api, w, data=picture(fmt, gps=True), product_id=w["refs"]["product"]
    )
    async with httpx.AsyncClient() as http:
        opened = (await http.get(made["src"])).content
    after = Image.open(io.BytesIO(opened))
    assert after.format == fmt
    assert not after.getexif() and not after.getexif().get_ifd(0x8825)
    assert b"SecretPhone" not in opened


async def test_the_fields_are_checked(api, w) -> None:
    here = {"location_id": w["refs"]["location"]}
    tomorrow = w["today"] + timedelta(days=1)
    cases = [
        ({"alt_text": "", **here}, "validation_failed"),
        ({"alt_text": "   ", **here}, "validation_failed"),
        ({"alt_text": "x" * 301, **here}, "validation_failed"),
        ({"alt_text": "a\0b", **here}, "validation_failed"),
        ({"taken_on": "soon", **here}, "validation_failed"),
        ({"taken_on": tomorrow, **here}, "validation_failed"),
        ({"location_id": "x"}, "validation_failed"),
        ({"storage_path": "x", **here}, "validation_failed"),
        ({}, "picture_subject_required"),
        ({"product_id": w["refs"]["product"], **here}, "picture_subject_required"),
    ]
    for fields, slug in cases:
        r = await _upload(api, w, **fields)
        assert (r.status_code, _slug(r)) == (422, slug), fields
    bare = await api.post(
        "/store-images/upload", headers=w["h"]["analyst"], data={"alt_text": "x"}
    )
    as_json = await api.post(
        "/store-images/upload", headers=w["h"]["analyst"], json={"alt_text": "x"}
    )
    broken = await api.post(
        "/store-images/upload",
        headers={**w["h"]["analyst"], "Content-Type": "multipart/form-data"},
        content=b"--x",
    )
    for r in (bare, as_json, broken):
        assert (r.status_code, _slug(r)) == (422, "validation_failed"), r.text
    assert await files_of(w["op"], w["a"]) == set()


async def test_another_tenants_branch_and_product_are_refused(api, w) -> None:
    for field, key in (("location_id", "location"), ("product_id", "product")):
        r = await _upload(api, w, **{field: w["b_refs"][key]})
        assert (r.status_code, _slug(r)) == (422, "cross_tenant_reference"), field
    assert await files_of(w["op"], w["a"]) == set()


async def test_a_file_that_cannot_be_stored_leaves_no_row(api, w, monkeypatch) -> None:
    before = await w["count"]("store-images")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "not-a-key")
    r = await _upload(api, w, location_id=w["refs"]["location"])
    assert (r.status_code, _slug(r)) == (500, "internal_error")
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY")
    r = await _upload(api, w, location_id=w["refs"]["location"])
    assert (r.status_code, _slug(r)) == (500, "internal_error")
    assert await w["count"]("store-images") == before


async def test_a_row_that_fails_leaves_no_file(api, w, monkeypatch) -> None:
    """The failure comes after the file was stored, the hardest moment."""
    before = await w["count"]("store-images")
    seen: list[set[str]] = []

    async def fails(bodies) -> None:
        seen.append(await files_of(w["op"], w["a"]))
        raise RuntimeError("after the file")

    monkeypatch.setattr(picture_files, "sign", fails)
    with pytest.raises(RuntimeError, match="after the file"):
        await _upload(api, w, location_id=w["refs"]["location"])
    assert len(seen[0]) == 1, "the file had been stored"
    assert await files_of(w["op"], w["a"]) == set()
    assert await w["count"]("store-images") == before


# ---------------------------------------------------------------------------
# Who opens one (V29)
# ---------------------------------------------------------------------------


async def test_v29_pictures_open_only_for_who_may_read_the_row(api, w) -> None:
    made = await _added(api, w, location_id=w["refs"]["location"])
    here = {"location_id": made["location_id"]}

    async def listed(role: str) -> list[dict[str, Any]]:
        r = await api.get("/store-images", params=here, headers=w["h"][role])
        assert r.status_code == 200, r.text
        return r.json()["items"]

    assert [i["id"] for i in await listed("analyst")] == [made["id"]]
    assert await listed("viewer") == [], "not approved yet"
    one = f"/store-images/{made['id']}"
    assert (await api.get(one, headers=w["h"]["viewer"])).status_code == 404
    assert (await api.get(one, headers=w["h"]["owner_b"])).status_code == 404
    assert await listed("owner_b") == []

    await _approve(w, "store_images", made["id"])
    (seen,) = await listed("viewer")
    path = f"/storage/v1/object/market-images/{w['a']}/{made['id']}.jpg"
    async with httpx.AsyncClient(base_url=URL) as http:
        assert (await http.get(seen["src"])).status_code == 200
        # Without its signature the address opens for nobody, signed for one
        # file it does not open another, and the bucket is not public.
        assert (await http.get(seen["src"].split("?")[0])).status_code == 400
        other = seen["src"].replace(made["id"], str(uuid4()))
        assert (await http.get(other)).status_code == 400
        assert (await http.get(path)).status_code == 400
        assert (
            await http.get(path.replace("/object/", "/object/public/"))
        ).status_code == 400


async def test_the_address_expires_after_ten_minutes(api, w) -> None:
    import jwt

    made = await _added(api, w, location_id=w["refs"]["location"])
    token = httpx.URL(made["src"]).params["token"]
    claims = jwt.decode(token, options={"verify_signature": False})
    assert claims["exp"] - claims["iat"] == 600


async def test_without_storage_the_list_still_answers(api, w, monkeypatch) -> None:
    made = await _added(api, w, location_id=w["refs"]["location"])
    monkeypatch.setenv("SUPABASE_URL", "http://127.0.0.1:9")
    r = await api.get(f"/store-images/{made['id']}", headers=w["h"]["analyst"])
    assert r.status_code == 200 and r.json()["src"] is None


# ---------------------------------------------------------------------------
# The existing /store-images routes
# ---------------------------------------------------------------------------


async def test_the_list_filters_by_branch_product_and_company(api, w) -> None:
    refs = w["refs"]
    rival = await _company(w, "Rival")
    branch = await _branch(w, "Olaya", 40.0, company=rival)
    a = await _added(api, w, location_id=branch)
    b = await _added(api, w, product_id=refs["product"])

    async def ids(**params: Any) -> set[str]:
        r = await api.get(
            "/store-images",
            params={k: str(v) for k, v in params.items()},
            headers=w["h"]["analyst"],
        )
        return {i["id"] for i in r.json()["items"]}

    assert await ids(location_id=branch) == {a["id"]}
    assert await ids(company_id=rival) == {a["id"]}
    assert await ids(company_id=refs["company"]) == {b["id"], str(refs["image"])}
    assert await ids(product_id=refs["product"]) == {b["id"], str(refs["image"])}


async def test_a_linked_picture_and_what_may_be_edited(api, w) -> None:
    headers = w["h"]["analyst"]
    link = {
        "url": "https://img.example/1.png",
        "location_id": str(w["refs"]["location"]),
    }
    made = await api.post("/store-images", headers=headers, json=link)
    assert made.status_code == 201 and made.json()["src"] is None
    for body in (
        {"url": "https://img.example/1.png"},
        {**link, "product_id": str(w["refs"]["product"])},
    ):
        r = await api.post("/store-images", headers=headers, json=body)
        assert (r.status_code, _slug(r)) == (422, "picture_subject_required")

    stored = await _added(api, w, location_id=w["refs"]["location"])
    one = f"/store-images/{stored['id']}"
    r = await api.patch(
        one, headers=headers, json={"alt_text": "Side", "taken_on": "2026-11-01"}
    )
    assert r.status_code == 200, r.text
    assert (r.json()["alt_text"], r.json()["taken_on"]) == ("Side", "2026-11-01")
    assert r.json()["src"].startswith(f"{URL}/storage/v1/object/sign/market-images/")
    for body in (
        {"location_id": str(uuid4())},
        {"src": "x"},
        {"storage_path": "x"},
        {"alt_text": None},
        {"url": "https://img.example/2.png"},
    ):
        r = await api.patch(one, headers=headers, json=body)
        assert (r.status_code, _slug(r)) == (422, "validation_failed"), body


# ---------------------------------------------------------------------------
# Files go with their rows
# ---------------------------------------------------------------------------


async def test_deleting_a_picture_removes_its_file(api, w) -> None:
    gone = await _added(api, w, location_id=w["refs"]["location"])
    kept = await _added(api, w, location_id=w["refs"]["location"])
    for role in ("viewer", "owner_b"):
        r = await api.delete(f"/store-images/{gone['id']}", headers=w["h"][role])
        assert r.status_code in (403, 404)
    assert len(await files_of(w["op"], w["a"])) == 2, "a refused delete removes nothing"
    r = await api.delete(f"/store-images/{gone['id']}", headers=w["h"]["analyst"])
    assert r.status_code == 204, r.text
    assert await files_of(w["op"], w["a"]) == {f"{w['a']}/{kept['id']}.jpg"}
    async with httpx.AsyncClient() as http:
        assert (await http.get(gone["src"])).status_code == 400


async def test_an_approved_picture_goes_with_a_reason(api, w) -> None:
    made = await _added(api, w, location_id=w["refs"]["location"])
    await _approve(w, "store_images", made["id"])
    one = f"/store-images/{made['id']}"
    r = await api.delete(one, headers=w["h"]["owner"])
    assert r.status_code == 422
    assert len(await files_of(w["op"], w["a"])) == 1
    r = await api.request(
        "DELETE", one, headers=w["h"]["owner"], json={"reason": "old"}
    )
    assert r.status_code == 204, r.text
    assert await files_of(w["op"], w["a"]) == set()


async def test_deleting_a_branch_product_or_company_removes_the_files(api, w) -> None:
    rival = await _company(w, "Rival")
    await w["op"].execute(
        "update public.companies set review_state = 'draft' where id = $1", rival
    )
    branch = await _branch(w, "One", 40.0, company=rival, state="draft")
    other = await _branch(w, "Two", 40.0, company=rival, state="draft")
    product = (
        await api.post(
            "/products",
            headers=w["h"]["analyst"],
            json={"company_id": str(rival), "sku": "R-1", "name": "R"},
        )
    ).json()["id"]
    for field, target in (
        ("location_id", branch),
        ("location_id", other),
        ("product_id", product),
    ):
        await _added(api, w, **{field: target})
    left = 3
    for path in (f"/locations/{branch}", f"/products/{product}", f"/companies/{rival}"):
        r = await api.delete(path, headers=w["h"]["owner"])
        assert r.status_code == 204, (path, r.text)
        left -= 1
        assert len(await files_of(w["op"], w["a"])) == left, path


async def test_a_branch_with_an_approved_picture_stays(api, w) -> None:
    branch = await _branch(w, "One", 40.0, state="draft")
    made = await _added(api, w, location_id=branch)
    await _approve(w, "store_images", made["id"])
    r = await api.delete(f"/locations/{branch}", headers=w["h"]["owner"])
    assert (r.status_code, _slug(r)) == (403, "forbidden")
    assert len(await files_of(w["op"], w["a"])) == 1
