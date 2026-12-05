"""What an admin calls a built-in option (name, icon, order) is saved and served
by the public filters endpoint, while the stored value the grader relies on
never changes. The web app shows these names everywhere."""

from app.tests.test_dynamic_filters import _by_slug, world  # noqa: F401  (shared fixture)


def _public(world):  # noqa: F811
    return _by_slug(world["c"].get("/api/filters").json())


def _admin(world):  # noqa: F811
    return _by_slug(world["c"].get("/api/admin/filters", headers=world["admin"]).json())


def test_renaming_type_options_changes_the_served_label_and_icon_not_the_value(world):  # noqa: F811
    c, a = world["c"], world["admin"]
    kind = _admin(world)["kind"]
    ids = {o["slug"]: o["id"] for o in kind["options"]}
    assert c.patch(f"/api/admin/filters/options/{ids['sequential']}", json={"label": "Design", "icon": "cpu"}, headers=a).status_code == 200
    assert c.patch(f"/api/admin/filters/options/{ids['combinational']}", json={"label": "Verification", "icon": "shield-check"}, headers=a).status_code == 200

    served = {o["slug"]: (o["label"], o["icon"]) for o in _public(world)["kind"]["options"]}
    assert served["sequential"] == ("Design", "cpu")
    assert served["combinational"] == ("Verification", "shield-check")

    # the stored values still drive filtering and are what a problem row carries
    items = c.get("/api/problems?kind=sequential", headers=world["student"]).json()["items"]
    assert [i["slug"] for i in items] == ["counter4"] and items[0]["kind"] == "sequential"


def test_renaming_the_filter_and_a_language_option_and_reordering(world):  # noqa: F811
    c, a = world["c"], world["admin"]
    admin = _admin(world)
    assert c.patch(f"/api/admin/filters/{admin['kind']['id']}", json={"name": "Kind of design"}, headers=a).json()["slug"] == "kind"
    assert _public(world)["kind"]["name"] == "Kind of design"

    language = admin["language"]
    sv = next(o for o in language["options"] if o["slug"] == "sv")
    v = next(o for o in language["options"] if o["slug"] == "v")
    assert c.patch(f"/api/admin/filters/options/{sv['id']}", json={"label": "SV 2012"}, headers=a).status_code == 200
    reordered = c.put(f"/api/admin/filters/{language['id']}/options/order", json={"ids": [v["id"], sv["id"]]}, headers=a)
    assert reordered.status_code == 200
    options = _public(world)["language"]["options"]
    assert [o["slug"] for o in options] == ["v", "sv"]
    assert [o["label"] for o in options] == ["Verilog", "SV 2012"]


def test_built_in_values_cannot_be_added_or_removed(world):  # noqa: F811
    c, a = world["c"], world["admin"]
    admin = _admin(world)
    for slug in ("kind", "language"):
        f = admin[slug]
        assert c.post(f"/api/admin/filters/{f['id']}/options", json={"label": "Extra"}, headers=a).status_code == 409
        assert c.delete(f"/api/admin/filters/options/{f['options'][0]['id']}", headers=a).status_code == 409
        assert c.delete(f"/api/admin/filters/{f['id']}", headers=a).status_code == 409
