"""Unit test of the matching + tally logic with hand-made boxes (no model needed)."""
import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from error_analysis import match, Tally, BG


def test_all():
    gt = [(0, 10, 10, 50, 50), (2, 100, 100, 200, 200), (3, 300, 300, 340, 340), (1, 400, 400, 440, 440)]
    pr = [(0, .9, 12, 12, 50, 50),        # correct class, matches GT0                -> TP Hardhat_Worn
          (3, .8, 102, 102, 200, 200),    # matches GT1 (vest worn) but wrong class   -> confusion 2 -> 3
          (1, .7, 600, 600, 640, 640)]    # matches nothing                           -> false alarm class 1;  GT2, GT3 missed
    t = Tally()
    for g, p in match(gt, pr, 0.5): t.add(None if g is None else gt[g][0], None if p is None else pr[p][0])
    assert t.cm[0, 0] == 1 and t.cm[2, 3] == 1 and t.cm[3, BG] == 1 and t.cm[1, BG] == 1 and t.cm[BG, 1] == 1 and t.cm.sum() == 5
    s = t.stats(); assert s["Hardhat_Worn"]["recall"] == 1.0 and s["Safety_Vest_Worn"]["recall"] == 0.0 and s["Safety_Vest_Worn"]["wrong_class"] == 1
    assert s["Safety_Vest_Not_Worn"]["missed(FN)"] == 1 and s["Hardhat_Not_Worn"]["false_alarms(FP)"] == 1
    # one prediction can match only ONE ground truth (two overlapping GT, one pred)
    t2 = Tally()
    for g, p in match([(0, 0, 0, 10, 10), (0, 1, 1, 10, 10)], [(0, .9, 0, 0, 10, 10)], 0.5): t2.add(0 if g is not None else None, 0 if p is not None else None)
    assert t2.cm[0, 0] == 1 and t2.cm[0, BG] == 1
    print("error_analysis tests PASSED")


if __name__ == "__main__":
    test_all()
