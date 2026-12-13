"""classify() against REAL class lists seen in the web search results (2026-11-25). No network needed."""
import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from discover_datasets import classify, redact
import os


def test_all():
    assert classify(["Helmet", "NoHelmet", "NoVest", "Vest"])["verdict"] == "COMPATIBLE_CANDIDATE"                         # ying2001/ppe2-5 (+ our PPE2286)
    assert classify(["helmet", "no-helmet", "no-vest", "person", "vest"])["verdict"] == "COMPATIBLE_CANDIDATE"             # vincentspace (person ignored, never a class)
    assert classify(["helmet", "head", "vest"])["verdict"] == "PARTIAL_NOT_USABLE"                                          # jhboyo: no not-worn classes; 'head' never auto-mapped
    assert "head" in classify(["helmet", "head", "vest"])["ambiguous_not_mapped"]
    assert classify(["Vest", "Safety Shoe", "Mask", "Helmet", "Goggles", "Gloves"])["verdict"] == "PARTIAL_NOT_USABLE"      # Mr-Kamal
    r = classify(["no_helmet", "no_vest", "orange_vest", "white_helmet", "wrong_helmet", "wrong_vest", "yellow_helmet", "yellow_vest"])   # ppe-yolo-project
    assert r["verdict"] != "COMPATIBLE_CANDIDATE" and "wrong_helmet" in r["ambiguous_not_mapped"]
    assert classify(["Goggles", "Helmet", "Mask", "No-Boots", "No-Gloves", "No-Helmet", "No-Mask", "No-Vest", "Undefined", "Vest", "Boots", "Ear-Protection", "Gloves"])["verdict"] == "COMPATIBLE_CANDIDATE"   # merge_ppe: mappable by name, semantics still need the probe
    fake = "".join(["abc", "DEF", "1234567890", "xyz"])          # built at run time: no key-shaped literal in the repo
    os.environ["ROBOFLOW_API_KEY"] = fake; assert fake not in redact("error https://x?" + "api_key" + "=" + fake + " failed")
    print("discovery tests PASSED")


if __name__ == "__main__":
    test_all()
