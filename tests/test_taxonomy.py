import yaml

TAXONOMY = "src/intents/taxonomy.yaml"


def test_taxonomy_frozen_shape():
    t = yaml.safe_load(open(TAXONOMY))
    ids = [i["id"] for i in t["intents"]]
    assert t["version"] == 1
    assert len(ids) == 16 and len(set(ids)) == 16  # 15 intents + other
    assert ids[-1] == "other"
    assert all(i["default_route"] in {"auto", "escalate"} for i in t["intents"])
    assert all(i["id"].islower() and " " not in i["id"] for i in t["intents"])


def test_labelling_guide_covers_every_intent():
    t = yaml.safe_load(open(TAXONOMY))
    guide = open("docs/labelling_guide.md").read()
    for i in t["intents"]:
        assert f"### {i['id']}" in guide, f"guide missing section for {i['id']}"
