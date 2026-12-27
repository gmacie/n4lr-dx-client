from app import node_types as T


def test_only_other_software_gets_a_note():
    assert T.other("cc") is None and T.other("") is None
    ar = T.other("arcluster")
    assert ar.name == "AR-Cluster" and any("arcluster.org" in url for _, url in ar.links)
    assert T.other("dxspider").name == "DXSpider"
    note = T.note("arcluster")
    assert "for CC Cluster nodes" in note and "runs AR-Cluster" in note and "Command box" in note


def test_every_type_has_links_and_examples():
    for t in T.TYPES.values():
        assert t.links and t.examples
        assert all(url.startswith("http") for _, url in t.links)
