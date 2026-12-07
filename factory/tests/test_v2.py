"""Fast checks of the v2 line's deterministic parts (no agents, no node)."""
from factory.v2 import codegen, design, schema
from factory.v2.codetest import tag_props


def test_schema_subset():
    s = {"type": "object", "required": ["a"], "properties": {"a": {"type": "array", "minItems": 1,
                                                                   "items": {"type": "integer"}}},
         "additionalProperties": False}
    assert schema.validate({"a": [1, 2]}, s) == []
    errs = schema.validate({"a": [], "b": 1}, s)
    assert any("fewer than 1" in e for e in errs) and any("unexpected 'b'" in e for e in errs)
    assert schema.validate({"a": [True]}, s) == ["$.a[0]: expected integer, got bool"]


def test_tag_props_ignores_events_directives_and_values():
    src = """<template><X :groups="['ハシ']" show-target @scored="(r, id) => f(r)" :y="a === b" v-if="ok" class="c"/>
    <X></X></template>"""
    assert tag_props(src, "X") == [["groups", "showTarget", "y"], []]
    assert tag_props(src, "Y") is None


def test_parse_refuses_paths_outside_generated_files():
    text = ("=== FILE: src/routes.ts ===\nexport const routes = [];\n=== END ===\n"
            "=== FILE: src/shell/App.vue ===\nhacked\n=== END ===\n")
    files, refused = codegen.parse(text)
    assert list(files) == ["src/routes.ts"] and refused == ["src/shell/App.vue"]


def test_design_checks():
    cat = design.catalog()
    spec = {"target": {"axis": "pitch.odaka"}}
    ok = {"title": "t", "subtitle": "s", "screens": [{"name": "Drill", "route": "/", "nav_label": "Drill",
          "modules": [{"ref": "ja-pitch-accent/pitch-minimal-pair", "props": {"groups": []}}]}]}
    assert design.check(ok, spec, cat, {"mic", "server", "tts"}) == []
    errs = design.check(ok, spec, cat, {"server", "tts"})
    assert any("needs ['mic']" in e for e in errs)
    bad = {**ok, "screens": [{**ok["screens"][0], "route": "/about",
                              "modules": [{"ref": "ja-pitch-accent/pitch-minimal-pair", "props": {"nope": 1}}]}]}
    errs = design.check(bad, spec, cat, {"mic", "server", "tts"})
    assert any("/about" in e for e in errs) and any("no props ['nope']" in e for e in errs)
